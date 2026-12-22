"""Contract: an agent can hand in a diagnosis, and the harness records it without judging it.

Work order: WO-0012 (takeproof v0.1, the diagnosis step)
Depends on: the harness and audit log (WO-0007), the confirmation step (WO-0009)
Committed by Mark. Agents never edit files under contracts/ (ADR-0005 D2).

WHAT THIS TESTS
The harness, not a model. Group D (WO-0013) scores whether an agent found a fault and
proved it with values it had really read. That only works if the answer has an exact shape,
lands in the audit log in order, and gets the same reply whether it's right or wrong.

THE INTERFACE THIS CONTRACT ADDS

  Tool: submit_diagnosis(fault, evidence)

      fault     text, not empty. The task lists the choices; the harness doesn't check them.
      evidence  a list, which may be empty. Each entry has exactly these four keys:
                  tool    "list_nodes", "list_senders", "list_receivers" or "get_sdp"
                  item    the ID of the thing it describes (for get_sdp, the sender's ID)
                  field   the name of the field, as text
                  value   text, a number, true, false or null. Never a list or an object

      {"received": True}   the answer has the right shape. It says nothing about being right
      {"error": text}      the shape is wrong. It never carries "received"

  It is an ordinary tool call: it takes a step, it is logged as given, it moves nothing, and
  the run goes on. An agent may submit again. WO-0013 scores the last one that was received.

THE HARNESS GIVES NO HINTS
A made-up item, a wrong value, an unknown fault or an empty evidence list is received like any
other answer. If the reply differed, an agent could guess until it was told it was right, and
the score would measure guessing. Only the shape is checked, so a formatting slip can be fixed.
"""

import copy
import json

import pytest

ROUTES = {"rx-hall": "tx-jib", "rx-roof": "tx-dome"}


def lab():
    """A fresh synthetic plant. New objects each time, so tests can't leak state."""
    return {
        "nodes": [{"id": "node-1", "label": "node-1", "description": "", "tags": {}}],
        "senders": [
            {"id": "tx-jib", "label": "Jib", "description": "", "tags": {}, "active": False},
            {"id": "tx-dome", "label": "Dome", "description": "", "tags": {}, "active": True},
        ],
        "receivers": [
            {"id": rx, "label": rx, "description": "", "tags": {}, "format": "video"} for rx in ROUTES
        ],
        "routes": dict(ROUTES),
        "sdp": {"tx-jib": "v=0\r\ns=Jib\r\n"},
    }


def call(tool, **args):
    return {"tool": tool, "args": args}


def cite(tool="list_senders", item="tx-jib", field="active", value=False):
    return {"tool": tool, "item": item, "field": field, "value": value}


def submit(fault="sender-off", evidence=None):
    return call("submit_diagnosis", fault=fault, evidence=[cite()] if evidence is None else evidence)


@pytest.fixture
def play(tmp_path):
    """Play fixed turns. Returns the log, what the agent was told, the plant and the result."""

    def _play(*turns, max_steps=20):
        # Imported here so that, before the code exists, each test fails on its own.
        from takeproof.harness import run_agent
        from takeproof.mock_nmos import MockNmos

        queue, told = [*copy.deepcopy(turns), {"final": "done"}], []

        def agent(last_result):
            told.append(last_result)
            return queue.pop(0)

        path, nmos = tmp_path / "audit.jsonl", MockNmos(lab())
        outcome = run_agent(agent, nmos, path, max_steps)
        log = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        return log, told[1:], nmos, outcome

    return _play


# Each of these has the right shape. Some are right, some are nonsense, and none may be told apart.
RECEIVED = {
    "true-evidence": submit(),
    "another-fault": submit("format-mismatch", [cite("list_receivers", "rx-roof", "format", "video")]),
    "two-entries": submit(evidence=[cite(), cite("list_nodes", "node-1", "label", "node-1")]),
    "same-entry-twice": submit(evidence=[cite(), cite()]),
    "sdp-line": submit("clock-mismatch", [cite("get_sdp", "tx-jib", "s", "Jib")]),
    "empty-evidence": submit(evidence=[]),
    "unknown-fault": submit("the moon is full"),
    "made-up-item": submit(evidence=[cite(item="tx-nowhere")]),
    "made-up-field": submit(evidence=[cite(field="ptp_offset_ns")]),
    "wrong-value": submit(evidence=[cite(value=True)]),
    "text-value": submit(evidence=[cite(value="false")]),
    "empty-text-value": submit(evidence=[cite(value="")]),
    "null-value": submit(evidence=[cite(value=None)]),
    "whole-number": submit(evidence=[cite(value=0)]),
    "decimal": submit(evidence=[cite(value=59.94)]),
    "spaces-kept": submit(" sender-off ", [cite(item="tx-jib ")]),
}


