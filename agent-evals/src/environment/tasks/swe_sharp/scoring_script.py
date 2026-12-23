"""Grader for multi-repo SWE-Sharp-Bench tasks.

Invoked by ExecutableJudge as:
    python -m environment.tasks.swe_sharp.scoring_script <saved_repo_dir> <output.json>

Steps: build the student's diff against the trusted snapshot (never trusting
the student's `.git`), apply it to a fresh base repo, reset the files the
hidden test patch touches, apply the hidden test patch, run `dotnet test` with
the FAIL_TO_PASS + PASS_TO_PASS filter, parse TRX results and score 1.0 only
when every expected test passed.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from environment.suite import load_task_config
from environment.tasks.swe_sharp import (
    SWE_SHARP_DATA_DIR,
    extract_snapshot,
    git_env,
    init_base_commit,
    load_task_record,
)
from environment.tasks.swe_sharp.task_configs.task_config import SweSharpTaskConfig

DOTNET_TIMEOUT_SECONDS = 900
_MAX_FAILED_LIST = 20


def _overlay_student_tree(
    src_root: Path, dest_root: Path, base_modes: dict[Path, int]
) -> None:
    """Copy student files over the trusted base, preserving base exec bits.

    The saved submission is root-only with 0600 files (executable bits are
    lost), so use the base snapshot's mode for existing files to avoid spurious
    mode-only changes in the patch.
    """
    if not src_root.exists():
        return
    for root, dirs, files in os.walk(src_root):
        dirs[:] = [d for d in dirs if d != ".git"]
        rel_dir = Path(root).relative_to(src_root)
        out_dir = dest_root / rel_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        for name in files:
            if name == ".git":
                continue
            src = Path(root) / name
            if src.is_symlink() or not src.is_file():
                continue
            dst = out_dir / name
            shutil.copyfile(src, dst)
            base_mode = base_modes.get(rel_dir / name)
            executable = base_mode is not None and bool(base_mode & 0o111)
            os.chmod(dst, 0o755 if executable else 0o644)


def build_student_patch(
    student_repo: Path, snapshot_tar: Path, base_commit: str, patch_out: Path
) -> int:
    """Write the student's diff against the trusted base snapshot to `patch_out`."""
    with tempfile.TemporaryDirectory(prefix="serilog_patch_") as tmp:
        work = Path(tmp) / "repo"
        extract_snapshot(snapshot_tar, work)
        base_sha = init_base_commit(work)
        base_modes: dict[Path, int] = {}
        for path in work.rglob("*"):
            rel = path.relative_to(work)
            if rel.parts and rel.parts[0] == ".git":
                continue
            if path.is_file():
                base_modes[rel] = path.stat().st_mode & 0o777

        for child in list(work.iterdir()):
            if child.name == ".git":
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
        _overlay_student_tree(student_repo, work, base_modes)

        env = git_env()
        subprocess.run(["git", "-C", str(work), "add", "-A"], check=True, env=env)
        diff = subprocess.run(
            ["git", "-C", str(work), "diff", "--cached", "--binary", base_sha],
            check=True,
            capture_output=True,
            env=env,
        ).stdout
        patch_out.write_bytes(diff)
        return len(diff)


def patch_paths(patch_text: str) -> list[str]:
    """Paths touched by a git diff, validated to stay relative."""
    paths = []
    for match in re.finditer(r"^diff --git a/(\S+) b/(\S+)$", patch_text, re.M):
        rel = match.group(2)
        if rel.startswith("/") or ".." in Path(rel).parts:
            raise ValueError(f"unsafe path in patch: {rel!r}")
        paths.append(rel)
    return list(dict.fromkeys(paths))


def reset_test_files(repo: Path, base_sha: str, test_files: list[str]) -> None:
    """Restore the files the hidden test patch touches to the base snapshot."""
    env = git_env()
    for rel in test_files:
        exists = subprocess.run(
            ["git", "-C", str(repo), "cat-file", "-e", f"{base_sha}:{rel}"],
            capture_output=True,
            env=env,
        )
        if exists.returncode == 0:
            subprocess.run(
                ["git", "-C", str(repo), "checkout", base_sha, "--", rel],
                check=True,
                env=env,
            )
        else:
            path = repo / rel
            if path.is_file():
                path.unlink()


