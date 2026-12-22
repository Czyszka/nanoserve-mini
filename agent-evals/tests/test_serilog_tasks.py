import io
import json
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest
from karotte import EvaluationRunConfig

import environment
import environment.tasks.serilog as serilog_mod

PILOT_ROOT = Path(__file__).resolve().parents[1]


def _config() -> EvaluationRunConfig:
    return EvaluationRunConfig(
        run_id="test_run",
        task_id="serilog-1890",
        model="test_model",
        model_api_key="test_key",
    )


def _make_snapshot(path: Path, commit: str, files: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tar:
        for name, content in files.items():
            data = content.encode()
            info = tarfile.TarInfo(name=f"serilog-{commit}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def test_serilog_tasks_registered():
    ids = {cls.id for cls in environment.get_tasks()}
    serilog_ids = sorted(i for i in ids if i.startswith("serilog-"))
    manifest = json.loads((PILOT_ROOT / "serilog_manifest.json").read_text())
    expected = sorted(
        t["instance_id"].replace("serilog__serilog-", "serilog-")
        for t in manifest["tasks"]
    )
    assert serilog_ids == expected
    assert len(serilog_ids) == 12


def test_task_configs_match_manifest():
    manifest = json.loads((PILOT_ROOT / "serilog_manifest.json").read_text())
    configs = json.loads(
        (
            PILOT_ROOT / "src/environment/tasks/serilog/task_configs/task_configs.json"
        ).read_text()
    )
    by_id = {c["instance_id"]: c for c in configs}
    assert len(by_id) == len(manifest["tasks"])
    for task in manifest["tasks"]:
        cfg = by_id[task["instance_id"]]
        assert cfg["base_commit"] == task["base_commit"]
        assert cfg["sdk"] == task["sdk"]
        assert cfg["task_id"] == task["instance_id"].replace(
            "serilog__serilog-", "serilog-"
        )


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_extract_snapshot_and_init_base_commit(tmp_path):
    commit = "a" * 40
    tarball = tmp_path / f"{commit}.tar.gz"
    _make_snapshot(tarball, commit, {"src/Foo.cs": "class Foo {}\n"})

    dest = tmp_path / "repo"
    serilog_mod.extract_snapshot(tarball, dest, expected_commit=commit)
    assert (dest / "src" / "Foo.cs").read_text() == "class Foo {}\n"
    assert not (dest / ".git").exists()

    base = serilog_mod.init_base_commit(dest)
    assert len(base) == 40
    count = subprocess.run(
        ["git", "-C", str(dest), "rev-list", "--count", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert count == "1"
    remotes = subprocess.run(
        ["git", "-C", str(dest), "remote"], check=True, capture_output=True, text=True
    ).stdout.strip()
    assert remotes == ""


def test_extract_snapshot_rejects_bad_prefix_or_traversal(tmp_path):
    commit = "b" * 40
    wrong_prefix = tmp_path / "wrong.tar.gz"
    with tarfile.open(wrong_prefix, "w:gz") as tar:
        data = b"x"
        info = tarfile.TarInfo(name="other-prefix/file.cs")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    with pytest.raises(ValueError, match="unexpected snapshot prefix"):
        serilog_mod.extract_snapshot(
            wrong_prefix, tmp_path / "d1", expected_commit=commit
        )

    traversal = tmp_path / "traversal.tar.gz"
    with tarfile.open(traversal, "w:gz") as tar:
        data = b"x"
        info = tarfile.TarInfo(name=f"serilog-{commit}/../escape.cs")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    with pytest.raises(ValueError, match="unsafe path"):
        serilog_mod.extract_snapshot(traversal, tmp_path / "d2", expected_commit=commit)


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_pre_hook_and_instructions(tmp_path, monkeypatch):
    task_cls = next(cls for cls in environment.get_tasks() if cls.id == "serilog-1890")
    commit = task_cls.task_config.base_commit
    instance_id = task_cls.task_config.instance_id
    data_dir = tmp_path / "root_data"
    record = {
        "instance_id": instance_id,
        "repo": "serilog/serilog",
        "sdk": "7.0.102",
        "student": {"problem_statement": "Fix the disposal bug."},
        "judge": {
            "base_commit": commit,
            "test_patch": "diff --git a/test b/test",
            "FAIL_TO_PASS": ["Test.Fails"],
            "PASS_TO_PASS": [],
        },
    }
    tasks_dir = data_dir / "tasks"
    tasks_dir.mkdir(parents=True)
    (tasks_dir / f"{instance_id}.json").write_text(json.dumps(record))
    _make_snapshot(
        data_dir / "snapshots" / f"{commit}.tar.gz",
        commit,
        {"src/Serilog/Log.cs": "class Log {}\n"},
    )

    workdir = tmp_path / "workdir"
    monkeypatch.setattr(serilog_mod, "SERILOG_DATA_DIR", data_dir)
    monkeypatch.setattr(serilog_mod, "STUDENT_WORKDIR", workdir)
    monkeypatch.setattr(serilog_mod, "_chown_tree", lambda *_: None)
    monkeypatch.setattr(serilog_mod, "stash_task_configs", lambda *_: None)

    task = task_cls(_config())
    metadata = task.pre_hook()
    repo = workdir / "serilog"
    assert (repo / "src" / "Serilog" / "Log.cs").exists()
    assert metadata["base_commit"] == commit
    assert metadata["base_repo_commit"]
    assert not (repo / "test").exists()

    step = task.steps[0]
    instructions = step.instructions
    assert "Fix the disposal bug." in instructions
    assert str(repo) in instructions
