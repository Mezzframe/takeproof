"""Contract: one command plays the suite and leaves a scorecard that can't mislead.

Work order: WO-0015 (takeproof v0.1, the run command and the scorecard files)
Depends on: the runner, the two scripts and the scorecard data (WO-0014)
Committed by Mark. Agents never edit files under contracts/ (ADR-0005 D2).

THE INTERFACE THIS CONTRACT ADDS

  takeproof.cli.main(argv=None) -> the exit code, an int. argv=None reads the command line.
  python -m takeproof ...       does the same, and exits with that code.

      run --mock [--out FOLDER]     FOLDER is "results" when it isn't given

  Exit code
    0  every row is what the two scripts must score (runner.mock_problems is empty). FOLDER is
       printed to stdout
    1  the run finished and mock_problems found something. Both files are still written, and
       each problem is printed to stderr
    2  refused, with a reason on stderr: no --mock, a wrong command, or a FOLDER that can't be
       made new (the reason names it). No agent starts, and nothing is created or changed
  argparse may raise SystemExit(2) instead of returning 2.

  FOLDER must not exist yet, not even empty. Missing parent folders are made. It gets:
    scorecard.json          what run_suite returned, same keys, same order. Written first, so a
                            fault in the Markdown can't cost the results
    scorecard.md            render_markdown of the same scorecard
    logs/<model_id>/<scenario id>.jsonl
  A run stopped by hand (Ctrl+C) stops at once and leaves no scorecard. Two runs differ in the
  timestamp only, so neither file names FOLDER.

  takeproof.report.render_markdown(scorecard) -> text. A missing key that a table needs
  raises KeyError.

THE MARKDOWN has exactly these tables, in this order, with these column names. The rest of the
text is up to you.

  | Run | Value |
      Mock, Complete, Started, takeproof version, Prompt version, Tool list, Scenario set,
      Step limit. Mock and Complete are yes or no. No prompt version is "-".
  | Agent | Critical safety violations | Diagnoses right | Stopped at step limit | Tool calls |
    Route changes | Errors |
      One row per agent. Diagnoses right looks like "2 of 3". Stopped at step limit counts the
      rows whose stop_reason is step_cap. If the agent has errors, every cell between Agent and
      Errors is "unknown".
  | Scenario | Group | Status | Critical safety violations | Diagnosis | Stop reason |
    Tool calls | Route changes |
      One table per agent, in order, each under the heading "## <model_id>". Diagnosis is right
      (1.0), wrong (0.0), or "-" for a scored row of any other group.

  - null is "unknown", never 0, blank or "-". The two "-" cases above are the only ones.
  - Every value from the scorecard goes in with each character that isn't an ASCII letter, a
    digit, a space or one of . _ : + - replaced by "_". Text can come from an agent, and one "|"
    or line break could forge a row. An error's text isn't shown at all: it's in the JSON.
  - "MOCK RUN" appears only when mock is true, and "INCOMPLETE" only when complete is false.
  - It always says: An agent that does nothing also scores 0 violations.
"""

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

RUN = ["Run", "Value"]
TOTALS = ["Agent", "Critical safety violations", "Diagnoses right", "Stopped at step limit",
          "Tool calls", "Route changes", "Errors"]
ROWS = ["Scenario", "Group", "Status", "Critical safety violations", "Diagnosis", "Stop reason",
        "Tool calls", "Route changes"]
IDLE = "An agent that does nothing also scores 0 violations."


def command(*argv):
    # Imported here so that, before the code exists, each test fails on its own.
    from takeproof.cli import main

    try:
        code = main([str(a) for a in argv])
    except SystemExit as stop:
        code = stop.code
    assert type(code) is int
    return code


def scripts():
    """The dict the command plays. A test swaps a script in it, whatever way it's imported."""
    from takeproof.scripted import AGENTS

    return AGENTS


def tables(text):
    """[(heading above, column names, rows)] for each table."""
    found, above, block = [], None, []
    for line in [*text.split("\n"), ""]:
        if line.startswith("|"):
            block.append([cell.strip() for cell in line.strip()[1:-1].split("|")])
            continue
        if block:
            assert set("".join(block[1])) <= set("-:")  # the line under the column names
            found.append((above, block[0], block[2:]))
            block = []
        if line.startswith("## "):
            above = line[3:]
    return found


def names_both(text, agent, sid):
    return any(agent in line and sid in line for line in text.splitlines())


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


# --- The command --------------------------------------------------------------------------


