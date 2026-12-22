#!/usr/bin/env python3
"""Validate the serilog scorer inside the Karotte image (no network needed).

Builds a synthetic student repo from a snapshot (with gold patch or empty),
stashes the task config into the ProtectedStore, runs the real
`environment.tasks.serilog.scoring_script` subprocess and records the result.
"""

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
from environment.tasks.serilog import extract_snapshot, init_base_commit

SERILOG_DATA_DIR = ROOT_DATA_DIR / "serilog"


def score_case(task_cls, gold_patch: str | None) -> dict:
    cfg = task_cls.task_config
    commit = cfg.base_commit
    snapshot = SERILOG_DATA_DIR / "snapshots" / f"{commit}.tar.gz"
    with tempfile.TemporaryDirectory(prefix="serilog_val_") as tmp:
        student = Path(tmp) / "serilog"
        extract_snapshot(snapshot, student, expected_commit=commit)
        init_base_commit(student)
        if gold_patch is not None:
            applied = subprocess.run(
                [
                    "git",
                    "-C",
                    str(student),
                    "apply",
                    "--whitespace=nowarn",
                    "-",
                ],
                input=gold_patch,
                capture_output=True,
                text=True,
            )
            if applied.returncode != 0:
                return {"error": "gold_apply_failed", "stderr": applied.stderr[:1000]}
        stash_task_configs("serilog", cfg, task_cls.task_calibration)
        out_path = Path(tmp) / "score.json"
        started = time.time()
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "environment.tasks.serilog.scoring_script",
                str(student),
                str(out_path),
            ],
            capture_output=True,
            text=True,
            timeout=1200,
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
    patches = {
        x["instance_id"]: x["patch"]
        for x in dataset
        if x.get("repo") == "serilog/serilog"
    }
    task_classes = {
        cls.id: cls for cls in environment.get_tasks() if cls.id.startswith("serilog-")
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
