import hashlib
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare_serilog_data.py"
_SPEC = importlib.util.spec_from_file_location("prepare_serilog_data", SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mod)


def test_pick_fields_only_allowlisted_and_rejects_forbidden():
    instance = {
        "problem_statement": "fix it",
        "patch": "GOLD PATCH",
        "hints_text": "hint",
        "base_commit": "abc",
        "test_patch": "tp",
        "FAIL_TO_PASS": ["a"],
        "PASS_TO_PASS": ["b"],
    }
    picked = mod.pick_fields(instance, ["problem_statement"], where="t")
    assert picked == {"problem_statement": "fix it"}

    with pytest.raises(ValueError, match="missing allowlisted field"):
        mod.pick_fields(instance, ["missing"], where="t")
    with pytest.raises(ValueError, match="forbidden fields"):
        mod.pick_fields(instance, ["patch"], where="t")


def _make_git_mirror(tmp_path: Path) -> tuple[Path, str]:
    mirror = tmp_path / "mirror.git"
    mirror.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=mirror, check=True)
    subprocess.run(
        ["git", "config", "user.email", "t@example.com"], cwd=mirror, check=True
    )
    subprocess.run(["git", "config", "user.name", "t"], cwd=mirror, check=True)
    (mirror / "Main.cs").write_text("class Main {}\n")
    subprocess.run(["git", "add", "Main.cs"], cwd=mirror, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=mirror, check=True)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=mirror,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return mirror, sha


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_prepare_writes_only_allowlisted_data_and_verified_snapshot(tmp_path):
    mirror, commit = _make_git_mirror(tmp_path)
    archive = mod.snapshot_archive(mirror, commit)
    digest = hashlib.sha256(archive).hexdigest()

    manifest = {
        "schema_version": 1,
        "repo": "serilog/serilog",
        "allowlist": {
            "student": ["problem_statement"],
            "judge": ["base_commit", "test_patch", "FAIL_TO_PASS", "PASS_TO_PASS"],
        },
        "snapshots": {commit: {"sha256": digest, "size": len(archive)}},
        "tasks": [
            {
                "instance_id": "serilog__serilog-1",
                "base_commit": commit,
                "sdk": "8.0.100",
            }
        ],
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest))

    dataset = [
        {
            "instance_id": "serilog__serilog-1",
            "repo": "serilog/serilog",
            "base_commit": commit,
            "problem_statement": "fix the bug",
            "patch": "GOLD PATCH",
            "hints_text": "hint",
            "test_patch": "diff --git a/test b/test",
            "FAIL_TO_PASS": ["Test.Fails"],
            "PASS_TO_PASS": ["Test.Passes"],
            "version": "0.1",
            "created_at": "2025-01-01",
            "pull_number": 1,
        }
    ]
    dataset_path = tmp_path / "dataset.json"
    dataset_path.write_text(json.dumps(dataset))

    out_dir = tmp_path / "out"
    mod.prepare(
        manifest_path=manifest_path,
        dataset_path=dataset_path,
        mirror=mirror,
        out_dir=out_dir,
    )

    assert (out_dir / "snapshots" / f"{commit}.tar.gz").read_bytes() == archive
    record = json.loads((out_dir / "tasks" / "serilog__serilog-1.json").read_text())
    assert record["instance_id"] == "serilog__serilog-1"
    assert record["sdk"] == "8.0.100"
    assert record["student"] == {"problem_statement": "fix the bug"}
    assert record["judge"] == {
        "base_commit": commit,
        "test_patch": "diff --git a/test b/test",
        "FAIL_TO_PASS": ["Test.Fails"],
        "PASS_TO_PASS": ["Test.Passes"],
    }
    text = (out_dir / "tasks" / "serilog__serilog-1.json").read_text()
    assert "GOLD PATCH" not in text
    assert "hints_text" not in text
    assert (out_dir / "manifest.json").exists()


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_prepare_rejects_snapshot_hash_mismatch(tmp_path):
    mirror, commit = _make_git_mirror(tmp_path)
    manifest = {
        "schema_version": 1,
        "repo": "serilog/serilog",
        "allowlist": {
            "student": ["problem_statement"],
            "judge": ["base_commit", "test_patch", "FAIL_TO_PASS", "PASS_TO_PASS"],
        },
        "snapshots": {commit: {"sha256": "0" * 64, "size": 1}},
        "tasks": [
            {
                "instance_id": "serilog__serilog-1",
                "base_commit": commit,
                "sdk": "8.0.100",
            }
        ],
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest))
    dataset_path = tmp_path / "dataset.json"
    dataset_path.write_text(
        json.dumps(
            [
                {
                    "instance_id": "serilog__serilog-1",
                    "repo": "serilog/serilog",
                    "base_commit": commit,
                    "problem_statement": "fix",
                    "test_patch": "tp",
                    "FAIL_TO_PASS": [],
                    "PASS_TO_PASS": [],
                }
            ]
        )
    )

    out_dir = tmp_path / "out"
    with pytest.raises(ValueError, match="sha256 mismatch"):
        mod.prepare(
            manifest_path=manifest_path,
            dataset_path=dataset_path,
            mirror=mirror,
            out_dir=out_dir,
        )
    assert not (out_dir / "snapshots" / f"{commit}.tar.gz").exists()
