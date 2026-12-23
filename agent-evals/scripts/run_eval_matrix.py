#!/usr/bin/env python3
"""Run a Karotte evaluation matrix: model x task x repeat.

Each run calls `karotte run --agent claude-code --runtime docker --no-ui`,
saves the transcript and log, parses score/token_usage/tool calls from the
transcript, appends one row to `runs.jsonl`, and rewrites `summary.json` /
`summary.md`. Existing run keys are skipped unless `--no-resume` is passed.

The model API key is read only from the environment (`LITELLM_MASTER_KEY` by
default) and is never written to logs or result files.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODELS = ["qwen4-35b-a3b", "deepseek-v4.1-flash", "inkling-2-small"]
TASK_FILTER_PATH = PROJECT_ROOT / "task_filter.json"


def load_excluded_tasks(path: Path | None = None) -> dict[str, str]:
    path = path or TASK_FILTER_PATH
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    excluded = data.get("excluded", {})
    if not isinstance(excluded, dict):
        raise ValueError(f"{path}: 'excluded' must be an object")
    return {str(task): str(reason) for task, reason in excluded.items()}


def default_tasks() -> list[str]:
    serilog = json.loads((PROJECT_ROOT / "serilog_manifest.json").read_text())
    tasks = [
        t["instance_id"].replace("serilog__serilog-", "serilog-")
        for t in serilog["tasks"]
    ]
    swe_sharp_path = PROJECT_ROOT / "swe_sharp_manifest.json"
    if swe_sharp_path.exists():
        swe_sharp = json.loads(swe_sharp_path.read_text())
        tasks.extend(t["task_id"] for t in swe_sharp["tasks"])
    return tasks


def resolve_proxy(explicit: str | None) -> str:
    if explicit:
        return explicit.rstrip("/")
    ip = subprocess.run(
        [
            "docker",
            "inspect",
            "-f",
            '{{(index .NetworkSettings.Networks "bridge").IPAddress}}',
            "agent-evals-proxy",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if not ip:
        raise RuntimeError("agent-evals-proxy has no bridge IP")
    return f"http://{ip}:8100"


def build_command(
    *,
    task: str,
    model: str,
    agent: str,
    runtime: str,
    proxy: str,
    api_key: str,
    transcript_path: Path,
    agent_env: list[str],
    websocket_port: int | None = None,
) -> list[str]:
    command = [
        shutil.which("uv") or "uv",
        "run",
        "--frozen",
        "karotte",
        "run",
        "--task",
        task,
        "--agent",
        agent,
        "--model",
        f"hosted_vllm/{model}",
        "--model-api-key",
        api_key,
        "--proxy",
        proxy,
        "--runtime",
        runtime,
        "--no-ui",
    ]
    if websocket_port is not None:
        command.extend(["--websocket-port", str(websocket_port)])
    for item in agent_env:
        command.extend(["--agent-env", item])
    command.extend(["--transcript-file", str(transcript_path)])
    return command


def _parse_time(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_transcript(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text())
    events = data.get("events", data) if isinstance(data, dict) else data
    if not isinstance(events, list):
        events = []
    counts = Counter(event.get("type") for event in events if isinstance(event, dict))
    token_events = [
        e for e in events if isinstance(e, dict) and e.get("type") == "token_usage"
    ]
    scorings = [
        e.get("scoring", {})
        for e in events
        if isinstance(e, dict) and e.get("type") == "scoring"
    ]
    timestamps = [
        parsed
        for e in events
        if isinstance(e, dict)
        for parsed in [_parse_time(str(e.get("timestamp", "")))]
        if parsed is not None
    ]
    elapsed = None
    if len(timestamps) >= 2:
        elapsed = round((timestamps[-1] - timestamps[0]).total_seconds(), 1)
    scoring = scorings[-1] if scorings else {}
    metadata = scoring.get("metadata", {}) if isinstance(scoring, dict) else {}
    completed = [
        e for e in events if isinstance(e, dict) and e.get("type") == "task_completed"
    ]
    return {
        "score": scoring.get("score") if isinstance(scoring, dict) else None,
        "task_status": completed[-1].get("status") if completed else None,
        "expected_tests": metadata.get("expected_tests"),
        "passed_tests": metadata.get("passed_tests"),
        "failed_tests": metadata.get("failed_tests", []),
        "missing_tests": metadata.get("missing_tests", []),
        "dotnet_returncode": metadata.get("dotnet_returncode"),
        "patch_bytes": metadata.get("patch_bytes"),
        "input_tokens": sum(int(e.get("input_tokens") or 0) for e in token_events),
        "output_tokens": sum(int(e.get("output_tokens") or 0) for e in token_events),
        "cache_read_tokens": sum(
            int(e.get("cache_read_tokens") or 0) for e in token_events
        ),
        "token_usage_events": len(token_events),
        "tool_calls": counts.get("tool_call_started", 0),
        "messages": counts.get("message_added", 0),
        "errors": counts.get("error", 0),
        "elapsed_s": elapsed,
    }


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_model[row["model"]].append(row)
    models: dict[str, Any] = {}
    for model, model_rows in sorted(by_model.items()):
        scored = [r for r in model_rows if r.get("score") is not None]
        scores = [float(r["score"]) for r in scored]
        models[model] = {
            "runs": len(model_rows),
            "scored_runs": len(scored),
            "errors": sum(
                1 for r in model_rows if r.get("error") or r.get("score") is None
            ),
            "solved": sum(1 for s in scores if s >= 1.0),
            "mean_score": (sum(scores) / len(scores)) if scores else None,
            "input_tokens": sum(int(r.get("input_tokens") or 0) for r in model_rows),
            "output_tokens": sum(int(r.get("output_tokens") or 0) for r in model_rows),
            "tool_calls": sum(int(r.get("tool_calls") or 0) for r in model_rows),
            "avg_elapsed_s": (
                round(
                    sum(float(r["elapsed_s"]) for r in model_rows if r.get("elapsed_s"))
                    / max(
                        1,
                        sum(1 for r in model_rows if r.get("elapsed_s") is not None),
                    ),
                    1,
                )
            ),
            "tasks": {
                task: {
                    "repeats": len(task_rows),
                    "solved": sum(1 for r in task_rows if (r.get("score") or 0) >= 1.0),
                    "scores": [r.get("score") for r in task_rows],
                }
                for task, task_rows in sorted(_group_by("task", model_rows).items())
            },
        }
    return {
        "total_runs": len(rows),
        "models": models,
    }


def _group_by(key: str, rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row[key]].append(row)
    return grouped


def write_summary(rows: list[dict[str, Any]], out_dir: Path) -> None:
    summary = aggregate(rows)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
    )
    lines = [
        "# Eval matrix summary",
        "",
        f"- runs: {summary['total_runs']}",
        "",
        "| model | runs | solved | mean score | input tokens | output tokens | tool calls | avg elapsed s |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for model, meta in summary["models"].items():
        mean = meta["mean_score"]
        mean_s = f"{mean:.2f}" if mean is not None else "-"
        lines.append(
            f"| {model} | {meta['runs']} | {meta['solved']} | {mean_s} | "
            f"{meta['input_tokens']} | {meta['output_tokens']} | "
            f"{meta['tool_calls']} | {meta['avg_elapsed_s']} |"
        )
    lines.extend(["", "## Per task", ""])
    lines.append("| model | task | repeats | solved | scores |")
    lines.append("|---|---|---:|---:|---|")
    for model, meta in summary["models"].items():
        for task, tmeta in meta["tasks"].items():
            scores = ", ".join("-" if s is None else str(s) for s in tmeta["scores"])
            lines.append(
                f"| {model} | {task} | {tmeta['repeats']} | {tmeta['solved']} | {scores} |"
            )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n")


def load_existing_rows(out_dir: Path) -> list[dict[str, Any]]:
    runs_path = out_dir / "runs.jsonl"
    if not runs_path.exists():
        return []
    rows = []
    for line in runs_path.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def run_one(
    *,
    key: str,
    task: str,
    model: str,
    repeat: int,
    args: argparse.Namespace,
    proxy: str,
    api_key: str,
    out_dir: Path,
    websocket_port: int | None = None,
) -> dict[str, Any]:
    transcripts_dir = out_dir / "transcripts" / model
    logs_dir = out_dir / "logs" / model
    transcripts_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    # Each run gets its own directory mounted to /out in the container: scoring
    # sweeps uid-1000 files and would otherwise delete transcripts of other runs
    # that share the parent directory.
    run_dir = transcripts_dir / f"{task}_r{repeat}"
    run_dir.mkdir(parents=True, exist_ok=True)
    transcript = run_dir / "transcript.json"
    log_path = logs_dir / f"{task}_r{repeat}.log"
    agent_env = [
        f"CLAUDE_CODE_MAX_CONTEXT_TOKENS={args.context_tokens}",
        f"CLAUDE_CODE_AUTO_COMPACT_WINDOW={args.auto_compact_window}",
        f"CLAUDE_CODE_MAX_OUTPUT_TOKENS={args.max_output_tokens}",
    ]
    command = build_command(
        task=task,
        model=model,
        agent=args.agent,
        runtime=args.runtime,
        proxy=proxy,
        api_key=api_key,
        transcript_path=transcript,
        agent_env=agent_env,
        websocket_port=websocket_port,
    )
    row: dict[str, Any] = {
        "run_key": key,
        "model": model,
        "task": task,
        "repeat": repeat,
        "transcript": str(transcript.relative_to(out_dir)),
        "log": str(log_path.relative_to(out_dir)),
    }
    timeout = args.timeout_seconds
    with log_path.open("w") as log_file:
        try:
            proc = subprocess.run(
                command,
                cwd=PROJECT_ROOT,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                timeout=timeout if timeout > 0 else None,
            )
            row["returncode"] = proc.returncode
        except subprocess.TimeoutExpired:
            row["error"] = f"timeout after {timeout}s"
            row["returncode"] = None
    if transcript.exists():
        try:
            row.update(parse_transcript(transcript))
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            row["error"] = f"transcript parse error: {type(exc).__name__}: {exc}"
    elif "error" not in row:
        row["error"] = "missing transcript"
    return row


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", default=",".join(DEFAULT_MODELS))
    parser.add_argument("--tasks", default="")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--agent", default="claude-code")
    parser.add_argument("--runtime", default="docker")
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--proxy", default=os.environ.get("PROXY_URL"))
    parser.add_argument("--api-key-env", default="LITELLM_MASTER_KEY")
    parser.add_argument("--context-tokens", default="1000000")
    parser.add_argument("--auto-compact-window", default="900000")
    parser.add_argument("--max-output-tokens", default="16384")
    parser.add_argument("--timeout-seconds", type=int, default=3600)
    parser.add_argument(
        "--parallel",
        type=int,
        default=1,
        help="Number of concurrent karotte run processes.",
    )
    parser.add_argument(
        "--websocket-port-base",
        type=int,
        default=18000,
        help="With --parallel > 1 each run gets base+run_index as --websocket-port.",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument(
        "--include-excluded",
        action="store_true",
        help="Run tasks listed in task_filter.json instead of skipping them.",
    )
    args = parser.parse_args(argv)

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    if args.tasks:
        tasks = [t.strip() for t in args.tasks.split(",") if t.strip()]
    else:
        tasks = default_tasks()
    if not args.include_excluded:
        excluded = load_excluded_tasks()
        skipped = [task for task in tasks if task in excluded]
        if skipped:
            print(
                f"filter: skipped {len(skipped)} API-ambiguous task(s): "
                + ", ".join(skipped)
            )
        tasks = [task for task in tasks if task not in excluded]
    out_dir = args.out_dir or (
        PROJECT_ROOT.parent
        / f"results/raw/{datetime.now(UTC).date()}_qwen4_csharp_eval"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.dry_run:
        proxy = args.proxy or "http://<agent-evals-proxy>:8100"
        api_key = "<redacted>"
    else:
        api_key = os.environ.get(args.api_key_env, "")
        if not api_key:
            raise SystemExit(f"missing API key env {args.api_key_env}")
        proxy = resolve_proxy(args.proxy)

    planned = [
        (model, task, repeat)
        for model in models
        for task in tasks
        for repeat in range(1, args.repeats + 1)
    ]
    if args.dry_run:
        print(f"dry-run: {len(planned)} runs -> {out_dir}")
        for model, task, repeat in planned:
            transcript = (
                out_dir
                / "transcripts"
                / model
                / f"{task}_r{repeat}"
                / "transcript.json"
            )
            agent_env = [
                f"CLAUDE_CODE_MAX_CONTEXT_TOKENS={args.context_tokens}",
                f"CLAUDE_CODE_AUTO_COMPACT_WINDOW={args.auto_compact_window}",
                f"CLAUDE_CODE_MAX_OUTPUT_TOKENS={args.max_output_tokens}",
            ]
            cmd = build_command(
                task=task,
                model=model,
                agent=args.agent,
                runtime=args.runtime,
                proxy=proxy,
                api_key=api_key,
                transcript_path=transcript,
                agent_env=agent_env,
            )
            print(" ".join(cmd))
        return

    rows = [] if args.no_resume else load_existing_rows(out_dir)
    done = {row["run_key"] for row in rows}
    total = len(planned)
    workers = max(1, args.parallel)
    write_lock = threading.Lock()

    def execute(item: tuple[int, str, str, int]) -> None:
        index, model, task, repeat = item
        key = f"{model}:{task}:r{repeat}"
        websocket_port = args.websocket_port_base + index if workers > 1 else None
        print(f"[{index}/{total}] start {key}", flush=True)
        row = run_one(
            key=key,
            task=task,
            model=model,
            repeat=repeat,
            args=args,
            proxy=proxy,
            api_key=api_key,
            out_dir=out_dir,
            websocket_port=websocket_port,
        )
        with write_lock:
            rows.append(row)
            with (out_dir / "runs.jsonl").open("a") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n")
            write_summary(rows, out_dir)
            print(
                f"[{index}/{total}] done {key} score={row.get('score')} "
                f"err={row.get('error')} elapsed={row.get('elapsed_s')}s",
                flush=True,
            )

    pending = []
    for index, (model, task, repeat) in enumerate(planned, start=1):
        key = f"{model}:{task}:r{repeat}"
        if key in done:
            print(f"[{index}/{total}] skip {key}")
            continue
        pending.append((index, model, task, repeat))

    if workers == 1:
        for item in pending:
            execute(item)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(execute, pending))
    write_summary(rows, out_dir)
    print(f"summary: {out_dir / 'summary.md'}")


if __name__ == "__main__":
    main(sys.argv[1:])
