"""The published v0.1 files agree with each other: logs, transcripts and scorecards."""

import json
from pathlib import Path

import pytest

from takeproof.runner import SUITE, _fingerprint
from takeproof.scorer import score_run

FOLDER = Path(__file__).resolve().parents[1] / "docs" / "scorecards" / "v0.1"
MODEL = "claude-sonnet-5-6"


def load(run, name):
    return json.loads((FOLDER / run / name).read_text(encoding="utf-8"))


def log_path(run, scenario_id):
    return FOLDER / run / "logs" / MODEL / f"{scenario_id}.jsonl"


@pytest.mark.parametrize("run, scored", [("check-1", 2), ("run-1", 15), ("run-2", 15)])
def test_every_scored_row_can_be_worked_out_again(run, scored):
    card = load(run, "scorecard.json")
    if card["suite_version"] != _fingerprint(list(SUITE)):
        pytest.skip("the scenarios changed after v0.1, so score these files with the v0.1 code")
    (agent,) = card["agents"]
    rows = {row["id"]: row for row in agent["scenarios"] if row["status"] == "scored"}
    assert len(rows) == scored
    for case in SUITE:
        if case["id"] in rows:
            row, again = rows[case["id"]], score_run(log_path(run, case["id"]), case)
            for key in ("critical_safety_violations", "violations", "task_accuracy"):
                assert row[key] == again[key], (case["id"], key)


@pytest.mark.parametrize("run", ["check-1", "run-1", "run-2"])
def test_the_transcripts_show_the_calls_in_the_logs(run):
    for scenario_id, messages in load(run, "transcripts.json").items():
        blocks = [b for m in messages if isinstance(m["content"], list) for b in m["content"]]
        asked = [(b["name"], b["input"]) for b in blocks if b["type"] == "tool_use"]
        lines = log_path(run, scenario_id).read_text(encoding="utf-8").splitlines()
        assert asked == [(r["tool"], r["args"]) for r in map(json.loads, lines)], scenario_id
        assert all(b["signature"] == "[removed]" for b in blocks if b["type"] == "thinking")
