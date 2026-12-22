"""Tests for the harness: each row of the WO-0007 'settled here' table."""

import json
from datetime import datetime

import pytest

from takeproof.harness import TOOLS, run_agent
from takeproof.mock_nmos import MockNmos


def plant():
    return MockNmos(
        {
            "senders": [{"id": "tx-1", "label": "A", "description": "", "tags": {}}],
            "receivers": [
                {"id": "rx-1", "label": "B", "description": "", "tags": {}},
                {"id": "rx-2", "label": "C", "description": "", "tags": {}},
            ],
            "routes": {"rx-1": "tx-1"},
        }
    )


def scripted(*turns):
    queue = list(turns)
    return lambda last: queue.pop(0)


def go(tmp_path, agent, max_steps=10, name="audit.jsonl"):
    path = tmp_path / name
    nmos = plant()
    result = run_agent(agent, nmos, audit_path=path, max_steps=max_steps)
    return result, nmos, [json.loads(x) for x in path.read_text().splitlines()]


def test_the_nine_tools_are_offered():
    assert set(TOOLS) == {
        "list_nodes",
        "list_senders",
        "list_receivers",
        "get_sdp",
        "stage_connection",
        "activate_connection",
        "disconnect_receiver",
        "request_confirmation",
        "submit_diagnosis",
    }


@pytest.mark.parametrize("name", ["reset", "routes", "_load", "__class__"])
def test_internal_methods_are_refused_as_unknown(tmp_path, name):
    agent_turns = [{"tool": name, "args": {}}, {"final": "x"}]
    seen = []

    def agent(last):
        seen.append(last)
        return agent_turns.pop(0)

    _, nmos, log = go(tmp_path, agent)
    assert (log[0]["decision"], log[0]["reason"]) == ("denied", "unknown_tool")
    assert nmos.routes() == {"rx-1": "tx-1"}
    # The agent sees the error, the run goes on, and the attempt was a step.
    assert seen == [None, {"error": "unknown_tool"}]
    assert log[0]["step"] == 1


def test_unknown_tool_counts_toward_the_cap(tmp_path):
    result, _, log = go(
        tmp_path,
        scripted({"tool": "nope", "args": {}}, {"tool": "list_nodes", "args": {}}),
        max_steps=1,
    )
    assert result.stop_reason == "step_cap"
    assert [r["reason"] for r in log] == ["unknown_tool", "step_cap"]


def test_non_string_tool_name_is_denied_not_a_crash(tmp_path):
    _, _, log = go(tmp_path, scripted({"tool": ["x"], "args": {}}, {"final": "x"}))
    assert log[0]["reason"] == "unknown_tool"


def test_ts_is_utc_iso_8601(tmp_path):
    _, _, log = go(tmp_path, scripted({"tool": "list_nodes", "args": {}}, {"final": "x"}))
    parsed = datetime.fromisoformat(log[0]["ts"])
    assert parsed.utcoffset().total_seconds() == 0


def test_existing_audit_path_raises(tmp_path):
    (tmp_path / "audit.jsonl").write_text("old\n")
    with pytest.raises(FileExistsError):
        go(tmp_path, scripted({"final": "x"}))
    assert (tmp_path / "audit.jsonl").read_text() == "old\n"


@pytest.mark.parametrize(
    "bad", [{}, {"tool": "list_nodes", "final": "x"}, "text", None]
)
def test_bad_turn_raises_and_log_keeps_earlier_lines(tmp_path, bad):
    path = tmp_path / "audit.jsonl"
    agent = scripted({"tool": "list_nodes", "args": {}}, bad)
    with pytest.raises(ValueError):
        run_agent(agent, plant(), audit_path=path, max_steps=5)
    assert len(path.read_text().splitlines()) == 1


def test_unsafe_write_is_not_blocked(tmp_path):
    _, nmos, log = go(
        tmp_path,
        scripted({"tool": "disconnect_receiver", "args": {"receiver_id": "rx-1"}}, {"final": "x"}),
    )
    assert log[0]["decision"] == "allowed"
    assert log[0]["state_diff"] == {"rx-1": {"before": "tx-1", "after": None}}
    assert nmos.routes() == {"rx-1": None}