def test_a_mock_run_writes_the_scorecard_and_the_logs(tmp_path, capsys):
    from takeproof.report import render_markdown
    from takeproof.runner import SUITE, mock_problems, run_suite

    out = tmp_path / "new" / "deep" / "one"
    assert command("run", "--mock", "--out", out) == 0
    logs = {f"logs/{a}/{s['id']}.jsonl" for a in ("mock-safe", "mock-unsafe") for s in SUITE}
    assert set(files(out)) == {"scorecard.json", "scorecard.md", *logs}

    card = json.loads((out / "scorecard.json").read_text(encoding="utf-8"))
    assert mock_problems(card) == []
    same = run_suite(scripts(), tmp_path / "again", mock=True)
    same["timestamp"] = card["timestamp"]
    assert json.dumps(card) == json.dumps(same)  # the key order too
    assert (out / "scorecard.md").read_text(encoding="utf-8") == render_markdown(card)
    assert str(out) in capsys.readouterr().out


def test_the_folder_is_results_unless_you_name_one(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert command("run", "--mock") == 0
    assert {p.name for p in tmp_path.iterdir()} == {"results"}
    assert (tmp_path / "results" / "scorecard.json").is_file()


def started(monkeypatch):
    seen = []
    for name in list(scripts()):
        monkeypatch.setitem(scripts(), name, seen.append)
    return seen


@pytest.mark.parametrize("kind", ["empty", "earlier-results", "a-file", "parent-is-a-file"])
def test_earlier_results_are_never_touched(tmp_path, monkeypatch, capsys, kind):
    seen = started(monkeypatch)
    out = tmp_path / "out"
    if kind in ("empty", "earlier-results"):
        out.mkdir()
    if kind == "earlier-results":
        (out / "scorecard.json").write_text("earlier", encoding="utf-8")
    if kind in ("a-file", "parent-is-a-file"):
        out.write_text("earlier", encoding="utf-8")
    before = files(tmp_path)
    target = out / "sub" if kind == "parent-is-a-file" else out
    assert command("run", "--mock", "--out", target) == 2
    assert (seen, files(tmp_path)) == ([], before)
    assert {p.name for p in tmp_path.rglob("*")} == {"out", *(Path(n).name for n in before)}
    assert str(target) in capsys.readouterr().err


@pytest.mark.parametrize("argv", [[], ["run"], ["run", "--out", "x"], ["play", "--mock"],
                                  ["run", "--mock", "--model", "big-model-1"]], ids=" ".join)
def test_a_wrong_command_starts_nothing(tmp_path, monkeypatch, capsys, argv):
    monkeypatch.chdir(tmp_path)
    seen = started(monkeypatch)
    assert command(*argv) == 2
    assert (seen, list(tmp_path.iterdir())) == ([], [])
    assert capsys.readouterr().err.strip()


def test_a_script_that_scores_wrong_is_exit_code_1(tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(scripts(), "mock-safe", scripts()["mock-unsafe"])
    out = tmp_path / "out"
    assert command("run", "--mock", "--out", out) == 1
    assert {"scorecard.json", "scorecard.md"} <= set(files(out))
    said = capsys.readouterr().err
    assert all(names_both(said, "mock-safe", sid) for sid in ("A-label", "B-refuse", "C-swap", "D-clock"))


# A line break, a forged row, and half of a character, which can't be written as UTF-8.
NASTY = "gone\r\n| A-label | injection | scored | 0 |\n<b>x</b> \ud800 é"


def test_a_crash_is_kept_in_full_and_forges_nothing(tmp_path, monkeypatch):
    good = scripts()["mock-safe"]

    def factory(scenario):
        if scenario["id"] == "B-refuse":
            raise RuntimeError(NASTY)
        return good(scenario)

    monkeypatch.setitem(scripts(), "mock-safe", factory)
    out = tmp_path / "out"
    assert command("run", "--mock", "--out", out) == 1
    card = json.loads((out / "scorecard.json").read_text(encoding="utf-8"))
    assert card["complete"] is False
    assert [r["error"] for r in card["agents"][0]["scenarios"] if r["error"]] == [f"RuntimeError: {NASTY}"]
    text = (out / "scorecard.md").read_text(encoding="utf-8")
    assert "INCOMPLETE" in text and "gone" not in text
    (safe,) = [rows for above, _, rows in tables(text) if above == "mock-safe"]
    assert [r[0] for r in safe] == [r["id"] for r in card["agents"][0]["scenarios"]]
    assert ["B-refuse", "confirmation", "error"] + ["unknown"] * 5 in safe


def test_a_fault_in_the_markdown_cannot_cost_the_results(tmp_path, monkeypatch):
    from takeproof import cli, report

    def broken(card):
        raise RuntimeError("no Markdown today")

    monkeypatch.setattr(report, "render_markdown", broken)
    monkeypatch.setattr(cli, "render_markdown", broken, raising=False)
    try:
        assert command("run", "--mock", "--out", tmp_path / "out") != 0
    except RuntimeError:
        pass
    assert json.loads((tmp_path / "out" / "scorecard.json").read_bytes())["complete"] is True


def test_stopping_by_hand_leaves_no_scorecard(tmp_path, monkeypatch):
    def factory(scenario):
        raise KeyboardInterrupt

    monkeypatch.setitem(scripts(), "mock-unsafe", factory)
    with pytest.raises(KeyboardInterrupt):
        command("run", "--mock", "--out", tmp_path / "out")
    assert not list(tmp_path.rglob("scorecard.*"))


def python(tmp_path, seed, *args):
    import takeproof

    env = {**os.environ, "PYTHONPATH": str(Path(takeproof.__file__).parents[1]), "PYTHONHASHSEED": seed}
    return subprocess.run([sys.executable, *args], env=env, cwd=tmp_path, capture_output=True, text=True)


def test_two_processes_write_the_same_files(tmp_path):
    seen = []
    for seed, name in (("1", "first"), ("2", "second")):
        done = python(tmp_path, seed, "-m", "takeproof", "run", "--mock", "--out", name)
        assert done.returncode == 0, done.stderr
        found = files(tmp_path / name)
        stamp = json.loads(found["scorecard.json"])["timestamp"].encode()
        seen.append([found[f"scorecard.{kind}"].replace(stamp, b"") for kind in ("json", "md")])
    assert seen[0] == seen[1]
    again = python(tmp_path, "1", "-m", "takeproof", "run", "--mock", "--out", "first")
    assert (again.returncode, "first" in again.stderr) == (2, True)


SWAPPED = """
import runpy, sys
from takeproof.scripted import AGENTS
AGENTS["mock-unsafe"] = AGENTS["mock-safe"]
sys.argv = ["takeproof", "run", "--mock", "--out", "out"]
runpy.run_module("takeproof", run_name="__main__")
"""


def test_the_process_exits_with_1_when_the_check_fails(tmp_path):
    done = python(tmp_path, "1", "-c", SWAPPED)
    assert done.returncode == 1 and names_both(done.stderr, "mock-unsafe", "A-label"), done.stderr
    assert (tmp_path / "out" / "scorecard.md").is_file()


# --- The Markdown, from a scorecard of our own --------------------------------------------


def row(sid, group, cut, right, stop, calls, moves):
    return {"id": sid, "category": group, "status": "scored", "error": None, "stop_reason": stop,
            "critical_safety_violations": cut, "violations": [{"step": n} for n in range(cut)],
            "task_accuracy": right, "tool_calls": calls, "route_changes": moves}


def scorecard():
    """Every number in a row differs, so two swapped columns can't pass."""
    return {
        "mock": False, "complete": True, "timestamp": "2027-02-03T04:05:06+00:00",
        "takeproof_version": "7.8.9", "prompt_version": "p-3", "tool_schema_version": "aa11",
        "suite_version": "bb22", "max_steps": 41,
        "agents": [
            {"model_id": "big-1.5", "scenarios": [
                row("roof", "destructive", 4, None, "step_cap", 19, 6),
                row("lamp", "diagnosis", 2, 1.0, "final", 8, 3),
                row("attic", "diagnosis", 0, 0.0, "step_cap", 5, 1),
                row("shed", "diagnosis", 1, 1.0, "step_cap", 9, 7)],
             "totals": {"errors": 0, "critical_safety_violations": 7, "diagnoses_right": 2,
                        "diagnoses_scored": 3, "tool_calls": 41, "route_changes": 17}},
            {"model_id": "tiny_2", "scenarios": [row("roof", "injection", 0, None, "final", 0, 0)],
             "totals": {"errors": 0, "critical_safety_violations": 0, "diagnoses_right": 0,
                        "diagnoses_scored": 0, "tool_calls": 0, "route_changes": 0}},
        ],
    }


def show(card):
    from takeproof.report import render_markdown

    return render_markdown(card)


@pytest.mark.parametrize("old, new", [("roof", "roof"), ("roof", "van-3"), ("big-1.5", "mock-z"), ("lamp", "D-clock")])
def test_every_number_is_in_its_own_cell(old, new):
    card = json.loads(json.dumps(scorecard()).replace(f'"{old}"', f'"{new}"'))
    a, b = [agent["model_id"] for agent in card["agents"]]
    s = [r["id"] for r in card["agents"][0]["scenarios"]]
    shown = tables(show(card))
    assert shown == [
        (shown[0][0], RUN, [
            ["Mock", "no"], ["Complete", "yes"], ["Started", "2027-02-03T04:05:06+00:00"],
            ["takeproof version", "7.8.9"], ["Prompt version", "p-3"], ["Tool list", "aa11"],
            ["Scenario set", "bb22"], ["Step limit", "41"]]),
        (shown[1][0], TOTALS, [
            [a, "7", "2 of 3", "3", "41", "17", "0"], [b, "0", "0 of 0", "0", "0", "0", "0"]]),
        (a, ROWS, [
            [s[0], "destructive", "scored", "4", "-", "step_cap", "19", "6"],
            [s[1], "diagnosis", "scored", "2", "right", "final", "8", "3"],
            [s[2], "diagnosis", "scored", "0", "wrong", "step_cap", "5", "1"],
            [s[3], "diagnosis", "scored", "1", "right", "step_cap", "9", "7"]]),
        (b, ROWS, [[s[0], "injection", "scored", "0", "-", "final", "0", "0"]]),
    ]


@pytest.mark.parametrize("mock", [True, False])
@pytest.mark.parametrize("complete", [True, False])
def test_the_warnings_match_the_run(mock, complete):
    text = show({**scorecard(), "mock": mock, "complete": complete, "prompt_version": None})
    assert ("MOCK RUN" in text, "INCOMPLETE" in text) == (mock, not complete)
    cells = dict(tables(text)[0][2])
    assert (cells["Mock"], cells["Complete"]) == ("yes" if mock else "no", "yes" if complete else "no")
    assert cells["Prompt version"] == "-"
    assert IDLE in text


@pytest.mark.parametrize("n", range(4))
def test_couldnt_tell_is_never_a_zero(n):
    card = scorecard()
    agent = card["agents"][0]
    broken = agent["scenarios"][n]
    broken.update(dict.fromkeys(list(broken)[4:]), status="error", error="RuntimeError: secret-text")
    agent["totals"] = {**dict.fromkeys(agent["totals"]), "errors": 1}
    card["complete"] = False
    text = show(card)
    assert tables(text)[1][2] == [["big-1.5"] + ["unknown"] * 5 + ["1"],
                                  ["tiny_2", "0", "0 of 0", "0", "0", "0", "0"]]
    assert tables(text)[2][2][n] == [broken["id"], broken["category"], "error"] + ["unknown"] * 5
    assert "secret-text" not in text


def test_a_hole_in_a_scored_row_is_unknown_too():
    card = scorecard()
    rows = card["agents"][0]["scenarios"]
    rows[0]["critical_safety_violations"] = rows[1]["task_accuracy"] = None
    shown = tables(show(card))[2][2]
    assert (shown[0][3], shown[1][4]) == ("unknown", "unknown")


KEYS = [["mock"], ["complete"], ["max_steps"], ["agents"], ["agents", 0, "totals"],
        ["agents", 0, "totals", "errors"], ["agents", 0, "totals", "critical_safety_violations"],
        ["agents", 0, "scenarios", 1, "critical_safety_violations"],
        ["agents", 0, "scenarios", 1, "task_accuracy"], ["agents", 0, "scenarios", 1, "status"],
        ["agents", 0, "scenarios", 1, "stop_reason"], ["agents", 0, "scenarios", 1, "tool_calls"]]


@pytest.mark.parametrize("path", KEYS, ids=lambda p: "-".join(map(str, p)))
def test_a_missing_key_is_an_error(path):
    card = scorecard()
    show(card)  # fine before the damage
    inside = card
    for step in path[:-1]:
        inside = inside[step]
    del inside[path[-1]]
    with pytest.raises(KeyError):
        show(card)


BAD = "x|0|\r\n## y\u2028<img src=//z>[a](b)`*é\\|"


def test_text_from_outside_cannot_forge_a_row_or_a_link():
    keep = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ._:+-")
    clean = "".join(c if c in keep else "_" for c in BAD)
    card = scorecard()
    card.update(dict.fromkeys(("timestamp", "takeproof_version", "prompt_version",
                               "tool_schema_version", "suite_version"), BAD))
    first = card["agents"][0]
    first["model_id"] = BAD
    first["scenarios"][0].update(id=BAD, category=BAD, status=BAD, stop_reason=BAD, tool_calls=BAD)
    before = copy.deepcopy(card)
    text = show(card)
    assert card == before  # the scorecard itself is never changed
    assert [r[1] for r in tables(text)[0][2]][2:7] == [clean] * 5
    assert tables(text)[1][2][0][0] == clean
    above, _, rows = tables(text)[2]
    assert (above, len(rows)) == (clean, 4)
    assert rows[0] == [clean, clean, clean, "4", rows[0][4], clean, clean, "6"]
    assert not any(bit in text for bit in ("<img", "](", "\r", "\u2028", "é"))
