# Downloads only the bits of the 8.9 GB BIRD train.zip the tuning set needs,
# using HTTP Range requests. Run: python -m data_prep.fetch_bird_train

import hashlib
import io
import json
import struct
import urllib.request
import zipfile
import zlib
from pathlib import Path

from data_prep.tuning_config import tuning_dbs

train_zip_url = "https://bird-bench.oss-cn-beijing.aliyuncs.com/train.zip"
train_zip_size = 8_919_543_554
filtered_url = (
    "https://huggingface.co/datasets/birdsql/bird23-train-filtered/resolve/"
    "4068469807b255fcfc0816bdd520946fe460d256/data/"
    "train-00000-of-00001.jsonl")

# The hash each small file should have, checked on 6 Dec 2026.
expected_sha256 = {
    "train.json":
        "abf17d3def22f56f41b3e139b94bba3fa4a986280abcbf6df2d7f30150695520",
    "train_tables.json":
        "85300c745b263db88a5e0cdf083e8b2427d90272e954bc8c5f92aa1dc66c836b",
    "train_filtered.jsonl":
        "2ee64aa593e1adc59be7d5b9ce2395372a8ee27fdd94a3fb4d2fe09f3cd34bc8",
}

out_dir = Path("data/bird/train")
chunk_size = 1024 * 1024


class RemoteFile(io.RawIOBase):
    """Lets zipfile read a remote file as if it were on disk."""

    # Reading forwards keeps one request open; a jump closes it and the
    # next read opens a new one from the new spot.

    def __init__(self, url, size):
        """Point at a remote file of known size, starting at the beginning."""
        self.url = url
        self.size = size
        self.pos = 0
        self.response = None

    def readable(self):
        """Tell zipfile the file can be read."""
        return True

    def seekable(self):
        """Tell zipfile the file can jump around."""
        return True

    def tell(self):
        """Say where in the file we are."""
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        """Jump to a new spot, closing the open request if we moved."""
        new_pos = {io.SEEK_SET: offset, io.SEEK_CUR: self.pos + offset,
                   io.SEEK_END: self.size + offset}[whence]
        if new_pos != self.pos:
            self._close_response()
        self.pos = new_pos
        return self.pos

    def readinto(self, buffer):
        """Read the next bytes, asking the server for just that range."""
        if self.pos >= self.size:
            return 0
        if self.response is None:
            request = urllib.request.Request(
                self.url, headers={"Range": f"bytes={self.pos}-"})
            self.response = urllib.request.urlopen(request, timeout=60)
            # 206 means the server sent just the part we asked for.
            if self.response.status != 206:
                raise RuntimeError("Server ignored the Range header")
        n = self.response.readinto(buffer)
        self.pos += n
        return n

    def _close_response(self):
        """Close the open download, if there is one."""
        if self.response is not None:
            self.response.close()
            self.response = None

    def close(self):
        """Close the download and the file."""
        self._close_response()
        super().close()


class PushbackStream:
    """A stream that lets bytes read too early be put back."""

    def __init__(self, stream):
        """Wrap a stream, with nothing put back yet."""
        self.stream = stream
        self.buffer = b""

    def read(self, n):
        """Read up to n bytes, starting with anything put back."""
        while len(self.buffer) < n:
            chunk = self.stream.read(chunk_size)
            if not chunk:
                break
            self.buffer += chunk
        data, self.buffer = self.buffer[:n], self.buffer[n:]
        return data

    def unread(self, data):
        """Put bytes back so the next read gets them first."""
        self.buffer = data + self.buffer


def sha256_of(path):
    """Work out a file's SHA-256 hash."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def check_sha256(path, name):
    """Stop if a file's hash is not the one we expect."""
    actual = sha256_of(path)
    if actual != expected_sha256[name]:
        raise RuntimeError(f"{name}: SHA-256 {actual} does not match")
    print(f"  {name}: SHA-256 OK")


def copy_inflated(stream, out_file):
    """Unpack one compressed file from the stream and return its CRC-32."""
    inflater = zlib.decompressobj(-15)
    # Bytes read past the end of this file belong to the next header,
    # so they get put back at the end.
    crc = 0
    while not inflater.eof:
        chunk = stream.read(chunk_size)
        if not chunk:
            raise RuntimeError("Archive ended in the middle of a file")
        data = inflater.decompress(chunk)
        crc = zlib.crc32(data, crc)
        if out_file is not None:
            out_file.write(data)
    stream.unread(inflater.unused_data)
    return crc


def read_descriptor(stream, zip64):
    """Read the small block after a file and return its CRC-32."""
    size_bytes = 8 if zip64 else 4
    first = stream.read(4)
    # The zip format lets this block start with or without a marker.
    if first == b"PK\x07\x08":
        first = stream.read(4)
    stream.read(2 * size_bytes)
    return struct.unpack("<I", first)[0]


def has_zip64_field(extra):
    """Check whether a header uses the 64-bit (zip64) size fields."""
    pos = 0
    while pos + 4 <= len(extra):
        field_id, size = struct.unpack("<HH", extra[pos:pos + 4])
        if field_id == 0x0001:
            return True
        pos += 4 + size
    return False


def extract_databases(inner_stream, wanted):
    """Read the inner zip file by file, saving only the wanted databases."""
    # It stops as soon as it has every wanted database.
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

        # Paths look like train_databases/<db_id>/<db_id>.sqlite
        parts = name.split("/")
        db_id = parts[1] if len(parts) == 3 else None
        keep = db_id in remaining and name.endswith(f"{db_id}.sqlite")
        target = out_dir / "train_databases" / db_id / parts[2] if keep \
            else None

        out_file = None
        if keep:
            target.parent.mkdir(parents=True, exist_ok=True)
            out_file = open(target, "wb")
        try:
            if flags & 0x08:
                # No size given up front, so unpack until the file ends.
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
    """Download a small file in one go."""
    with urllib.request.urlopen(url, timeout=60) as response:
        path.write_bytes(response.read())


def main():
    """Get the train questions, the cleaned list and the six databases."""
    out_dir.mkdir(parents=True, exist_ok=True)
    remote = io.BufferedReader(RemoteFile(train_zip_url, train_zip_size),
                               buffer_size=chunk_size)
    outer = zipfile.ZipFile(remote)

    print("Step 1: question files from train.zip")
    for name in ("train.json", "train_tables.json"):
        (out_dir / name).write_bytes(outer.read(f"train/{name}"))
        check_sha256(out_dir / name, name)

    print("Step 2: cleaned question list from Hugging Face")
    download(filtered_url, out_dir / "train_filtered.jsonl")
    check_sha256(out_dir / "train_filtered.jsonl", "train_filtered.jsonl")

    print(f"Step 3: databases {', '.join(tuning_dbs)}")
    with outer.open("train/train_databases.zip") as inner:
        extract_databases(inner, tuning_dbs)
    print(f"Downloaded {remote.raw.pos / 1e6:.0f} MB of train.zip in total")

    # Save a list of exactly what was downloaded, with hashes.
    record = {name: sha256_of(path) for name, path in sorted(
        (p.relative_to(out_dir).as_posix(), p)
        for p in out_dir.rglob("*") if p.is_file())}
    (out_dir / "fetch_record.json").write_text(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