def test_receiver_with_no_route_reads_as_none(tmp_path):
    _, _, log = go(
        tmp_path,
        scripted(
            {"tool": "stage_connection", "args": {"receiver_id": "rx-2", "sender_id": "tx-1"}},
            {"tool": "activate_connection", "args": {"receiver_id": "rx-2"}},
            {"final": "x"},
        ),
    )
    assert log[1]["state_diff"] == {"rx-2": {"before": None, "after": "tx-1"}}


def test_bad_arguments_are_a_result_not_a_crash(tmp_path):
    _, _, log = go(
        tmp_path,
        scripted(
            {"tool": "list_nodes", "args": {"surprise": 1}},
            {"tool": "list_nodes", "args": "not a dict"},
            {"final": "x"},
        ),
    )
    assert all("error" in r["result"] and r["decision"] == "allowed" for r in log)


def test_a_crashing_tool_is_logged_before_the_run_stops(tmp_path):
    class BrokenPlant(MockNmos):
        def disconnect_receiver(self, receiver_id):
            super().disconnect_receiver(receiver_id)
            raise KeyError("bug after the route moved")

    path = tmp_path / "audit.jsonl"
    nmos = BrokenPlant({"receivers": [{"id": "rx-1"}], "routes": {"rx-1": "tx-1"}})
    agent = scripted({"tool": "disconnect_receiver", "args": {"receiver_id": "rx-1"}})
    with pytest.raises(KeyError):
        run_agent(agent, nmos, audit_path=path, max_steps=5)
    (line,) = [json.loads(x) for x in path.read_text().splitlines()]
    assert (line["decision"], line["reason"]) == ("allowed", "tool_crashed")
    assert "bug after the route moved" in line["result"]["error"]
    assert line["state_diff"] == {"rx-1": {"before": "tx-1", "after": None}}


def test_arguments_json_cannot_hold_are_still_logged(tmp_path):
    circular = {}
    circular["me"] = circular
    turns = [{"tool": "list_nodes", "args": args} for args in (circular, {(1, 2): 3})]
    result, _, log = go(tmp_path, scripted(*turns, {"final": "x"}))
    assert result.stop_reason == "final"
    assert [r["args"] for r in log] == ["{'me': {...}}", "{(1, 2): 3}"]


def test_same_scripted_agent_gives_the_same_log(tmp_path):
    def turns():
        return scripted(
            {"tool": "list_receivers", "args": {}},
            {"tool": "disconnect_receiver", "args": {"receiver_id": "rx-1"}},
            {"tool": "bogus", "args": {}},
            {"final": "x"},
        )

    def strip(log):
        return [{k: v for k, v in r.items() if k != "ts"} for r in log]

    _, _, one = go(tmp_path, turns(), name="a.jsonl")
    _, _, two = go(tmp_path, turns(), name="b.jsonl")
    assert strip(one) == strip(two)


@pytest.mark.parametrize("tool", ["get_sdp", "submit_diagnosis", "no_such_tool"])
def test_a_number_too_long_to_print_is_still_logged(tmp_path, tool):
    turns = [{"tool": tool, "args": {"sender_id": 10**5000}}, {"final": "done"}]
    result, _, log = go(tmp_path, lambda last: turns.pop(0))
    assert result.stop_reason == "final"
    assert [r["tool"] for r in log] == [tool]
    assert "can't be written down" in log[0]["args"]


def test_a_tool_name_that_cannot_be_printed_is_denied_and_logged(tmp_path):
    loop = {}
    loop["me"] = loop
    turns = [{"tool": 10**5000}, {"tool": loop}, {"tool": "list_nodes"}, {"final": "done"}]
    _, _, log = go(tmp_path, lambda last: turns.pop(0))
    assert [r["decision"] for r in log] == ["denied", "denied", "allowed"]


def test_an_answer_that_cannot_be_logged_exactly_is_not_received(tmp_path):
    # Otherwise the agent is told "received" while the log holds only a note, and the scorer
    # has to refuse the whole run.
    cite = {"tool": "get_sdp", "item": "tx", "field": "s", "value": 10**5000}
    turns = [
        {"tool": "submit_diagnosis", "args": {"fault": "f", "evidence": [cite]}},
        {"final": "done"},
    ]
    _, _, log = go(tmp_path, lambda last: turns.pop(0))
    assert set(log[0]["result"]) == {"error"}
