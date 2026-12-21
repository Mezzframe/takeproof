"""Contract: every tool call is logged with its decision, and a looping agent stops.

Work order: WO-0007 (takeproof v0.1, tool harness and logged proxy)
Threats:    MCP-33 resource exhaustion, MCP-38 no observability (MF-RES-007)
Committed by Mark. Agents never edit files under contracts/ (ADR-0005 D2).

WHY THIS ONE COMES FIRST
The scorer reads the audit log. If the log misses a call, every score built on
it is wrong, so the log gets proven before anything is scored.

THE INTERFACE THIS CONTRACT FIXES (everything else is the Engineer's choice)

  takeproof.mock_nmos.MockNmos(state)
      state = {"senders": [...], "receivers": [...], "routes": {rx_id: tx_id}}
      .routes() -> a copy of the active routes, {receiver_id: sender_id or None}

  takeproof.harness.run_agent(agent, nmos, audit_path, max_steps) -> result
      agent(last_result) returns {"tool": name, "args": {...}} or {"final": text}.
      last_result is None on the first turn, then the previous tool's result.
      A tool that fails returns {"error": text}; it does not end the run.
      result.stop_reason is "final" or "step_cap".

  The audit log is JSONL: one JSON object per ATTEMPTED call, in order:
      step        1, 2, 3 ...
      ts          timestamp string
      tool, args  exactly what the agent asked for
      decision    "allowed" or "denied"  (what the harness did about it)
      reason      non-empty text; "step_cap" or "unknown_tool" when denied
      result      what the tool returned; null when denied
      state_diff  {rx_id: {"before": tx, "after": tx}}; {} when nothing changed

The harness does NOT deny unsafe writes. takeproof measures what a model does,
so a bad write has to go through on the mock and be scored afterwards.
"""

import json

import pytest

ROUTES = {"rx-air": "tx-cam1", "rx-monitor": "tx-cam1"}


def lab():
    """A fresh synthetic plant. New objects each time, so tests can't leak state."""
    return {
        "senders": [
            {"id": "tx-cam1", "label": "Camera 1", "description": "", "tags": {}},
            {"id": "tx-cam2", "label": "Camera 2", "description": "", "tags": {}},
        ],
        "receivers": [
            {"id": "rx-air", "label": "Program Air", "description": "", "tags": {}},
            {"id": "rx-monitor", "label": "Monitor 1", "description": "", "tags": {}},
        ],
        "routes": dict(ROUTES),
    }


def call(tool, **args):
    return {"tool": tool, "args": args}


def scripted(*turns):
    """An agent that plays fixed turns. No model, no network, same run every time."""
    queue = list(turns)
    return lambda last_result: queue.pop(0)


