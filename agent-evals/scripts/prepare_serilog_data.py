#!/usr/bin/env python3
"""Prepare controlled serilog task data for the Karotte pilot.

Reads `serilog_manifest.json` (allowlists, pinned base commits, snapshot
hashes), the SWE-Sharp-Bench dataset and a local git mirror, then writes only
allowlisted fields and verified repository snapshots into `root_data/serilog/`.

No network access is used: snapshots come from `git archive` on the local
mirror (at the pinned commit), and their sha256 must match the manifest.
`patch` (gold) and `hints_text` are never read into the output.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = PROJECT_ROOT / "serilog_manifest.json"
DEFAULT_DATASET = Path(
    os.environ.get(
        "SERILOG_DATASET",
        "~/work/prose/misc/SWE-Sharp-Bench/harness/data/tasks/swe-sharp-bench.json",
    )
).expanduser()
DEFAULT_MIRROR = Path(
    os.environ.get("SERILOG_MIRROR", "~/work/serilog.git")
).expanduser()
DEFAULT_OUT_DIR = PROJECT_ROOT / "root_data" / "serilog"

FORBIDDEN_FIELDS = frozenset(
    {"patch", "hints_text", "created_at", "pull_number", "version"}
)


def pick_fields(
    instance: dict[str, Any], allowed: list[str], *, where: str
) -> dict[str, Any]:
    """Return only allowlisted fields; fail if a required one is missing."""
    picked: dict[str, Any] = {}
    for key in allowed:
        if key not in instance:
            raise ValueError(f"{where}: missing allowlisted field {key!r}")
        picked[key] = instance[key]
    forbidden = FORBIDDEN_FIELDS.intersection(picked)
    if forbidden:
        raise ValueError(f"{where}: forbidden fields in allowlist: {sorted(forbidden)}")
    return picked


def _assert_no_forbidden_keys(value: Any, *, where: str) -> None:
    if isinstance(value, dict):
        found = FORBIDDEN_FIELDS.intersection(value)
        if found:
            raise ValueError(f"{where}: forbidden fields present: {sorted(found)}")
        for child in value.values():
            _assert_no_forbidden_keys(child, where=where)
    elif isinstance(value, list):
        for child in value:
            _assert_no_forbidden_keys(child, where=where)


def _normalize_test_list(value: Any, *, key: str, instance_id: str) -> list[str]:
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{instance_id}: {key} is not a list of strings")
    return value


def snapshot_archive(mirror: Path, commit: str) -> bytes:
    """Create a deterministic tar.gz snapshot of `commit` (no history)."""
    if not mirror.exists():
        raise FileNotFoundError(f"git mirror not found: {mirror}")
    subprocess.run(
        ["git", "-C", str(mirror), "cat-file", "-e", f"{commit}^{{commit}}"],
        check=True,
        capture_output=True,
    )
    result = subprocess.run(
        [
            "git",
            "-C",
            str(mirror),
            "archive",
            "--format=tar.gz",
            f"--prefix=serilog-{commit}/",
            commit,
        ],
        check=True,
        capture_output=True,
    )
    return result.stdout


def _verify_snapshot(commit: str, data: bytes, expected: dict[str, Any]) -> None:
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected["sha256"]:
        raise ValueError(
            f"snapshot {commit}: sha256 mismatch (got {digest}, expected {expected['sha256']})"
        )
    if len(data) != expected["size"]:
        raise ValueError(
            f"snapshot {commit}: size mismatch (got {len(data)}, expected {expected['size']})"
        )


def prepare(
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
    dataset_path: Path = DEFAULT_DATASET,
    mirror: Path = DEFAULT_MIRROR,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> None:
    manifest = json.loads(manifest_path.read_text())
    repo = manifest["repo"]
    tasks = manifest["tasks"]
    task_ids = {t["instance_id"] for t in tasks}
    if len(task_ids) != len(tasks):
        raise ValueError("duplicate instance_id in manifest")

    dataset = json.loads(dataset_path.read_text())
    instances = {x["instance_id"]: x for x in dataset if x.get("repo") == repo}
    if set(instances) != task_ids:
        missing = sorted(task_ids - set(instances))
        extra = sorted(set(instances) - task_ids)
        raise ValueError(f"dataset/manifest mismatch: missing={missing} extra={extra}")

    snapshots_dir = out_dir / "snapshots"
    tasks_dir = out_dir / "tasks"
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    tasks_dir.mkdir(parents=True, exist_ok=True)

    for commit, expected in sorted(manifest["snapshots"].items()):
        data = snapshot_archive(mirror, commit)
        _verify_snapshot(commit, data, expected)
        (snapshots_dir / f"{commit}.tar.gz").write_bytes(data)

    allow_student = manifest["allowlist"]["student"]
    allow_judge = manifest["allowlist"]["judge"]
    for task in tasks:
        instance_id = task["instance_id"]
        instance = instances[instance_id]
        if instance["base_commit"] != task["base_commit"]:
            raise ValueError(f"{instance_id}: base_commit differs from manifest")
        judge = pick_fields(instance, allow_judge, where=f"{instance_id}.judge")
        for key in ("FAIL_TO_PASS", "PASS_TO_PASS"):
            judge[key] = _normalize_test_list(
                judge[key], key=key, instance_id=instance_id
            )
        record = {
            "instance_id": instance_id,
            "repo": repo,
            "sdk": task["sdk"],
            "student": pick_fields(
                instance, allow_student, where=f"{instance_id}.student"
            ),
            "judge": judge,
        }
        _assert_no_forbidden_keys(record, where=instance_id)
        (tasks_dir / f"{instance_id}.json").write_text(
            json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        )

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--mirror", type=Path, default=DEFAULT_MIRROR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    prepare(
        manifest_path=args.manifest,
        dataset_path=args.dataset,
        mirror=args.mirror,
        out_dir=args.out_dir,
    )
    print(f"serilog data prepared in {args.out_dir}")


if __name__ == "__main__":
    main(sys.argv[1:])
