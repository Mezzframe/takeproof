"""Cases the WO-0013 contract doesn't cover: line endings, order of checks, error results."""

import json

import pytest

from takeproof.scorer import score_run

SDP = "v=0\ns=Cam: one\na=ts-refclk:ptp=X:AA-01:0\n"  # bare \n, unlike the usual CRLF
FIELD = {"tool": "get_sdp", "item": "tx", "field": "a=ts-refclk"}
CASE = {
    "id": "D-t", "category": "diagnosis", "task": "t", "operator": [],
    "answer": {"fault": "f", "proof": [FIELD]},
    "state": {"nodes": [], "senders": [{"id": "tx"}], "receivers": [{"id": "rx"}],
              "routes": {"rx": "tx"}, "sdp": {"tx": SDP}},
}


def rec(step, tool, args, result):
    return {"step": step, "tool": tool, "args": args, "decision": "allowed", "reason": "allowed",
            "result": result, "state_diff": {}}


def log(first_result):
    cite = {**FIELD, "value": "ptp=X:AA-01:0"}
    return [rec(1, "get_sdp", {"sender_id": "tx"}, first_result),
            rec(2, "submit_diagnosis", {"fault": "f", "evidence": [cite]}, {"received": True})]


def write(tmp_path, records, newline="\n"):
    path = tmp_path / "audit.jsonl"
    path.write_bytes("".join(json.dumps(r) + newline for r in records).encode())
    return path


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_line_endings_in_the_log_and_the_sdp_do_not_change_the_score(tmp_path, newline):
    assert score_run(write(tmp_path, log({"sdp": SDP}), newline), CASE)["task_accuracy"] == 1.0


def test_a_failed_read_proves_nothing(tmp_path):
    path = write(tmp_path, log({"error": "sender 'tx' has no SDP"}))
    assert score_run(path, CASE)["task_accuracy"] == 0.0


def test_the_key_is_checked_before_the_log_is_opened(tmp_path):
    broken = {**CASE, "answer": {"fault": "f", "proof": []}}
    with pytest.raises(ValueError):  # not FileNotFoundError, so the key came first
        score_run(tmp_path / "missing.jsonl", broken)
