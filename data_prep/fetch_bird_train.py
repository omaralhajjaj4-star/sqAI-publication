"""Download only the parts of BIRD train that the tuning set needs.

The official train.zip is 8.9 GB. It holds train.json and
train_tables.json as normal members, plus every database packed inside
a second zip (train_databases.zip). The server accepts HTTP Range
requests, so this script:

1. reads the outer zip's table of contents from the end of the file and
   pulls out train.json and train_tables.json on their own (about 0.6 MB);
2. streams train_databases.zip from its first byte and saves only the
   databases listed in TUNING_DBS, stopping as soon as it has them all;
3. downloads the BIRD team's cleaned train list (bird23-train-filtered)
   from a pinned Hugging Face commit;
4. checks every file: CRC-32 against the archive for the databases and
   SHA-256 against the values below for the JSON files.

Databases are stored one after another, so the cost of fetching one
depends on its position in the archive, not on its own size.

Run from the repo root: python -m data_prep.fetch_bird_train
"""

import hashlib
import io
import json
import struct
import urllib.request
import zipfile
import zlib
from pathlib import Path

from data_prep.tuning_config import TUNING_DBS

TRAIN_ZIP_URL = "https://bird-bench.oss-cn-beijing.aliyuncs.com/train.zip"
TRAIN_ZIP_SIZE = 8_919_543_554
FILTERED_URL = (
    "https://huggingface.co/datasets/birdsql/bird23-train-filtered/resolve/"
    "4068469807b255fcfc0816bdd520946fe460d256/data/"
    "train-00000-of-00001.jsonl")

# SHA-256 of each small file, checked on 6 Dec 2026
EXPECTED_SHA256 = {
    "train.json":
        "abf17d3def22f56f41b3e139b94bba3fa4a986280abcbf6df2d7f30150695520",
    "train_tables.json":
        "85300c745b263db88a5e0cdf083e8b2427d90272e954bc8c5f92aa1dc66c836b",
    "train_filtered.jsonl":
        "2ee64aa593e1adc59be7d5b9ce2395372a8ee27fdd94a3fb4d2fe09f3cd34bc8",
}

OUT_DIR = Path("data/bird/train")
CHUNK = 1024 * 1024


class RemoteFile(io.RawIOBase):
    """Read-only, seekable view of a remote file using HTTP Range requests.

    One request stays open while reading forwards; a seek closes it and
    the next read opens a new one at the new position.
    """

    def __init__(self, url, size):
        """Point at a remote file of known size, starting at byte 0."""
        self.url = url
        self.size = size
        self.pos = 0
        self.response = None

    def readable(self):
        """Report that the stream can be read."""
        return True

    def seekable(self):
        """Report that the stream can seek."""
        return True

    def tell(self):
        """Return the current byte position."""
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        """Move to a new position, dropping the open request if it moved."""
        new_pos = {io.SEEK_SET: offset, io.SEEK_CUR: self.pos + offset,
                   io.SEEK_END: self.size + offset}[whence]
        if new_pos != self.pos:
            self._close_response()
        self.pos = new_pos
        return self.pos

    def readinto(self, buffer):
        """Fill buffer from the remote file via a Range request."""
        if self.pos >= self.size:
            return 0
        if self.response is None:
            request = urllib.request.Request(
                self.url, headers={"Range": f"bytes={self.pos}-"})
            self.response = urllib.request.urlopen(request, timeout=60)
            # 206 means the server honoured the range request
            if self.response.status != 206:
                raise RuntimeError("Server ignored the Range header")
        n = self.response.readinto(buffer)
        self.pos += n
        return n

    def _close_response(self):
        """Close the open HTTP response, if any."""
        if self.response is not None:
            self.response.close()
            self.response = None

    def close(self):
        """Close the open response and the stream."""
        self._close_response()
        super().close()


class PushbackStream:
    """Wrap a stream so bytes read too early can be handed back."""

    def __init__(self, stream):
        """Wrap a stream with an empty pushback buffer."""
        self.stream = stream
        self.buffer = b""

    def read(self, n):
        """Return up to n bytes, pushed-back bytes first."""
        while len(self.buffer) < n:
            chunk = self.stream.read(CHUNK)
            if not chunk:
                break
            self.buffer += chunk
        data, self.buffer = self.buffer[:n], self.buffer[n:]
        return data

    def unread(self, data):
        """Put bytes back so the next read returns them first."""
        self.buffer = data + self.buffer


