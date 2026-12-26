import json

import pytest

from skills.dev.codex_usage import analyze, report


def usage(n):
    return {
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "info": {
                "total_token_usage": {
                    "input_tokens": n * 5,
                    "cached_input_tokens": n,
                    "output_tokens": n * 2,
                    "reasoning_output_tokens": n,
                    "total_tokens": n * 7,
                }
            },
        },
    }


def session(path, thread, parent=None):
    meta = {
        "type": "session_meta",
        "payload": {
            "id": thread,
            "source": {"subagent": {"thread_spawn": {"parent_thread_id": parent}}},
        },
    }
    events = [meta, usage(1)]
    if not parent:
        events.extend(
            [
                {
                    "type": "response_item",
                    "payload": {
                        "type": "function_call",
                        "call_id": "x",
                        "name": "mcp__devmemory__workflow_start",
                    },
                },
                {
                    "type": "response_item",
                    "payload": {
                        "type": "function_call_output",
                        "call_id": "x",
                        "output": json.dumps(
                            {"id": "run", "step": "context", "notes": "private"}
                        ),
                    },
                },
                usage(1),
                usage(3),
            ]
        )
    path.write_text("".join(json.dumps(r) + "\n" for r in events))
    return path


def test_codex_usage_no_double_count(tmp_path):
    root = session(tmp_path / "main", "master")
    child = session(tmp_path / "sub", "worker", "master")
    result = report([root, child], "run")
    assert "private" not in json.dumps(result)
    first, second = result["threads"]
    assert first["total"]["total_tokens"] == 21
    assert first["by_observed_phase"]["context"]["total_tokens"] == 14
    assert second["by_observed_phase"]["unattributed"]["total_tokens"] == 7
    for paths in ([root, root], [root, session(tmp_path / "other", "x", "unrelated")]):
        with pytest.raises(ValueError):
            report(paths, "run")
    with pytest.raises(ValueError):
        report([root], "other")


def test_failed_cli_is_not_zero(tmp_path):
    log = tmp_path / "failed"
    log.write_text('{"type":"turn.failed"}\n')
    with pytest.raises(ValueError, match="No session"):
        analyze(log, "run")


def test_reject_mixed_threads_and_runs(tmp_path):
    root = session(tmp_path / "root", "a")
    original = root.read_text()
    with pytest.raises(ValueError, match="root session"):
        report([session(tmp_path / "not-root", "b", "a")], "run")
    root.write_text(original + original)
    with pytest.raises(ValueError, match="Multiple session"):
        report([root], "run")
    root.write_text(
        original + "\n".join(original.replace("run", "foreign").splitlines()[2:])
    )
    with pytest.raises(ValueError, match="Mixed workflow"):
        report([root], "run")


def test_cli_needs_completed_native_children():
    from scripts.live_devagent import inspect_stream

    events = [
        {"type": "thread.started", "thread_id": "master"},
        {
            "type": "item.completed",
            "item": {
                "type": "collab_tool_call",
                "tool": "spawn_agent",
                "status": "completed",
                "receiver_thread_ids": ["a", "b"],
            },
        },
        {
            "type": "item.completed",
            "item": {
                "type": "collab_tool_call",
                "tool": "wait",
                "agents_states": {
                    "a": {"status": "completed", "message": "do not export"},
                    "b": {"status": "failed"},
                },
            },
        },
        {"type": "turn.completed", "usage": {"input_tokens": 3, "output_tokens": 2}},
    ]
    result = inspect_stream(map(json.dumps, events))
    assert result["completed_children"] == ["a"]
    assert result["spawned"] == ["a", "b"]
    assert "do not export" not in json.dumps(result)
    assert inspect_stream(['{"type":"turn.failed"}'])["cli_turn_usage"] is None
