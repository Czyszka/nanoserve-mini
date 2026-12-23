import hashlib
import importlib.util
import io
import json
import shutil
import tarfile
from pathlib import Path

import pytest
from karotte import EvaluationRunConfig

import environment
import environment.tasks.swe_sharp as swe_mod

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "prepare_swe_sharp_data", ROOT / "scripts/prepare_swe_sharp_data.py"
)
assert SPEC is not None and SPEC.loader is not None
prep = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prep)


def _config() -> EvaluationRunConfig:
    return EvaluationRunConfig(
        run_id="test_run",
        task_id="polly-2068",
        model="test_model",
        model_api_key="test_key",
    )


def _tar(path: Path, top: str, files: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tar:
        for name, content in files.items():
            data = content.encode()
            info = tarfile.TarInfo(name=f"{top}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def test_swe_sharp_tasks_and_configs_match_manifest():
    manifest = json.loads((ROOT / "swe_sharp_manifest.json").read_text())
    expected = sorted(t["task_id"] for t in manifest["tasks"])
    registered = sorted(
        cls.id for cls in environment.get_tasks() if not cls.id.startswith("serilog-")
    )
    # Other suites may exist; ensure our ids are present and config pins match.
    for tid in expected:
        assert tid in registered
    configs = json.loads(
        (
            ROOT / "src/environment/tasks/swe_sharp/task_configs/task_configs.json"
        ).read_text()
    )
    by_id = {c["instance_id"]: c for c in configs}
    assert len(by_id) == len(manifest["tasks"])
    for task in manifest["tasks"]:
        cfg = by_id[task["instance_id"]]
        assert cfg["task_id"] == task["task_id"]
        assert cfg["base_commit"] == task["base_commit"]
        assert cfg["sdk"] == task["sdk"]
        assert cfg["repo"] == task["repo"]


def test_extract_snapshot_strips_single_top_dir(tmp_path):
    commit = "a" * 40
    tarball = tmp_path / "snap.tar.gz"
    _tar(tarball, f"Repo-{commit}", {"src/File.cs": "class F {}\n"})
    dest = tmp_path / "repo"
    swe_mod.extract_snapshot(tarball, dest)
    assert (dest / "src/File.cs").read_text() == "class F {}\n"
    two_tops = tmp_path / "bad.tar.gz"
    with tarfile.open(two_tops, "w:gz") as tar:
        for name in ("a/x.cs", "b/y.cs"):
            data = b"x"
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    with pytest.raises(ValueError, match="one top-level directory"):
        swe_mod.extract_snapshot(two_tops, tmp_path / "bad")


def test_prepare_controls_fields_and_snapshots(tmp_path):
    commit = "b" * 40
    snapdir = tmp_path / "snapshots"
    snapdir.mkdir()
    tarball = snapdir / f"polly-{commit}.tar.gz"
    _tar(tarball, f"Polly-{commit}", {"Polly.sln": "sln\n"})
    digest = hashlib.sha256(tarball.read_bytes()).hexdigest()
    manifest = {
        "suite": "swe_sharp",
        "allowlist": {
            "student": ["problem_statement"],
            "judge": ["base_commit", "test_patch", "FAIL_TO_PASS", "PASS_TO_PASS"],
        },
        "snapshots": {
            f"polly-{commit}": {
                "sha256": digest,
                "size": tarball.stat().st_size,
                "url": "",
            }
        },
        "tasks": [
            {
                "task_id": "polly-1",
                "instance_id": "polly-1",
                "repo": "App-vNext/Polly",
                "slug": "polly",
                "base_commit": commit,
                "sdk": "8.0.404",
                "solution": "Polly.sln",
                "test_args": ["--framework=net8.0"],
            }
        ],
    }
    dataset = [
        {
            "instance_id": "polly-1",
            "repo": "App-vNext/Polly",
            "base_commit": commit,
            "problem_statement": "fix it",
            "patch": "GOLD",
            "hints_text": "hint",
            "test_patch": "tp",
            "FAIL_TO_PASS": ["T.F"],
            "PASS_TO_PASS": [],
        }
    ]
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "dataset.json").write_text(json.dumps(dataset))
    out = tmp_path / "out"
    prep.prepare(
        manifest_path=tmp_path / "manifest.json",
        dataset_path=tmp_path / "dataset.json",
        snapshot_source=snapdir,
        out_dir=out,
    )
    assert (
        out / "snapshots" / f"polly-{commit}.tar.gz"
    ).read_bytes() == tarball.read_bytes()
    record = json.loads((out / "tasks" / "polly-1.json").read_text())
    assert record["solution"] == "Polly.sln"
    assert record["test_args"] == ["--framework=net8.0"]
    assert record["student"] == {"problem_statement": "fix it"}
    text = (out / "tasks" / "polly-1.json").read_text()
    assert "GOLD" not in text
    assert "hints_text" not in text


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_pre_hook_prepares_repo(tmp_path, monkeypatch):
    task_cls = next(cls for cls in environment.get_tasks() if cls.id == "polly-2068")
    commit = task_cls.task_config.base_commit
    slug = task_cls.task_config.slug
    data_dir = tmp_path / "root_data"
    record = {
        "task_id": "polly-2068",
        "instance_id": task_cls.task_config.instance_id,
        "repo": "App-vNext/Polly",
        "slug": slug,
        "base_commit": commit,
        "sdk": "8.0.404",
        "solution": "Polly.sln",
        "test_args": ["--framework=net8.0"],
        "student": {"problem_statement": "Fix it."},
        "judge": {
            "base_commit": commit,
            "test_patch": "tp",
            "FAIL_TO_PASS": ["T.F"],
            "PASS_TO_PASS": [],
        },
    }
    (data_dir / "tasks").mkdir(parents=True)
    (data_dir / "tasks" / f"{task_cls.task_config.instance_id}.json").write_text(
        json.dumps(record)
    )
    _tar(
        data_dir / "snapshots" / f"{slug}-{commit}.tar.gz",
        f"Polly-{commit}",
        {"Polly.sln": "sln\n"},
    )
    workdir = tmp_path / "workdir"
    monkeypatch.setattr(swe_mod, "SWE_SHARP_DATA_DIR", data_dir)
    monkeypatch.setattr(swe_mod, "STUDENT_WORKDIR", workdir)
    monkeypatch.setattr(swe_mod, "_chown_tree", lambda *_: None)
    monkeypatch.setattr(swe_mod, "stash_task_configs", lambda *_: None)

    task = task_cls(_config())
    meta = task.pre_hook()
    assert (workdir / "repo" / "Polly.sln").read_text() == "sln\n"
    assert meta["base_commit"] == commit
    assert "Fix it." in task.steps[0].instructions
