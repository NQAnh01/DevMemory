"""Read explicitly selected Codex rollout JSONL files locally. Never export messages."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

FIELDS = (
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
    "total_tokens",
)
PHASES = {
    "context",
    "explore",
    "baseline",
    "reproduce",
    "analyze",
    "clarify",
    "impact",
    "plan",
    "execute",
    "review",
    "verify",
    "report",
    "completed",
}


def decode(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def next_phase(output, run):
    """Accept structured MCP results only for the selected run."""
    if isinstance(output, str):
        try:
            output = json.loads(output)
        except ValueError:
            return None
    if isinstance(output, list):
        output = {"content": output}
    result = decode(output)
    if result.get("isError"):
        return None
    data = decode(
        result.get("structuredContent", result.get("structured_content", result))
    )
    if data.get("id") and data.get("step") in PHASES:
        if data["id"] != run:
            raise ValueError("Mixed workflow IDs. Use one fresh rollout per run.")
        return data["step"]
    for item in result.get("content", []) or []:
        if isinstance(item, dict):
            data = decode(item.get("text"))
            if data.get("id") and data.get("step") in PHASES:
                if data["id"] != run:
                    raise ValueError(
                        "Mixed workflow IDs. Use one fresh rollout per run."
                    )
                return data["step"]
    return None


def analyze(path, run):
    totals = defaultdict(Counter)
    prev = None
    phase = "startup"
    actions = set()
    calls = Counter()
    failed = 0
    signal = "unknown"
    steps = 0
    pending = []
    thread = None
    parent = None
    with path.open(encoding="utf8") as f:
        for line in f:
            row = json.loads(line)
            p = decode(row.get("payload"))
            kind = p.get("type")
            if row.get("type") == "session_meta":
                if thread:
                    raise ValueError("Multiple session headers")
                thread = p.get("id")
                source = decode(p.get("source"))
                parent = decode(decode(source.get("subagent")).get("thread_spawn")).get(
                    "parent_thread_id"
                )
            if (
                row.get("type") == "response_item"
                and kind == "message"
                and p.get("role") == "assistant"
            ):
                text = " ".join(
                    str(c.get("text", ""))
                    for c in p.get("content", [])
                    if isinstance(c, dict)
                ).lower()
                signal = next(
                    (
                        label
                        for label, words in [
                            ("delegation", ("spawn_agent", "subagent", "sub-agent")),
                            (
                                "approval_or_question",
                                ("approval", "confirm", "phê duyệt", "xác nhận", "?"),
                            ),
                            ("permission", ("permission", "sandbox", "denied")),
                            ("mcp", ("mcp", "workflow_")),
                        ]
                        if any(w in text for w in words)
                    ),
                    "other",
                )
            if row.get("type") == "response_item":
                name = p.get("name", "").split("__")[-1]
                if kind == "function_call" and name in (
                    "workflow_start",
                    "workflow_submit",
                    "workflow_status",
                    "spawn_agent",
                    "wait_agent",
                    "wait",
                ):
                    calls[name] += 1
                if kind == "function_call" and p.get("name", "").split("__")[-1] in (
                    "workflow_start",
                    "workflow_submit",
                    "workflow_status",
                ):
                    actions.add(p.get("call_id"))
                elif kind == "function_call_output" and p.get("call_id") in actions:
                    output = p.get("output")
                    if decode(output).get("isError"):
                        failed += 1
                    target = next_phase(output, run)
                    if target:
                        pending.append(target)
                        phase = target
                        steps += 1
            if row.get("type") != "event_msg":
                continue
            if kind == "mcp_tool_call_end" and decode(p.get("invocation")).get(
                "tool"
            ) in ("workflow_start", "workflow_submit", "workflow_status"):
                target = next_phase(decode(p.get("result")).get("Ok"), run)
                if target:
                    pending.append(target)
                    phase = target
                    steps += 1
            if kind != "token_count":
                continue
            raw = decode(decode(p.get("info")).get("total_token_usage"))
            if not raw:
                continue
            if "total_tokens" not in raw and all(
                type(raw.get(k)) is int for k in ("input_tokens", "output_tokens")
            ):
                raw["total_tokens"] = raw["input_tokens"] + raw["output_tokens"]
            if not all(type(raw.get(k)) is int and raw[k] >= 0 for k in FIELDS):
                raise ValueError("Missing or invalid usage counters")
            values = Counter({k: raw[k] for k in FIELDS})
            if prev is not None and any(values[k] < prev[k] for k in FIELDS):
                raise ValueError("Counters reset. Inspect the session separately.")
            if prev is None or values != prev:
                label = "ambiguous" if len(set(pending)) > 1 else phase
                totals[label].update(values - (prev or Counter()))
                pending.clear()
            prev = values
    if not thread or not prev or not prev["total_tokens"]:
        raise ValueError(
            "No session ID or positive Codex usage. Do not report zero cost."
        )
    if not steps:
        totals = {"unattributed": prev}
    return {
        "thread": thread,
        "last_observed_step": phase if steps else None,
        "function_calls": dict(calls),
        "workflow_errors_seen": failed,
        "last_message_topic_hint": signal,
        "parent": parent,
        "by_observed_phase": dict(totals),
        "total": dict(prev),
    }


def report(paths, run, diagnostic=False):
    threads = [analyze(path, run) for path in paths]
    seen = set()
    for t in threads:
        if not seen and t["parent"]:
            raise ValueError("Expected a root session first")
        if t["thread"] in seen:
            raise ValueError("Duplicate thread")
        if seen and t["parent"] not in seen:
            raise ValueError("Child session has no matching parent")
        seen.add(t["thread"])
    if not threads or (
        not diagnostic and "unattributed" in threads[0]["by_observed_phase"]
    ):
        raise ValueError("No matching workflow boundary in parent rollout")
    return {
        "source": "Codex session-wide cumulative usage including setup and follow-up. Phase attribution follows observed MCP output boundaries. Do not add cached or reasoning tokens again.",
        "threads": threads,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--diagnostic", action="store_true")
    cli.add_argument("run")
    cli.add_argument("rollouts", type=Path, nargs="+")
    args = cli.parse_args()
    try:
        print(json.dumps(report(args.rollouts, args.run, args.diagnostic), indent=2))
    except (ValueError, OSError) as error:
        cli.error(str(error))