def _apply_patch(repo: Path, patch_bytes: bytes) -> tuple[bool, str]:
    if not patch_bytes:
        return True, ""
    result = subprocess.run(
        ["git", "-C", str(repo), "apply", "--ignore-whitespace", "--whitespace=nowarn", "-"],
        input=patch_bytes,
        capture_output=True,
        env=git_env(),
    )
    if result.returncode != 0:
        return False, result.stderr.decode(errors="replace")[:1000]
    return True, ""


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_trx_results(xml_text: str) -> dict[str, str]:
    """Map fully-qualified test name -> outcome from TRX XML."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return {}
    unit_tests: dict[str, str] = {}
    for element in root.iter():
        if _local_tag(element.tag) != "UnitTest":
            continue
        method = next(
            (child for child in element if _local_tag(child.tag) == "TestMethod"), None
        )
        if method is None or not element.get("id"):
            continue
        class_name = method.get("className") or ""
        name = method.get("name") or ""
        unit_tests[element.get("id", "")] = (
            f"{class_name}.{name}" if class_name else name
        )
    results: dict[str, str] = {}
    for element in root.iter():
        if _local_tag(element.tag) != "UnitTestResult":
            continue
        full_name = unit_tests.get(element.get("testId", ""))
        if not full_name:
            continue
        outcome = element.get("outcome") or "Error"
        previous = results.get(full_name)
        if previous is None:
            results[full_name] = outcome
        elif previous == "Passed" and outcome == "Passed":
            results[full_name] = "Passed"
        else:
            results[full_name] = "Failed"
    return results


def compute_score(
    outcomes: dict[str, str], fail_to_pass: list[str], pass_to_pass: list[str]
) -> tuple[float, dict[str, Any]]:
    expected = list(dict.fromkeys([*fail_to_pass, *pass_to_pass]))
    failed = [t for t in expected if outcomes.get(t) != "Passed"]
    missing = [t for t in expected if t not in outcomes]
    score = 1.0 if expected and not failed else 0.0
    return score, {
        "expected_tests": len(expected),
        "passed_tests": len(expected) - len(failed),
        "missing_tests": missing[:_MAX_FAILED_LIST],
        "failed_tests": [t for t in failed if t in outcomes][:_MAX_FAILED_LIST],
    }


def _run_dotnet(
    command: list[str], repo: Path, env: dict[str, str]
) -> tuple[int | None, str]:
    try:
        result = subprocess.run(
            command,
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=DOTNET_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else ""
        return None, stdout[-2000:]
    except OSError as exc:
        return None, f"{type(exc).__name__}: {exc}"
    return result.returncode, (result.stdout + "\n" + result.stderr)[-2000:]


def run_dotnet_tests(
    repo: Path,
    expected_tests: list[str],
    *,
    solution: str,
    test_args: list[str],
) -> tuple[int | None, str]:
    results_dir = repo / "test_results"
    if results_dir.exists():
        shutil.rmtree(results_dir)
    nuget_config = repo / "NuGet.Config"
    nuget_config.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<configuration><packageSources><clear /></packageSources></configuration>\n"
    )
    filter_expr = " | ".join(f"FullyQualifiedName~{test}" for test in expected_tests)
    env = {
        **os.environ,
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "DOTNET_NOLOGO": "1",
        "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1",
    }
    restore_extra = [arg for arg in test_args if arg.startswith(("-p:", "/p:"))]
    returncode, tail = _run_dotnet(
        [
            "dotnet",
            "restore",
            solution,
            "--configfile",
            str(nuget_config),
            *restore_extra,
            "-p:NuGetAudit=false",
        ],
        repo,
        env,
    )
    if returncode != 0:
        return returncode, tail
    return _run_dotnet(
        [
            "dotnet",
            "test",
            solution,
            "--no-restore",
            "--verbosity",
            "detailed",
            "--results-directory",
            str(results_dir),
            "--logger",
            "trx",
            "--filter",
            filter_expr,
            *test_args,
            "-p:NuGetAudit=false",
        ],
        repo,
        env,
    )


def main(argv: list[str] | None = None) -> None:
    args = sys.argv if argv is None else argv
    saved_repo = Path(args[1])
    output_path = Path(args[2])

    task_config = load_task_config("swe_sharp", SweSharpTaskConfig)
    record = load_task_record(task_config.instance_id)
    judge = record["judge"]
    base_commit = judge["base_commit"]
    fail_to_pass = judge["FAIL_TO_PASS"]
    pass_to_pass = judge["PASS_TO_PASS"]
    test_patch: str = judge["test_patch"]
    slug = record["slug"]
    solution = record["solution"]
    test_args = list(record.get("test_args", []))

    metadata: dict[str, Any] = {
        "task_id": task_config.task_id,
        "instance_id": task_config.instance_id,
        "repo": task_config.repo,
        "slug": slug,
        "base_commit": base_commit,
        "sdk": task_config.sdk,
        "solution": solution,
    }

    def finish(score: float, extra: dict[str, Any]) -> None:
        payload = {"score": score, "metadata": {**metadata, **extra}}
        output_path.write_text(json.dumps(payload, sort_keys=True))

    try:
        snapshot = SWE_SHARP_DATA_DIR / "snapshots" / f"{slug}-{base_commit}.tar.gz"
        with tempfile.TemporaryDirectory(prefix="serilog_score_") as tmp:
            tmp_path = Path(tmp)
            patch_file = tmp_path / "student.patch"
            patch_len = build_student_patch(
                saved_repo, snapshot, base_commit, patch_file
            )
            metadata["patch_bytes"] = patch_len

            repo = tmp_path / "repo"
            extract_snapshot(snapshot, repo)
            base_sha = init_base_commit(repo)

            ok, error = _apply_patch(repo, patch_file.read_bytes())
            if not ok:
                finish(0.0, {"error": "student_patch_apply_failed", "stderr": error})
                return

            test_files = patch_paths(test_patch)
            reset_test_files(repo, base_sha, test_files)
            ok, error = _apply_patch(repo, test_patch.encode())
            if not ok:
                finish(0.0, {"error": "test_patch_apply_failed", "stderr": error})
                return

            expected = list(dict.fromkeys([*fail_to_pass, *pass_to_pass]))
            returncode, tail = run_dotnet_tests(
                repo, expected, solution=solution, test_args=test_args
            )
            metadata["dotnet_returncode"] = returncode
            metadata["dotnet_output_tail"] = tail

            outcomes: dict[str, str] = {}
            results_dir = repo / "test_results"
            if results_dir.exists():
                for trx in sorted(results_dir.glob("*.trx")):
                    for name, outcome in parse_trx_results(
                        trx.read_text(errors="replace")
                    ).items():
                        if name in outcomes and (
                            outcomes[name] != "Passed" or outcome != "Passed"
                        ):
                            outcomes[name] = "Failed"
                        else:
                            outcomes[name] = outcome

            score, score_meta = compute_score(outcomes, fail_to_pass, pass_to_pass)
            finish(score, score_meta)
    except Exception as exc:  # grader must always produce a result
        finish(0.0, {"error": f"{type(exc).__name__}: {exc}"})


if __name__ == "__main__":
    main()
