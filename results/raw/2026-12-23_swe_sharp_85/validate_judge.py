#!/usr/bin/env python3
"""Validate the extended SWE-Sharp suite inside the Karotte image (offline)."""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import environment
from environment.paths import ROOT_DATA_DIR
from environment.suite import stash_task_configs
from environment.tasks.swe_sharp import extract_snapshot, init_base_commit

DATA_DIR = ROOT_DATA_DIR / "swe_sharp"


def score_case(task_cls, gold_patch: str | None) -> dict:
    cfg = task_cls.task_config
    record = json.loads((DATA_DIR / "tasks" / f"{cfg.instance_id}.json").read_text())
    commit = cfg.base_commit
    snapshot = DATA_DIR / "snapshots" / f"{record['slug']}-{commit}.tar.gz"
    with tempfile.TemporaryDirectory(prefix="swe_sharp_val_") as tmp:
        student = Path(tmp) / "repo"
        extract_snapshot(snapshot, student)
        init_base_commit(student)
        if gold_patch is not None:
            applied = subprocess.run(
                ["git", "-C", str(student), "apply", "--ignore-whitespace", "--whitespace=nowarn", "-"],
                input=gold_patch,
                capture_output=True,
                text=True,
            )
            if applied.returncode != 0:
                return {"error": "gold_apply_failed", "stderr": applied.stderr[:1000]}
        stash_task_configs("swe_sharp", cfg, task_cls.task_calibration)
        out_path = Path(tmp) / "score.json"
        started = time.time()
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "environment.tasks.swe_sharp.scoring_script",
                str(student),
                str(out_path),
            ],
            capture_output=True,
            text=True,
            timeout=2400,
        )
        elapsed = round(time.time() - started, 1)
        if not out_path.exists():
            return {
                "error": "no_output",
                "returncode": proc.returncode,
                "stdout": proc.stdout[-1000:],
                "stderr": proc.stderr[-1000:],
            }
        result = json.loads(out_path.read_text())
        result["elapsed_s"] = elapsed
        return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--mode", choices=["gold", "empty"], required=True)
    parser.add_argument("--instances", default="")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    dataset = json.loads(args.dataset.read_text())
    patches = {x["instance_id"]: x["patch"] for x in dataset}
    task_classes = {
        cls.id: cls
        for cls in environment.get_tasks()
        if not cls.id.startswith("serilog-")
    }
    # Only the 12 swe_sharp task ids are in this suite; filter to registered configs
    task_classes = {
        k: v for k, v in task_classes.items() if hasattr(v, "task_config")
    }
    selected = (
        [s.strip() for s in args.instances.split(",") if s.strip()]
        if args.instances
        else sorted(task_classes)
    )
    results = {}
    for task_id in selected:
        task_cls = task_classes[task_id]
        patch = (
            patches[task_cls.task_config.instance_id]
            if args.mode == "gold"
            else None
        )
        res = score_case(task_cls, patch)
        results[task_id] = res
        print(
            task_id,
            args.mode,
            "score=",
            res.get("score"),
            "err=",
            res.get("error"),
            flush=True,
        )
    args.out.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
