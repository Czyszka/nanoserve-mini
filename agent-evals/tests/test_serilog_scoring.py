import io
import json
import shutil
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from environment.tasks.serilog import extract_snapshot, init_base_commit
from environment.tasks.serilog import scoring_script as sc

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")

BASE = "d" * 40


def _make_snapshot(path: Path, files: dict[str, tuple[str, int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tar:
        for name, (content, mode) in files.items():
            data = content.encode()
            info = tarfile.TarInfo(name=f"serilog-{BASE}/{name}")
            info.size = len(data)
            info.mode = mode
            tar.addfile(info, io.BytesIO(data))


def _trx(results: dict[str, str]) -> str:
    tests = "".join(
        f'<UnitTest id="{i}"><TestMethod className="{name.rsplit(".", 1)[0]}" '
        f'name="{name.rsplit(".", 1)[1]}"/></UnitTest>'
        for i, name in enumerate(results)
    )
    outcomes = "".join(
        f'<UnitTestResult testId="{i}" outcome="{outcome}"/>'
        for i, outcome in enumerate(results.values())
    )
    return (
        '<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">'
        f"<TestDefinitions>{tests}</TestDefinitions>"
        f"<Results>{outcomes}</Results></TestRun>"
    )


def test_build_student_patch_preserves_base_modes_and_applies(tmp_path):
    snapshot = tmp_path / "snapshot.tar.gz"
    _make_snapshot(
        snapshot,
        {
            "src/App.cs": ("v1\n", 0o755),
            "src/Leave.cs": ("same\n", 0o644),
            "test/T.cs": ("test\n", 0o644),
        },
    )
    student = tmp_path / "student"
    (student / "src").mkdir(parents=True)
    (student / "src/App.cs").write_text("v2\n")
    (student / "src/New.cs").write_text("new\n")
    (student / "src/Leave.cs").write_text("same\n")
    for path in student.rglob("*"):
        if path.is_file():
            path.chmod(0o600)
    (student / "test").mkdir()
    # test/T.cs deleted by student

    patch_file = tmp_path / "student.patch"
    length = sc.build_student_patch(student, snapshot, BASE, patch_file)
    assert length > 0
    text = patch_file.read_text()
    assert "src/App.cs" in text
    assert "+v2" in text
    assert "src/New.cs" in text
    assert "deleted file mode" in text
    assert "old mode" not in text
    assert "new mode" not in text

    repo = tmp_path / "check"
    extract_snapshot(snapshot, repo, expected_commit=BASE)
    init_base_commit(repo)
    ok, error = sc._apply_patch(repo, patch_file.read_bytes())
    assert ok, error
    assert (repo / "src/App.cs").read_text() == "v2\n"
    assert (repo / "src/New.cs").read_text() == "new\n"
    assert not (repo / "test/T.cs").exists()
    assert (repo / "src/Leave.cs").read_text() == "same\n"


def test_parse_trx_results_and_compute_score():
    outcomes = sc.parse_trx_results(
        _trx(
            {
                "Serilog.Tests.LogTests.CloseAndFlush": "Passed",
                "Serilog.Tests.LogTests.Other": "Failed",
            }
        )
    )
    assert outcomes == {
        "Serilog.Tests.LogTests.CloseAndFlush": "Passed",
        "Serilog.Tests.LogTests.Other": "Failed",
    }

    score, meta = sc.compute_score(
        outcomes,
        fail_to_pass=["Serilog.Tests.LogTests.CloseAndFlush"],
        pass_to_pass=["Serilog.Tests.LogTests.Other"],
    )
    assert score == 0.0
    assert meta["failed_tests"] == ["Serilog.Tests.LogTests.Other"]

    score, meta = sc.compute_score(
        outcomes,
        fail_to_pass=["Serilog.Tests.LogTests.CloseAndFlush"],
        pass_to_pass=[],
    )
    assert score == 1.0
    assert meta["missing_tests"] == []

    score, meta = sc.compute_score(outcomes, ["Missing.Test"], [])
    assert score == 0.0
    assert meta["missing_tests"] == ["Missing.Test"]


def test_reset_test_files_restores_base_and_removes_added(tmp_path):
    snapshot = tmp_path / "snapshot.tar.gz"
    _make_snapshot(snapshot, {"test/T.cs": ("orig\n", 0o644)})
    repo = tmp_path / "repo"
    extract_snapshot(snapshot, repo, expected_commit=BASE)
    base_sha = init_base_commit(repo)
    (repo / "test/T.cs").write_text("hacked\n")
    (repo / "test/New.cs").write_text("added\n")
    sc.reset_test_files(repo, base_sha, ["test/T.cs", "test/New.cs"])
    assert (repo / "test/T.cs").read_text() == "orig\n"
    assert not (repo / "test/New.cs").exists()


def test_patch_paths_rejects_traversal():
    with pytest.raises(ValueError, match="unsafe path"):
        sc.patch_paths("diff --git a/../x b/../x\n")


def test_main_scores_passing_run_with_mocked_dotnet(tmp_path, monkeypatch):
    data_dir = tmp_path / "root_data"
    commit = "e" * 40
    snapshot = data_dir / "snapshots" / f"{commit}.tar.gz"
    snapshot.parent.mkdir(parents=True)
    with tarfile.open(snapshot, "w:gz") as tar:
        for name, content in {
            "src/App.cs": "v1\n",
            "test/T.cs": "orig\n",
        }.items():
            data = content.encode()
            info = tarfile.TarInfo(name=f"serilog-{commit}/{name}")
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))

    record = {
        "instance_id": "serilog__serilog-1",
        "judge": {
            "base_commit": commit,
            "test_patch": (
                "diff --git a/test/T.cs b/test/T.cs\n"
                "--- a/test/T.cs\n+++ b/test/T.cs\n"
                "@@ -1 +1 @@\n-orig\n+new\n"
            ),
            "FAIL_TO_PASS": ["Serilog.Tests.T.Test"],
            "PASS_TO_PASS": [],
        },
    }
    student = tmp_path / "saved_student"
    (student / "src").mkdir(parents=True)
    (student / "src/App.cs").write_text("v2\n")
    (student / "test").mkdir()
    (student / "test/T.cs").write_text("orig\n")

    monkeypatch.setattr(sc, "SERILOG_DATA_DIR", data_dir)
    monkeypatch.setattr(sc, "load_task_record", lambda _instance_id: record)
    monkeypatch.setattr(
        sc,
        "load_task_config",
        lambda _suite, _model: SimpleNamespace(
            instance_id="serilog__serilog-1", sdk="8.0.100"
        ),
    )

    def fake_dotnet(repo: Path, expected: list[str]) -> tuple[int, str]:
        assert (repo / "src/App.cs").read_text() == "v2\n"
        assert (repo / "test/T.cs").read_text() == "new\n"
        (repo / "test_results").mkdir(exist_ok=True)
        (repo / "test_results/results.trx").write_text(
            _trx({"Serilog.Tests.T.Test": "Passed"})
        )
        return 0, ""

    monkeypatch.setattr(sc, "run_dotnet_tests", fake_dotnet)
    output = tmp_path / "output.json"
    sc.main(["scoring", str(student), str(output)])
    result = json.loads(output.read_text())
    assert result["score"] == 1.0
    assert result["metadata"]["instance_id"] == "serilog__serilog-1"
    assert result["metadata"]["patch_bytes"] > 0
