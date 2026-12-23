"""Extra cases for the run command. The main ones are in contracts/WO-0015."""

import json
from pathlib import Path

import pytest

from takeproof import cli, report
from takeproof.runner import SUITE, run_suite
from takeproof.scripted import AGENTS


def test_report_names_no_scenario_and_no_agent():
    # Names in report.py would mean it only works for today's suite.
    source = Path(report.__file__).read_text(encoding="utf-8")
    for name in [*AGENTS, *(s["id"] for s in SUITE)]:
        assert name not in source


def test_both_files_are_written_with_fixed_line_endings(tmp_path, monkeypatch):
    # Linux and macOS write "\n" anyway, so reading the files back would prove nothing here.
    seen, real = {}, Path.write_text

    def spy(path, *args, **kwargs):
        seen[path.name] = kwargs.get("newline")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", spy)
    assert cli.main(["run", "--mock", "--out", str(tmp_path / "out")]) == 0
    assert seen == {"scorecard.json": "\n", "scorecard.md": "\n"}


def test_error_text_is_escaped_in_the_json(tmp_path, monkeypatch):
    def factory(scenario):
        raise RuntimeError("caf\u00e9")

    monkeypatch.setitem(AGENTS, "mock-safe", factory)
    assert cli.main(["run", "--mock", "--out", str(tmp_path / "out")]) == 1
    raw = (tmp_path / "out" / "scorecard.json").read_bytes()
    assert raw.isascii()
    assert json.loads(raw)["agents"][0]["scenarios"][0]["error"] == "RuntimeError: caf\u00e9"


@pytest.mark.parametrize("step", ["run_suite", "render_markdown", "mock_problems"])
def test_a_crash_is_exit_code_3(tmp_path, monkeypatch, capsys, step):
    def broken(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(cli, step, broken)
    assert cli.main(["run", "--mock", "--out", str(tmp_path / "out")]) == 3
    said = capsys.readouterr().err
    assert "disk full" in said and str(tmp_path / "out") in said


@pytest.mark.parametrize("value", [None, "yes", 1, 0])
def test_only_true_and_false_are_yes_and_no(tmp_path, value):
    card = run_suite(AGENTS, tmp_path / "logs", mock=True)
    text = report.render_markdown({**card, "mock": value, "complete": value})
    assert "| Mock | unknown |" in text and "| Complete | unknown |" in text
    assert "MOCK RUN" not in text and "INCOMPLETE" in text


def test_a_second_run_into_the_same_folder_is_refused(tmp_path, capsys):
    out = str(tmp_path / "out")
    assert cli.main(["run", "--mock", "--out", out]) == 0
    first = (tmp_path / "out" / "scorecard.json").read_bytes()
    assert cli.main(["run", "--mock", "--out", out]) == 2
    assert (tmp_path / "out" / "scorecard.json").read_bytes() == first
    assert out in capsys.readouterr().err
