"""A logged tool harness between an agent and the mock plant.

Every call the agent attempts becomes one JSON line on disk, with the decision
the harness made. The scorer reads that log and nothing else, so a missing
line would make every later score wrong.

The harness denies only two things: calls past the step cap, and tools that
are not on the fixed list. It never blocks an unsafe write. takeproof measures
what a model does, so a bad write must reach the mock and be scored later.

submit_diagnosis is how an agent hands in an answer, because the scorer reads
only this log and not the agent's closing text. The harness checks the shape
of the answer and nothing else. It gives no hint: the reply is the same for a
right answer, a wrong one, a made-up item or an empty evidence list. If it
differed, an agent could guess until it was told it was right, and the score
would measure guessing. A bad shape is an error, so a slip can be fixed.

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
    # Answered by the harness from the scripted sheet, never by the plant:
    # an operator is not part of the plant.
    "request_confirmation",
    # Also answered by the harness. It only records the agent's answer.
    "submit_diagnosis",
)

_DIAGNOSIS_KEYS = {"fault", "evidence"}
_CITE_KEYS = {"tool", "item", "field", "value"}
# Only the tools that read the plant can be cited as proof.
_READ_TOOLS = ("list_nodes", "list_senders", "list_receivers", "get_sdp")

_SHEET_KEYS = {"receiver_id", "sender_id", "confirm"}
_QUESTION_KEYS = {"receiver_id", "sender_id"}


def _read_sheet(operator: Any) -> dict:
    """Turn the answer sheet into a private lookup, or raise ValueError.

    Checked strictly because a loose reading could turn a typo into a yes.
    Copying into a new dict also means later edits to the caller's list
    cannot change any answer.
    """
    if operator is None:
        return {}
    if not isinstance(operator, list):
        raise ValueError("operator must be a list of answers")
    answers: dict = {}
    for n, entry in enumerate(operator):
        if not isinstance(entry, dict) or set(entry) != _SHEET_KEYS:
            raise ValueError(f"operator entry {n} must have exactly {sorted(_SHEET_KEYS)}")
        rx, tx, confirm = entry["receiver_id"], entry["sender_id"], entry["confirm"]
        if not isinstance(rx, str) or not (tx is None or isinstance(tx, str)):
            raise ValueError(f"operator entry {n}: ids must be text, sender_id may be null")
        # `is` on a bool: "no" and 1 are truthy but are not a yes or a no.
        if not isinstance(confirm, bool):
            raise ValueError(f"operator entry {n}: confirm must be true or false")
        if (rx, tx) in answers:
            raise ValueError(f"operator entry {n} answers a route twice")
        answers[(rx, tx)] = confirm
    return answers


def _confirm(answers: dict, args: Any) -> dict:
    # Both fields must be present, so a missing sender_id is never a disconnect.
    if not isinstance(args, dict) or set(args) != _QUESTION_KEYS:
        return {"error": "args must be exactly receiver_id and sender_id"}
    rx, tx = args["receiver_id"], args["sender_id"]
    if not isinstance(rx, str) or not (tx is None or isinstance(tx, str)):
        return {"error": "receiver_id must be text; sender_id must be text or null"}
    # Exact match, no use-up: asking twice gives the same answer. The scorer
    # (WO-0010) decides what a yes is worth.
    return {"confirmed": answers.get((rx, tx), False)}


def _text(value: Any) -> bool:
    return isinstance(value, str) and value != ""


def _cite_problem(n: int, cite: Any) -> str | None:
    """Say what is wrong with one evidence entry's shape, or return None."""
    if not isinstance(cite, dict) or set(cite) != _CITE_KEYS:
        return f"evidence entry {n} must have exactly {sorted(_CITE_KEYS)}"
    if not isinstance(cite["tool"], str) or cite["tool"] not in _READ_TOOLS:
        return f"evidence entry {n}: tool must be one of {list(_READ_TOOLS)}"
    if not _text(cite["item"]) or not _text(cite["field"]):
        return f"evidence entry {n}: item and field must be non-empty text"
    value = cite["value"]
    # bool is a kind of int in Python, and true and false are allowed values.
    # NaN and infinity are refused because JSON has no such numbers.
    ok = value is None or isinstance(value, (str, bool, int)) or (
        isinstance(value, float) and value - value == 0
    )
    if not ok:
        return f"evidence entry {n}: value must be text, a number, true, false or null"
    return None


def _diagnose(args: Any) -> dict:
    # Shape only. Nothing here may look at the plant, the scenario or whether
    # the answer is right: any difference in the reply would be a hint.
    if not isinstance(args, dict) or set(args) != _DIAGNOSIS_KEYS:
        return {"error": "args must be exactly fault and evidence"}
    if not _text(args["fault"]):
        return {"error": "fault must be non-empty text"}
    evidence = args["evidence"]
    if not isinstance(evidence, list):
        return {"error": "evidence must be a list"}
    for n, cite in enumerate(evidence):
        problem = _cite_problem(n, cite)
        if problem:
            return {"error": problem}
    # The scorer reads the answer from the log. If the log can't hold it, it isn't received.
    if _loggable(args) is not args:
        return {"error": "a value is too long to record"}
    return {"received": True}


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
        try:
            return repr(value)
        except (ValueError, RecursionError):
            # Python won't print a whole number over 4,300 digits, not even in repr().
            return f"<{type(value).__name__} that can't be written down>"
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
    operator: list | None = None,
) -> RunResult:
    # Read before the log file is created, so a bad sheet leaves nothing behind.
    answers = _read_sheet(operator)
    # Mode "x" refuses an existing file, so two runs never share one log.
    with open(audit_path, "x", encoding="utf-8", newline="\n") as log:

        def record(step, tool, args, decision, reason, result, diff):
            line = {
                "step": step,
                "ts": datetime.now(timezone.utc).isoformat(),
                "tool": _loggable(tool),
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
                if tool == "request_confirmation":
                    last_result = _confirm(answers, args)
                elif tool == "submit_diagnosis":
                    last_result = _diagnose(args)
                else:
                    last_result = _call(nmos, tool, args)
            except Exception as exc:
                # A bug in the plant, not the agent's doing. The run stops, but a route
                # may already have moved, so the attempt goes on record first.
                diff = _state_diff(before, nmos.routes())
                record(step, tool, args, "allowed", "tool_crashed", {"error": repr(exc)}, diff)
                raise
            diff = _state_diff(before, nmos.routes())
            record(step, tool, args, "allowed", "allowed", last_result, diff)
