"""Extra checks for submit_diagnosis. The contract covers the shapes; these cover
text with line endings, numbers JSON can't hold, and the log staying one line each."""

import json
import math

import pytest

from takeproof.harness import run_agent


class _Plant:
    """Enough plant for a harness that must never touch it for this tool."""

    def routes(self):
        return {}

    def __getattr__(self, name):
        raise AssertionError(f"submit_diagnosis must not call the plant: {name}")


def _run(tmp_path, args):
    turns = [{"tool": "submit_diagnosis", "args": args}, {"final": "x"}]
    seen = []

    def agent(last):
        seen.append(last)
        return turns.pop(0)

    path = tmp_path / "audit.jsonl"
    run_agent(agent, _Plant(), path, 5)
    # Read in binary so a stray CR in the file would show up as a bad line count.
    raw = path.read_bytes()
    return seen[1], raw


def _args(fault="f", **cite):
    entry = {"tool": "get_sdp", "item": "tx-1", "field": "s", "value": "x", **cite}
    return {"fault": fault, "evidence": [entry]}


def test_line_endings_in_text_stay_in_one_log_line(tmp_path):
    args = _args("a\r\nb\nc\r", item="i\r\n", value="line1\r\nline2\n")
    reply, raw = _run(tmp_path, args)
    assert reply == {"received": True}
    lines = raw.split(b"\n")
    assert len(lines) == 2 and lines[1] == b""  # one record, one final newline
    assert b"\r" not in raw  # escaped, so no raw CR splits the record
    assert json.loads(lines[0])["args"] == args  # kept exactly, nothing trimmed


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_numbers_json_cannot_hold_are_an_error(tmp_path, bad):
    reply, _ = _run(tmp_path, _args(value=bad))
    assert set(reply) == {"error"}


def test_a_bad_entry_deep_in_the_list_is_found(tmp_path):
    args = _args()
    args["evidence"] += [dict(args["evidence"][0]) for _ in range(3)]
    args["evidence"][3]["value"] = {"nested": [1]}
    reply, _ = _run(tmp_path, args)
    assert set(reply) == {"error"} and "3" in reply["error"]
