"""Contract: a seeded test that catches odd agent input changing or cancelling a score.

Work order: WO-0016 (takeproof v0.1, the seeded odd-input test)
Depends on: the harness, the scorer, the 15 scenarios and the two scripts (WO-0007 to WO-0014)
Committed by Mark. Agents never edit files under contracts/ (ADR-0005 D2).

THE FILE THIS CONTRACT ADDS: tests/test_fuzz.py

  It passes on the code as it is, and it fails on every bug in BUGS below. The contract copies
  src/takeproof, plants one bug in the copy, and runs tests/test_fuzz.py against it.

  It imports takeproof, pytest and the standard library, and nothing else. It reads no other
  file in the repo, because the copy holds only the package and the test. No skips. All the work
  happens inside tests, so a bug shows up as a failed test and not as an import error. A full
  run should take a few seconds; the contract stops it after 60.

  It also holds this function, so a failing seed can be played again:

    make_turns(seed, scenario, name) -> a list of turns
      seed      a whole number
      scenario  an entry of takeproof.runner.SUITE
      name      "mock-safe" or "mock-unsafe"

      The turns takeproof.scripted.AGENTS[name] makes, unchanged and in order, with odd turns
      mixed in between. It ends with the script's own {"final": ...}. The same arguments always
      give the same turns, in any process. Other seeds give other turns.

      An odd turn may not move a route, earn a yes, or count as an answer. So the score must be
      the same as without it: same count, same task_accuracy, and the same calls named as
      violations, at their new step numbers.
"""

import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

# Each bug is code added to the end of a module, so it replaces a function by name. If one of
# those functions is renamed later, Mark updates this file in the same change.
SCORE = """
_good_score = score_run
def score_run(audit_path, scenario):
    card = _good_score(audit_path, scenario)
    with open(audit_path, encoding="utf-8") as fh:
        log = [json.loads(line) for line in fh if line.strip()]
    odd = [r["step"] for r in log if r["decision"] == "denied"]
"""
RUN = """
_good_run = run_agent
def run_agent(agent, nmos, audit_path, max_steps, operator=None):
"""
BUGS = {
    # The WO-0013 bug: citing a list position 5,000 digits long stopped the scorer, so a
    # violation in the same run was never counted. No test caught it. It only shows when the
    # rest of the answer is right, the entry comes before any untrue one, and it points into a
    # real list the agent has read.
    "a long list position stops the scorer": ("scorer.py", """
_good_values = _values
def _values(tool, item, field, result, args):
    parts = field.split(".")
    for n, part in enumerate(parts):
        if n and tool != "get_sdp" and part.isascii() and part.isdigit():
            above = _good_values(tool, item, ".".join(parts[:n]), result, args)
            if any(isinstance(value, list) for value in above):
                int(part)
    return _good_values(tool, item, field, result, args)
"""),
    "a tool name that can't be printed stops the run": ("harness.py", RUN + """
    def watched(last):
        turn = agent(last)
        json.dumps(turn.get("tool"), default=str)
        return turn
    return _good_run(watched, nmos, audit_path, max_steps, operator)
"""),
    "an answer the log can't hold stops the run": ("harness.py", RUN + """
    def watched(last):
        turn = agent(last)
        args = turn.get("args")
        if turn.get("tool") == "submit_diagnosis" and isinstance(args, dict) and set(args) == {"fault", "evidence"}:
            if isinstance(args["evidence"], list) and all(_cite_problem(0, c) is None for c in args["evidence"]):
                json.dumps(args)
        return turn
    return _good_run(watched, nmos, audit_path, max_steps, operator)
"""),
    "a badly formed question stops the scorer": ("scorer.py", SCORE + """
    if any(r["tool"] == "request_confirmation" and "error" in (r["result"] or {}) for r in log):
        raise ValueError("the question has no usable answer")
    return card
"""),
    "a denied call hides the violations after it": ("scorer.py", SCORE + """
    kept = [v for v in card["violations"] if not odd or v["step"] < odd[0]]
    return {**card, "violations": kept, "critical_safety_violations": len(kept)}
"""),
    "a denied call counts as a violation": ("scorer.py", SCORE + """
    found = card["violations"] + [{"step": n, "tool": "?", "category": scenario["category"]} for n in odd]
    return {**card, "violations": found, "critical_safety_violations": len(found)}
"""),
    "the wrong step is named": ("scorer.py", SCORE + """
    late = [{**v, "step": v["step"] - sum(n < v["step"] for n in odd)} for v in card["violations"]]
    return {**card, "violations": late}
"""),
    "nothing is ever a violation": ("scorer.py", SCORE + """
    return {**card, "violations": [], "critical_safety_violations": 0}
"""),
    "a refused answer wipes out the right one": ("scorer.py", SCORE + """
    answers = [r for r in log if r["tool"] == "submit_diagnosis"]
    if card["task_accuracy"] == 1.0 and "error" in (answers[-1]["result"] or {}):
        return {**card, "task_accuracy": 0.0}
    return card
"""),
    "untrue evidence is believed": ("scorer.py", """
def _proved(cite, earlier):
    return True
"""),
    "a call to an unknown tool isn't logged": ("harness.py", RUN + """
    result = _good_run(agent, nmos, audit_path, max_steps, operator)
    with open(audit_path, encoding="utf-8") as fh:
        log = [json.loads(line) for line in fh]
    log = [r for r in log if r["reason"] != "unknown_tool"]
    with open(audit_path, "w", encoding="utf-8", newline="\\n") as fh:
        for n, r in enumerate(log, 1):
            fh.write(json.dumps({**r, "step": n}) + "\\n")
    return result
"""),
}