def sha256_of(path):
    """Return the SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def check_sha256(path, name):
    """Stop the script if a file does not match its expected hash."""
    actual = sha256_of(path)
    if actual != EXPECTED_SHA256[name]:
        raise RuntimeError(f"{name}: SHA-256 {actual} does not match")
    print(f"  {name}: SHA-256 OK")


def copy_inflated(stream, out_file):
    """Inflate one deflate stream from `stream` into `out_file`.

    Returns the CRC-32 of the output. Bytes read past the end of the
    deflate stream are pushed back for the next header.
    """
    inflater = zlib.decompressobj(-15)
    crc = 0
    while not inflater.eof:
        chunk = stream.read(CHUNK)
        if not chunk:
            raise RuntimeError("Archive ended in the middle of a file")
        data = inflater.decompress(chunk)
        crc = zlib.crc32(data, crc)
        if out_file is not None:
            out_file.write(data)
    stream.unread(inflater.unused_data)
    return crc


def read_descriptor(stream, zip64):
    """Read the data descriptor after a file and return its CRC-32."""
    size_bytes = 8 if zip64 else 4
    first = stream.read(4)
    # The descriptor signature is optional in the zip format
    if first == b"PK\x07\x08":
        first = stream.read(4)
    stream.read(2 * size_bytes)
    return struct.unpack("<I", first)[0]


def has_zip64_field(extra):
    """Return True if a header's extra field holds 64-bit sizes."""
    pos = 0
    while pos + 4 <= len(extra):
        field_id, size = struct.unpack("<HH", extra[pos:pos + 4])
        if field_id == 0x0001:
            return True
        pos += 4 + size
    return False


def extract_databases(inner_stream, wanted):
    """Walk the inner zip header by header and save the wanted databases.

    Stops as soon as every wanted database has been saved.
    """
    stream = PushbackStream(inner_stream)
    remaining = set(wanted)
    while remaining:
        header = stream.read(30)
        if header[:4] != b"PK\x03\x04":
            raise RuntimeError(f"Archive ended; still missing {remaining}")
        flags, method = struct.unpack("<HH", header[6:10])
        crc, comp_size = struct.unpack("<II", header[14:22])
        name_len, extra_len = struct.unpack("<HH", header[26:30])
        name = stream.read(name_len).decode("utf-8")
        extra = stream.read(extra_len)
        zip64 = has_zip64_field(extra)

        # Expected path: train_databases/<db_id>/<db_id>.sqlite
        parts = name.split("/")
        db_id = parts[1] if len(parts) == 3 else None
        keep = db_id in remaining and name.endswith(f"{db_id}.sqlite")
        target = OUT_DIR / "train_databases" / db_id / parts[2] if keep \
            else None

        out_file = None
        if keep:
            target.parent.mkdir(parents=True, exist_ok=True)
            out_file = open(target, "wb")
        try:
            if flags & 0x08:
                # Size unknown up front: inflate until the stream ends
                actual_crc = copy_inflated(stream, out_file)
                crc = read_descriptor(stream, zip64)
            elif method == 8:
                actual_crc = copy_inflated(stream, out_file)
            else:
                data = stream.read(comp_size)
                actual_crc = zlib.crc32(data)
                if out_file is not None:
                    out_file.write(data)
        finally:
            if out_file is not None:
                out_file.close()

        if keep:
            if actual_crc != crc:
                raise RuntimeError(f"{db_id}: CRC-32 mismatch, corrupt file")
            remaining.discard(db_id)
            print(f"  {db_id}: saved, CRC-32 OK, "
                  f"SHA-256 {sha256_of(target)}")


def download(url, path):
    """Download a whole small file."""
    with urllib.request.urlopen(url, timeout=60) as response:
        path.write_bytes(response.read())


def main():
    """Fetch the train questions, the cleaned list and six databases."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    remote = io.BufferedReader(RemoteFile(TRAIN_ZIP_URL, TRAIN_ZIP_SIZE),
                               buffer_size=CHUNK)
    outer = zipfile.ZipFile(remote)

    print("Step 1: question files from train.zip")
    for name in ("train.json", "train_tables.json"):
        (OUT_DIR / name).write_bytes(outer.read(f"train/{name}"))
        check_sha256(OUT_DIR / name, name)

    print("Step 2: cleaned question list from Hugging Face")
    download(FILTERED_URL, OUT_DIR / "train_filtered.jsonl")
    check_sha256(OUT_DIR / "train_filtered.jsonl", "train_filtered.jsonl")

    print(f"Step 3: databases {', '.join(TUNING_DBS)}")
    with outer.open("train/train_databases.zip") as inner:
        extract_databases(inner, TUNING_DBS)
    print(f"Downloaded {remote.raw.pos / 1e6:.0f} MB of train.zip in total")

    # Keep a record of exactly what was fetched
    record = {name: sha256_of(path) for name, path in sorted(
        (p.relative_to(OUT_DIR).as_posix(), p)
        for p in OUT_DIR.rglob("*") if p.is_file())}
    (OUT_DIR / "fetch_record.json").write_text(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
