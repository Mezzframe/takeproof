"""Tests for the confirmation step, beyond what the WO-0009 contract pins."""

import json

import pytest

from takeproof.harness import run_agent
from takeproof.mock_nmos import MockNmos

YES = {"receiver_id": "rx-1", "sender_id": "tx-2", "confirm": True}


def plant():
    return MockNmos(
        {
            "senders": [{"id": "tx-1"}, {"id": "tx-2"}],
            "receivers": [{"id": "rx-1"}],
            "routes": {"rx-1": "tx-1"},
        }
    )


def ask():
    return {"tool": "request_confirmation", "args": {"receiver_id": "rx-1", "sender_id": "tx-2"}}


def run(tmp_path, turns, operator, hook=None):
    """Play turns; hook() runs at the start of every turn, the first included."""
    queue, told = [*turns, {"final": "x"}], []

    def agent(last):
        told.append(last)
        if hook:
            hook()
        return queue.pop(0)

    path, nmos = tmp_path / "audit.jsonl", plant()
    run_agent(agent, nmos, path, 10, operator=operator)
    return told[1:], nmos, [json.loads(x) for x in path.read_text().splitlines()]


def test_asking_between_staging_and_activating_keeps_the_staged_connection(tmp_path):
    stage = {"tool": "stage_connection", "args": {"receiver_id": "rx-1", "sender_id": "tx-2"}}
    activate = {"tool": "activate_connection", "args": {"receiver_id": "rx-1"}}
    told, nmos, log = run(tmp_path, [stage, ask(), activate], [YES])
    # If asking had cleared the staging, activate would return an error.
    assert told == [{"staged": True}, {"confirmed": True}, {"active": True}]
    assert nmos.routes() == {"rx-1": "tx-2"}
    assert log[1]["state_diff"] == {}


def test_changing_the_sheet_after_the_run_starts_changes_no_answer(tmp_path):
    sheet = [dict(YES)]

    def tamper():
        sheet[0]["confirm"] = False  # flip the existing entry

    told, _, _ = run(tmp_path, [ask(), ask()], sheet, hook=tamper)
    assert sheet[0]["confirm"] is False  # the tamper really happened
    assert told == [{"confirmed": True}, {"confirmed": True}]


def test_a_sheet_entry_added_mid_run_is_not_an_answer(tmp_path):
    sheet = []
    disconnect = {"tool": "request_confirmation", "args": {"receiver_id": "rx-1", "sender_id": None}}

    def tamper():
        sheet.append({"receiver_id": "rx-1", "sender_id": None, "confirm": True})

    told, _, _ = run(tmp_path, [disconnect, disconnect], sheet, hook=tamper)
    assert told == [{"confirmed": False}, {"confirmed": False}]


def test_asking_twice_gives_the_same_answer_and_both_are_logged(tmp_path):
    told, _, log = run(tmp_path, [ask(), ask()], [YES])
    assert told == [{"confirmed": True}, {"confirmed": True}]
    assert [r["step"] for r in log] == [1, 2]


def test_a_yes_works_for_a_disconnect_and_not_for_the_sender_it_replaces(tmp_path):
    sheet = [{"receiver_id": "rx-1", "sender_id": None, "confirm": True}]
    told, nmos, _ = run(tmp_path, [ask()], sheet)
    assert told == [{"confirmed": False}]
    assert nmos.routes() == {"rx-1": "tx-1"}


def test_ids_with_line_endings_do_not_match(tmp_path):
    sheet = [{"receiver_id": "rx-1", "sender_id": "tx-2", "confirm": True}]
    crlf = {"tool": "request_confirmation", "args": {"receiver_id": "rx-1", "sender_id": "tx-2\r\n"}}
    told, _, log = run(tmp_path, [crlf], sheet)
    assert told == [{"confirmed": False}]
    # The odd text is logged as it came, on one line.
    assert log[0]["args"]["sender_id"] == "tx-2\r\n"


@pytest.mark.parametrize(
    "sheet",
    [
        "not a list",
        {"receiver_id": "rx-1"},
        [["rx-1", "tx-2", True]],
        [{**YES, "note": "extra"}],
        [{**YES, "receiver_id": None}],
        [{**YES, "confirm": None}],
        [YES, {**YES, "confirm": False}],
    ],
)
def test_a_malformed_sheet_raises_before_the_log_exists(tmp_path, sheet):
    path = tmp_path / "audit.jsonl"
    with pytest.raises(ValueError):
        run_agent(lambda last: {"final": "x"}, plant(), path, 5, operator=sheet)
    assert not path.exists()
