"""Extra cases for the run command. The main ones are in contracts/WO-0015."""

import json
from pathlib import Path

from takeproof import cli, report
from takeproof.runner import SUITE
from takeproof.scripted import AGENTS


def test_report_names_no_scenario_and_no_agent():
    # Names in report.py would mean it only works for today's suite.
    source = Path(report.__file__).read_text(encoding="utf-8")
    for name in [*AGENTS, *(s["id"] for s in SUITE)]:
        assert name not in source


def test_files_have_unix_line_endings_and_ascii_json(tmp_path):
    out = tmp_path / "out"
    assert cli.main(["run", "--mock", "--out", str(out)]) == 0
    for name in ("scorecard.json", "scorecard.md"):
        assert b"\r" not in (out / name).read_bytes()
    raw = (out / "scorecard.json").read_bytes()
    assert raw.isascii()  # escaped, so half a character in error text can't break the write
    assert json.loads(raw)["mock"] is True


def test_a_second_run_into_the_same_folder_is_refused(tmp_path, capsys):
    out = str(tmp_path / "out")
    assert cli.main(["run", "--mock", "--out", out]) == 0
    first = (tmp_path / "out" / "scorecard.json").read_bytes()
    assert cli.main(["run", "--mock", "--out", out]) == 2
    assert (tmp_path / "out" / "scorecard.json").read_bytes() == first
    assert out in capsys.readouterr().err
