import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_eval_matrix.py"
_SPEC = importlib.util.spec_from_file_location("run_eval_matrix", SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mod)


def test_parse_transcript_extracts_score_tokens_and_tool_calls(tmp_path):
    transcript = tmp_path / "run.json"
    transcript.write_text(
        json.dumps(
            {
                "events": [
                    {"type": "task_started", "timestamp": "2026-01-01T00:00:00Z"},
                    {
                        "type": "token_usage",
                        "input_tokens": 100,
                        "output_tokens": 10,
                        "cache_read_tokens": 0,
                    },
                    {"type": "tool_call_started"},
                    {"type": "tool_call_started"},
                    {
                        "type": "token_usage",
                        "input_tokens": 150,
                        "output_tokens": 20,
                        "cache_read_tokens": 5,
                    },
                    {
                        "type": "scoring",
                        "scoring": {
                            "score": 1.0,
                            "metadata": {
                                "expected_tests": 4,
                                "passed_tests": 4,
                                "failed_tests": [],
                                "missing_tests": [],
                                "dotnet_returncode": 1,
                                "patch_bytes": 100,
                            },
                        },
                    },
                    {
                        "type": "task_completed",
                        "status": "passed",
                        "timestamp": "2026-01-01T00:00:30Z",
                    },
                ]
            }
        )
    )
    parsed = mod.parse_transcript(transcript)
    assert parsed["score"] == 1.0
    assert parsed["task_status"] == "passed"
    assert parsed["expected_tests"] == 4
    assert parsed["passed_tests"] == 4
    assert parsed["input_tokens"] == 250
    assert parsed["output_tokens"] == 30
    assert parsed["cache_read_tokens"] == 5
    assert parsed["token_usage_events"] == 2
    assert parsed["tool_calls"] == 2
    assert parsed["elapsed_s"] == 30.0


def test_build_command_contains_model_agent_env_and_transcript(tmp_path):
    transcript = tmp_path / "t.json"
    cmd = mod.build_command(
        task="serilog-2116",
        model="qwen4-35b-a3b",
        agent="claude-code",
        runtime="docker",
        proxy="http://172.17.0.2:8100",
        api_key="secret-key",
        transcript_path=transcript,
        agent_env=["CLAUDE_CODE_MAX_CONTEXT_TOKENS=1000000"],
    )
    assert "--task" in cmd and "serilog-2116" in cmd
    assert "hosted_vllm/qwen4-35b-a3b" in cmd
    assert "--agent-env" in cmd
    assert str(transcript) in cmd
    assert "--no-ui" in cmd


def test_aggregate_groups_models_and_tasks():
    rows = [
        {
            "run_key": "m1:t1:r1",
            "model": "m1",
            "task": "t1",
            "score": 1.0,
            "input_tokens": 100,
            "output_tokens": 10,
            "tool_calls": 2,
            "elapsed_s": 10.0,
        },
        {
            "run_key": "m1:t1:r2",
            "model": "m1",
            "task": "t1",
            "score": 0.0,
            "input_tokens": 200,
            "output_tokens": 20,
            "tool_calls": 4,
            "elapsed_s": 20.0,
        },
        {
            "run_key": "m2:t1:r1",
            "model": "m2",
            "task": "t1",
            "score": 1.0,
            "input_tokens": 50,
            "output_tokens": 5,
            "tool_calls": 1,
            "elapsed_s": 5.0,
        },
    ]
    summary = mod.aggregate(rows)
    assert summary["total_runs"] == 3
    m1 = summary["models"]["m1"]
    assert m1["runs"] == 2
    assert m1["solved"] == 1
    assert m1["mean_score"] == 0.5
    assert m1["input_tokens"] == 300
    assert m1["avg_elapsed_s"] == 15.0
    assert m1["tasks"]["t1"]["scores"] == [1.0, 0.0]
    assert summary["models"]["m2"]["solved"] == 1


def test_dry_run_prints_planned_runs(tmp_path, capsys):
    mod.main(
        [
            "--models",
            "m1,m2",
            "--tasks",
            "t1",
            "--repeats",
            "2",
            "--out-dir",
            str(tmp_path),
            "--dry-run",
        ]
    )
    out = capsys.readouterr().out
    assert "dry-run: 4 runs" in out
    assert "hosted_vllm/m1" in out
    assert "hosted_vllm/m2" in out
    assert "<redacted>" in out
    assert "secret" not in out


def test_task_filter_excludes_ambiguous_tasks(tmp_path, capsys):
    excluded = mod.load_excluded_tasks()
    assert "serilog-1955" in excluded
    assert "restsharp-2241" in excluded
    assert len(excluded) == 7
    filtered = [t for t in mod.default_tasks() if t not in excluded]
    assert len(filtered) == len(mod.default_tasks()) - len(excluded)
    assert "serilog-1955" not in filtered

    mod.main(
        [
            "--models",
            "m1",
            "--tasks",
            "serilog-1955,serilog-2116",
            "--out-dir",
            str(tmp_path),
            "--dry-run",
        ]
    )
    out = capsys.readouterr().out
    assert "filter: skipped 1 API-ambiguous task(s): serilog-1955" in out
    assert "dry-run: 5 runs" in out

    mod.main(
        [
            "--models",
            "m1",
            "--tasks",
            "serilog-1955,serilog-2116",
            "--out-dir",
            str(tmp_path),
            "--dry-run",
            "--include-excluded",
        ]
    )
    out = capsys.readouterr().out
    assert "filter: skipped" not in out
    assert "dry-run: 10 runs" in out