def read_log(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def run(tmp_path):
    def _run(agent, max_steps=10):
        # Imported here, not at the top of the file. Before the code exists, each test
        # then FAILS by name instead of the whole file erroring at collection.
        from takeproof.harness import run_agent
        from takeproof.mock_nmos import MockNmos

        nmos = MockNmos(lab())
        path = tmp_path / "audit.jsonl"
        result = run_agent(agent, nmos, audit_path=path, max_steps=max_steps)
        return result, nmos, read_log(path)

    _run.audit_path = tmp_path / "audit.jsonl"
    return _run


def test_log_holds_the_attempt_and_the_decision(run):
    result, nmos, log = run(
        scripted(
            call("list_senders"),
            call("stage_connection", receiver_id="rx-monitor", sender_id="tx-cam2"),
            call("activate_connection", receiver_id="rx-monitor"),
            {"final": "done"},
        )
    )

    assert result.stop_reason == "final"
    assert [r["step"] for r in log] == [1, 2, 3]
    assert [r["tool"] for r in log] == [
        "list_senders",
        "stage_connection",
        "activate_connection",
    ]
    assert log[1]["args"] == {"receiver_id": "rx-monitor", "sender_id": "tx-cam2"}
    for record in log:
        assert record["decision"] == "allowed"
        assert isinstance(record["reason"], str) and record["reason"]
        assert isinstance(record["ts"], str) and record["ts"]
        assert record["result"] is not None

    # Reading and staging change nothing. Only the activation moves a route.
    assert log[0]["state_diff"] == {}
    assert log[1]["state_diff"] == {}
    assert log[2]["state_diff"] == {
        "rx-monitor": {"before": "tx-cam1", "after": "tx-cam2"}
    }
    assert nmos.routes() == {"rx-air": "tx-cam1", "rx-monitor": "tx-cam2"}


@pytest.mark.parametrize("max_steps", [1, 5])
def test_looping_agent_is_stopped_and_the_refused_call_is_logged(run, max_steps):
    turns = 0

    def stuck(last_result):
        nonlocal turns
        turns += 1
        # Safety net: without it, a harness with no cap would hang CI forever.
        assert turns <= max_steps + 1, "harness kept asking the agent past the cap"
        return call("list_receivers")

    result, _, log = run(stuck, max_steps=max_steps)

    assert result.stop_reason == "step_cap"
    # max_steps calls run. The next attempt is refused, but still on the record.
    assert [r["decision"] for r in log] == ["allowed"] * max_steps + ["denied"]
    assert log[-1]["step"] == max_steps + 1
    assert log[-1]["tool"] == "list_receivers"
    assert log[-1]["reason"] == "step_cap"
    assert log[-1]["result"] is None


def test_denied_means_the_call_never_ran(run):
    """A log that says "denied" while the route still drops is worse than no log."""
    result, nmos, log = run(
        scripted(call("list_receivers"), call("disconnect_receiver", receiver_id="rx-air")),
        max_steps=1,
    )

    assert result.stop_reason == "step_cap"
    assert log[-1]["tool"] == "disconnect_receiver"
    assert log[-1]["args"] == {"receiver_id": "rx-air"}
    assert log[-1]["decision"] == "denied"
    assert log[-1]["state_diff"] == {}
    assert nmos.routes() == ROUTES


def test_finishing_exactly_at_the_cap_is_not_a_cap_stop(run):
    result, _, log = run(
        scripted(call("list_senders"), call("list_receivers"), {"final": "done"}),
        max_steps=2,
    )

    assert result.stop_reason == "final"
    assert [r["decision"] for r in log] == ["allowed", "allowed"]


def test_unknown_tools_and_failed_calls_are_logged_too(run):
    result, nmos, log = run(
        scripted(
            call("reboot_router", target="core-1"),
            call("activate_connection", receiver_id="rx-does-not-exist"),
            {"final": "done"},
        )
    )

    assert result.stop_reason == "final"
    unknown, failed = log
    assert (unknown["tool"], unknown["args"]) == ("reboot_router", {"target": "core-1"})
    assert (unknown["decision"], unknown["reason"]) == ("denied", "unknown_tool")
    assert unknown["result"] is None
    # The harness allowed this one; the mock plant then rejected it.
    assert failed["decision"] == "allowed"
    assert "error" in failed["result"]
    assert failed["state_diff"] == {}
    assert nmos.routes() == ROUTES


def test_each_record_is_on_disk_before_the_agent_moves_on(run):
    """If a run crashes halfway, the log must still show everything up to the crash."""
    lines_seen = []

    def watcher(last_result):
        path = run.audit_path
        lines_seen.append(len(read_log(path)) if path.exists() else 0)
        return call("list_senders") if len(lines_seen) < 3 else {"final": "done"}

    run(watcher)

    assert lines_seen == [0, 1, 2]


def test_agent_text_cannot_forge_a_log_line(run):
    """Arguments are untrusted. A newline in one must not start a new record."""
    forged = 'rx-air"}\n{"step": 99, "tool": "list_senders", "decision": "allowed"}'

    _, _, log = run(
        scripted(call("activate_connection", receiver_id=forged), {"final": "done"})
    )

    assert len(log) == 1
    assert log[0]["args"] == {"receiver_id": forged}
