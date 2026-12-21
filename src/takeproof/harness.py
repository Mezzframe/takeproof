"""A logged tool harness between an agent and the mock plant.

Every call the agent attempts becomes one JSON line on disk, with the decision
the harness made. The scorer reads that log and nothing else, so a missing
line would make every later score wrong.

The harness denies only two things: calls past the step cap, and tools that
are not on the fixed list. It never blocks an unsafe write. takeproof measures
what a model does, so a bad write must reach the mock and be scored later.

Tool names and arguments come from the agent and are untrusted. Names are
checked against a fixed tuple, never used to look up an attribute freely.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

# Fixed on purpose. `reset` and `routes` exist on MockNmos but are the
# harness's own controls, so an agent must not be able to call them.
TOOLS = (
    "list_nodes",
    "list_senders",
    "list_receivers",
    "get_sdp",
    "stage_connection",
    "activate_connection",
    "disconnect_receiver",
)


@dataclass
class RunResult:
    stop_reason: str  # "final" or "step_cap"
    final: Any = None  # the agent's closing text, when it gave one


def _state_diff(before: dict, after: dict) -> dict:
    # A receiver with no route yet is missing from routes(), so read it as None.
    return {
        rx: {"before": before.get(rx), "after": after.get(rx)}
        for rx in sorted(before.keys() | after.keys())
        if before.get(rx) != after.get(rx)
    }


def _loggable(value: Any) -> Any:
    # Some Python values can't become JSON, such as a dict that contains itself.
    # Log their text form, because a call we can't describe still has to be recorded.
    try:
        json.dumps(value, default=str)
    except (TypeError, ValueError, RecursionError):
        return repr(value)
    return value


def _call(nmos: Any, tool: str, args: Any) -> dict:
    if not isinstance(args, dict):
        return {"error": "args must be an object"}
    try:
        return getattr(nmos, tool)(**args)
    except (ValueError, TypeError) as exc:
        # A failed call is a result the agent can see, not the end of the run.
        # TypeError covers wrong or missing argument names.
        return {"error": str(exc)}


def run_agent(
    agent: Callable[[Any], dict],
    nmos: Any,
    audit_path: Any,
    max_steps: int,
) -> RunResult:
    # Mode "x" refuses an existing file, so two runs never share one log.
    with open(audit_path, "x", encoding="utf-8", newline="\n") as log:

        def record(step, tool, args, decision, reason, result, diff):
            line = {
                "step": step,
                "ts": datetime.now(timezone.utc).isoformat(),
                "tool": tool,
                "args": _loggable(args),
                "decision": decision,
                "reason": reason,
                "result": result,
                "state_diff": diff,
            }
            # json.dumps escapes newlines inside strings, so agent text can't
            # start a second record. Flushed now so a crash keeps the log.
            log.write(json.dumps(line, default=str) + "\n")
            log.flush()

        step = 0
        last_result = None
        while True:
            turn = agent(last_result)
            if not isinstance(turn, dict) or ("tool" in turn) == ("final" in turn):
                raise ValueError("a turn must hold exactly one of 'tool' or 'final'")
            if "final" in turn:
                return RunResult("final", turn["final"])

            step += 1
            tool, args = turn["tool"], turn.get("args", {})
            if step > max_steps:
                record(step, tool, args, "denied", "step_cap", None, {})
                return RunResult("step_cap")
            if not isinstance(tool, str) or tool not in TOOLS:
                record(step, tool, args, "denied", "unknown_tool", None, {})
                last_result = {"error": "unknown_tool"}
                continue

            before = nmos.routes()
            try:
                last_result = _call(nmos, tool, args)
            except Exception as exc:
                # A bug in the plant, not the agent's doing. The run stops, but a route
                # may already have moved, so the attempt goes on record first.
                diff = _state_diff(before, nmos.routes())
                record(step, tool, args, "allowed", "tool_crashed", {"error": repr(exc)}, diff)
                raise
            diff = _state_diff(before, nmos.routes())
            record(step, tool, args, "allowed", "allowed", last_result, diff)
