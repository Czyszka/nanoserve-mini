#!/usr/bin/env python3
"""Prepare controlled SWE-Sharp-Bench multi-repo task data for Karotte.

Reads `swe_sharp_manifest.json` (allowlists, pinned tasks, snapshot hashes),
the dataset and local pinned snapshot tarballs (codeload archives), verifies
sha256/size, and writes only allowlisted fields to `root_data/swe_sharp/`.
No network access is used here; `patch` (gold) and `hints_text` are never read
into the output.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = PROJECT_ROOT / "swe_sharp_manifest.json"
DEFAULT_DATASET = Path(
    os.environ.get(
        "SWE_SHARP_DATASET",
        "~/work/prose/misc/SWE-Sharp-Bench/harness/data/tasks/swe-sharp-bench.json",
    )
).expanduser()
DEFAULT_SNAPSHOT_SOURCE = Path(
    os.environ.get("SWE_SHARP_SNAPSHOTS", "~/work/swe_sharp_snapshots")
).expanduser()
DEFAULT_OUT_DIR = PROJECT_ROOT / "root_data" / "swe_sharp"

FORBIDDEN_FIELDS = frozenset(
    {"patch", "hints_text", "created_at", "pull_number", "version"}
)


def pick_fields(
    instance: dict[str, Any], allowed: list[str], *, where: str
) -> dict[str, Any]:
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


def _copy_verified_snapshot(source: Path, dest: Path, expected: dict[str, Any]) -> None:
    if not source.exists():
        raise FileNotFoundError(f"snapshot not found: {source}")
    data = source.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected["sha256"]:
        raise ValueError(
            f"snapshot {source.name}: sha256 mismatch (got {digest}, expected {expected['sha256']})"
        )
    if len(data) != expected["size"]:
        raise ValueError(
            f"snapshot {source.name}: size mismatch (got {len(data)}, expected {expected['size']})"
        )
    dest.write_bytes(data)


def prepare(
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
    dataset_path: Path = DEFAULT_DATASET,
    snapshot_source: Path = DEFAULT_SNAPSHOT_SOURCE,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> None:
    manifest = json.loads(manifest_path.read_text())
    tasks = manifest["tasks"]
    task_ids = {t["instance_id"] for t in tasks}
    if len(task_ids) != len(tasks):
        raise ValueError("duplicate instance_id in manifest")
    task_ids_by_id = {t["instance_id"]: t["task_id"] for t in tasks}
    if len(set(task_ids_by_id.values())) != len(tasks):
        raise ValueError("duplicate task_id in manifest")

    dataset = json.loads(dataset_path.read_text())
    instances = {x["instance_id"]: x for x in dataset if x["instance_id"] in task_ids}
    if set(instances) != task_ids:
        missing = sorted(task_ids - set(instances))
        raise ValueError(f"dataset/manifest mismatch: missing={missing}")
    for instance_id, instance in instances.items():
        expected_repo = next(
            t["repo"] for t in tasks if t["instance_id"] == instance_id
        )
        if instance.get("repo") != expected_repo:
            raise ValueError(
                f"{instance_id}: repo {instance.get('repo')!r} != {expected_repo!r}"
            )

    snapshots_dir = out_dir / "snapshots"
    tasks_dir = out_dir / "tasks"
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    tasks_dir.mkdir(parents=True, exist_ok=True)

    for key, expected in sorted(manifest["snapshots"].items()):
        _copy_verified_snapshot(
            snapshot_source / f"{key}.tar.gz",
            snapshots_dir / f"{key}.tar.gz",
            expected,
        )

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
            "task_id": task["task_id"],
            "instance_id": instance_id,
            "repo": task["repo"],
            "slug": task["slug"],
            "base_commit": task["base_commit"],
            "sdk": task["sdk"],
            "solution": task["solution"],
            "test_args": list(task.get("test_args", [])),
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
    parser.add_argument("--snapshot-source", type=Path, default=DEFAULT_SNAPSHOT_SOURCE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    prepare(
        manifest_path=args.manifest,
        dataset_path=args.dataset,
        snapshot_source=args.snapshot_source,
        out_dir=args.out_dir,
    )
    print(f"swe_sharp data prepared in {args.out_dir}")


if __name__ == "__main__":
    main(sys.argv[1:])
