# Starts each writer's dev-1106 folder from its old dev run. Rows whose
# question and evidence did not change are copied over (the model saw the
# same input), with the new difficulty label; the rest are left out, so the
# runner's usual "skip what is in the log" step reruns only those. Each new
# folder gets a reused.json saying where its copied rows came from. No model
# calls, so it is free; folders that already have a log are left alone.
# Run from the repo root: python -m evaluation.splice_dev1106


import json
import os

from evaluation.bird_data import check_complete, load_split


# Old dev runs (one folder per writer) and where their dev-1106 runs go.
old_root = "results/final/dev"
new_root = "results/final/dev_1106"


def splice(old_dir: str, new_dir: str):
    """Copy the reusable rows of one old run into its new folder."""
    new_log = os.path.join(new_dir, "log.jsonl")
    # Never overwrite a folder the runner may already have added to.
    if os.path.exists(new_log):
        print(f"{new_dir}: already has a log, left alone")
        return
    with open(os.path.join(old_dir, "manifest.json")) as f:
        manifest = json.load(f)
    with open(os.path.join(old_dir, "log.jsonl")) as f:
        rows = sorted((json.loads(line) for line in f),
                      key=lambda r: r["question_id"])
    old = {q["question_id"]: q for q in load_split(manifest["split"])}
    new = {q["question_id"]: q for q in load_split("dev1106")}
    # Only a finished old run can be carried over.
    check_complete(rows, list(old.values()))

    reused, rerun = [], []
    for row in rows:
        before, after = old[row["question_id"]], new[row["question_id"]]
        # Exact match: even a whitespace change is new input to the model.
        if (before["question"], before["evidence"]) == (
                after["question"], after["evidence"]):
            reused.append({**row, "difficulty": after["difficulty"]})
        else:
            rerun.append(row["question_id"])

    os.makedirs(new_dir, exist_ok=True)
    with open(new_log, "w") as f:
        f.writelines(json.dumps(row) + "\n" for row in reused)
    # The new rows get their own manifest.json from the runner; this file
    # records the old run (and its commit) behind the copied rows.
    with open(os.path.join(new_dir, "reused.json"), "w") as f:
        json.dump({"source": old_dir,
                   "source_split": manifest["split"],
                   "source_git_commit": manifest["git_commit"],
                   "source_models": manifest["models"],
                   "reused": [r["question_id"] for r in reused],
                   "rerun": rerun}, f, indent=2)
    print(f"{new_dir}: {len(reused)} rows reused, {len(rerun)} to rerun")


def main():
    """Splice every writer's old dev run into its dev-1106 folder."""
    for writer in sorted(os.listdir(old_root)):
        if os.path.isfile(os.path.join(old_root, writer, "log.jsonl")):
            splice(os.path.join(old_root, writer),
                   os.path.join(new_root, writer))


if __name__ == "__main__":
    main()