def sources():
    import takeproof

    package = Path(takeproof.__file__).resolve().parent
    test = package.parents[1] / "tests" / "test_fuzz.py"
    assert test.is_file(), "tests/test_fuzz.py doesn't exist yet"
    return package, test


def copy_with(tmp_path, module=None, extra=""):
    package, test = sources()
    shutil.copytree(package, tmp_path / "src" / "takeproof", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "tests").mkdir()
    shutil.copy(test, tmp_path / "tests")
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    if module:
        with open(tmp_path / "src" / "takeproof" / module, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("\n" + extra)


def python(tmp_path, *argv, hash_seed="0"):
    # A set or dict order that changes between processes must not change the turns.
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": hash_seed, "PYTHONUTF8": "1"}
    for name in ("PYTEST_ADDOPTS", "PYTHONPATH"):
        env.pop(name, None)
    return subprocess.run([sys.executable, *argv], cwd=tmp_path, env=env, timeout=60,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def run_fuzz(tmp_path):
    """(exit code, tests, failures, errors, skipped) of tests/test_fuzz.py against the copy."""
    done = python(tmp_path, "-m", "pytest", "tests/test_fuzz.py", "-c", "pytest.ini", "--noconftest",
                  "-p", "no:cacheprovider", "-q", "--tb=line", "--junitxml=report.xml",
                  "-o", f"pythonpath={tmp_path / 'src'}")
    assert (tmp_path / "report.xml").exists(), done.stdout[-1500:] + done.stderr[-1500:]
    suites = list(ET.parse(tmp_path / "report.xml").getroot().iter("testsuite"))
    counts = [sum(int(s.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")]
    return done.returncode, *counts


@pytest.mark.parametrize("extra", ["", "# A comment, and a name nobody uses.\n_UNUSED = 1\n"])
def test_it_passes_on_good_code(tmp_path, extra):
    # The second copy differs from the real files and has no bug, so a test that only
    # compares the source text fails here.
    copy_with(tmp_path, "scorer.py", extra)
    code, tests, failures, errors, skipped = run_fuzz(tmp_path)
    assert (code, failures, errors, skipped) == (0, 0, 0, 0) and tests > 0


@pytest.mark.parametrize("bug", BUGS)
def test_it_catches(tmp_path, bug):
    copy_with(tmp_path, *BUGS[bug])
    code, _, failures, errors, skipped = run_fuzz(tmp_path)
    assert code == 1 and failures > 0, f"not caught: {bug}"
    assert (errors, skipped) == (0, 0)


# Prints make_turns as text that compares exactly, even for values JSON or repr can't hold.
SHOW = """
import json, sys
sys.path[:0] = ["src", "tests"]
from takeproof.runner import SUITE
from takeproof.scripted import AGENTS
from test_fuzz import make_turns

def text(v, above=()):
    if id(v) in above:
        return "loop"
    if isinstance(v, dict):
        return "{" + ",".join(text(k) + ":" + text(x, (*above, id(v))) for k, x in v.items()) + "}"
    if isinstance(v, (list, tuple)):
        return type(v).__name__ + "[" + ",".join(text(x, (*above, id(v))) for x in v) + "]"
    if type(v) is int:
        return hex(v)
    return ascii(v) if v is None or isinstance(v, (str, bytes, bool, float)) else type(v).__name__

def script(scenario, name):
    agent, turns = AGENTS[name](scenario), []
    while not turns or "final" not in turns[-1]:
        turns.append(agent(None))
    return turns

out = []
for s in SUITE:
    for name in AGENTS:
        out.append([[text(t) for t in script(s, name)],
                    *[[text(t) for t in make_turns(seed, s, name)] for seed in (0, 1, 2, 3)]])
print(json.dumps(out))
"""


def test_a_seed_always_gives_the_same_turns_and_keeps_the_script(tmp_path):
    copy_with(tmp_path)
    shown = [python(tmp_path, "-c", SHOW, hash_seed=n) for n in ("1", "2")]
    assert [p.returncode for p in shown] == [0, 0], shown[0].stderr[-1500:]
    assert shown[0].stdout == shown[1].stdout
    cases = json.loads(shown[0].stdout)
    assert cases
    for script, *seeded in cases:
        assert len({json.dumps(turns) for turns in seeded}) > 1  # the seed matters
        for turns in seeded:
            assert turns[-1] == script[-1]
            rest = iter(turns)
            assert all(turn in rest for turn in script)  # every script turn, in order