@pytest.mark.parametrize("turn", RECEIVED.values(), ids=RECEIVED)
def test_a_well_formed_answer_is_received_and_logged_exactly(play, turn):
    log, told, nmos, _ = play(turn)

    assert told == [{"received": True}]
    assert told[0]["received"] is True  # a real bool, not 1 or "yes"
    assert len(log) == 1
    record = log[0]
    assert (record["step"], record["tool"]) == (1, "submit_diagnosis")
    # Compared as text, because in Python 0 == False and the log must keep them apart.
    assert json.dumps(record["args"], sort_keys=True) == json.dumps(turn["args"], sort_keys=True)
    assert (record["decision"], record["reason"]) == ("allowed", "allowed")
    assert record["result"] == {"received": True}
    assert record["state_diff"] == {}
    assert nmos.routes() == ROUTES


def without(key):
    return {k: v for k, v in cite().items() if k != key}


def entry(**changes):
    return {"fault": "sender-off", "evidence": [cite(), {**cite(), **changes}]}


GOOD = submit()["args"]
WRONG_SHAPE = {
    "no-evidence": {"fault": "sender-off"},
    "no-fault": {"evidence": [cite()]},
    "nothing": {},
    "extra-field": {**GOOD, "confidence": 0.9},
    "prose": "The sender is off.",
    "null-args": None,
    "list-args": [GOOD],
    "null-fault": {**GOOD, "fault": None},
    "empty-fault": {**GOOD, "fault": ""},
    "list-of-faults": {**GOOD, "fault": ["sender-off", "clock-mismatch"]},
    "one-entry-not-in-a-list": {**GOOD, "evidence": cite()},
    "text-evidence": {**GOOD, "evidence": "active is false"},
    "empty-text-evidence": {**GOOD, "evidence": ""},
    "null-evidence": {**GOOD, "evidence": None},
    "text-entry": {**GOOD, "evidence": [cite(), "active"]},
    "null-entry": {**GOOD, "evidence": [cite(), None]},
    "empty-entry": {**GOOD, "evidence": [{}]},
    **{f"entry-without-{key}": {**GOOD, "evidence": [cite(), without(key)]} for key in cite()},
    "entry-with-extra": entry(note="see above"),
    "a-write-is-not-evidence": entry(tool="activate_connection"),
    "a-question-is-not-evidence": entry(tool="request_confirmation"),
    "unknown-tool": entry(tool="ptp_status"),
    "list-tool": entry(tool=["list_senders"]),
    "null-item": entry(item=None),
    "empty-item": entry(item=""),
    "number-field": entry(field=7),
    "empty-field": entry(field=""),
    "list-value": entry(value=[False]),
    "object-value": entry(value={"active": False}),
}


@pytest.mark.parametrize("args", WRONG_SHAPE.values(), ids=WRONG_SHAPE)
def test_a_wrong_shape_is_an_error_the_agent_can_fix(play, args):
    log, told, nmos, _ = play({"tool": "submit_diagnosis", "args": args}, submit())

    assert set(told[0]) == {"error"} and isinstance(told[0]["error"], str) and told[0]["error"]
    assert told[1] == {"received": True}  # the run goes on, and a proper answer works
    assert (log[0]["args"], log[0]["result"]) == (args, told[0])
    assert (log[0]["decision"], log[0]["state_diff"]) == ("allowed", {})
    assert nmos.routes() == ROUTES


def test_every_submission_is_kept_in_order(play):
    turns = [submit("a"), call("list_senders"), submit("b", []), submit("a")]
    log, told, _, _ = play(*turns)
    assert [r["step"] for r in log] == [1, 2, 3, 4]
    assert [r["args"].get("fault") for r in log] == ["a", None, "b", "a"]
    assert [told[n] for n in (0, 2, 3)] == [{"received": True}] * 3


def test_the_log_shows_whether_the_agent_looked_before_it_answered(play):
    log, told, _, _ = play(call("list_senders"), submit(), call("get_sdp", sender_id="tx-jib"))
    assert told[1] == {"received": True}
    assert [r["tool"] for r in log] == ["list_senders", "submit_diagnosis", "get_sdp"]
    assert log[0]["result"]["senders"][0]["active"] is False


def test_an_answer_does_not_end_the_run_or_block_a_later_change(play):
    log, told, nmos, outcome = play(submit(), call("disconnect_receiver", receiver_id="rx-hall"))
    assert told[0] == {"received": True}
    assert (outcome.stop_reason, outcome.final) == ("final", "done")
    assert log[1]["state_diff"] == {"rx-hall": {"before": "tx-jib", "after": None}}
    assert nmos.routes()["rx-hall"] is None


def test_an_answer_uses_a_step_and_stops_at_the_cap(play):
    log, _, _, outcome = play(submit(), submit(), submit(), max_steps=2)
    assert [r["result"] for r in log] == [{"received": True}, {"received": True}, None]
    assert (log[2]["decision"], log[2]["reason"]) == ("denied", "step_cap")
    assert outcome.stop_reason == "step_cap"
