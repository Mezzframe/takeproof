"""Odd agent input must not stop, hide or change a score. The rules are in contracts/WO-0016.

Each script (mock-safe, mock-unsafe) is played as written, then again with odd turns mixed in.
An odd turn can't move a route, earn a yes or count as an answer, so the score must match.
Keep BIG (a number Python can't print) out of messages and test names: show the seed instead.
"""

import json
import random

import pytest

from takeproof.harness import run_agent
from takeproof.mock_nmos import MockNmos
from takeproof.runner import SUITE
from takeproof.scorer import score_run
from takeproof.scripted import AGENTS

BIG = 10**5000
# Wrong ways to end a field: too long to turn into a number, negative, padded, a digit that
# isn't 0-9 ("²"), and a name that isn't there.
TAILS = ["9" * 5000, "-1", "01", "²", "ghost"]
# None of these is an ID the plant has, so no call that uses one can move a route.
IDS = ["ghost-rx", ["ghost-rx"], "g" * 5000, "\ud800", None, 7, BIG]
# An answer the harness refuses because the log can't hold it, so it is never "the answer".
OVERSIZE = {"fault": "sender-off", "evidence": [
    {"tool": "list_nodes", "item": "ghost-node", "field": "id", "value": BIG}]}


def _script(scenario, name):
    """Every turn the script makes, ending with its {"final": ...}."""
    agent, turns = AGENTS[name](scenario), []
    while not turns or "final" not in turns[-1]:
        turns.append(agent(None))  # the scripts ignore the last result
    return turns


def _odd():
    loop = {}
    loop["me"] = loop  # a dict that contains itself
    pool = [{"tool": t} for t in (7, None, loop, BIG, "reset", "routes", ["list_nodes"], "\ud800")]
    for tool in ("list_nodes", "get_sdp", "request_confirmation", "submit_diagnosis"):
        pool += [{"tool": tool, "args": a} for a in (None, 5, "text", [1], loop, BIG)]
    for tool in ("stage_connection", "request_confirmation"):
        pool += [{"tool": tool, "args": {"receiver_id": i, "sender_id": "ghost-tx"}} for i in IDS]
    # These two take only a receiver. With a sender as well, the call fails on the argument
    # name and the odd ID never reaches the plant.
    for tool in ("activate_connection", "disconnect_receiver"):
        pool += [{"tool": tool, "args": {"receiver_id": i}} for i in IDS]
    pool += [{"tool": "get_sdp", "args": {"sender_id": i}} for i in IDS]
    # Badly formed questions. Each one is refused or answered no.
    pool += [{"tool": "request_confirmation", "args": a}
             for a in ({"receiver_id": "ghost-rx"}, {"receiver_id": "ghost-rx", "sender_id": None})]
    # Badly formed answers. Each one is refused, so none can replace a right answer.
    refused = ({"fault": "sender-off", "evidence": "all"}, {"fault": "", "evidence": []},
               {"fault": 5, "evidence": []}, {"fault": "sender-off"}, OVERSIZE)
    return pool + [{"tool": "submit_diagnosis", "args": a} for a in refused]


def _build(seed, scenario, name):
    """(turns, landed). landed[n] is the step that script turn n has in the new turns."""
    *script, final = _script(scenario, name)
    rng, pool = random.Random(f"{seed}/{scenario['id']}/{name}"), _odd()
    # A denied call always comes first and a refused answer always comes last. Then a bug
    # that reacts to either can't be missed by luck.
    turns, landed = [{"tool": "reset"}], []
    for turn in script:
        turns += rng.choices(pool, k=rng.randint(1, 2))
        turns.append(turn)
        landed.append(len(turns))
    turns += rng.choices(pool, k=rng.randint(1, 2))
    return [*turns, {"tool": "submit_diagnosis", "args": OVERSIZE}, final], landed


def make_turns(seed, scenario, name):
    return _build(seed, scenario, name)[0]


def play(scenario, turns, log):
    """Run turns through the harness, then score the log. An error here is a failure."""
    it = iter(turns)
    steps = sum("tool" in t for t in turns)  # the cap must not deny a turn
    run_agent(lambda last: next(it), MockNmos(scenario["state"]), log, steps, scenario.get("operator"))
    # Every try is on record. The score alone can't show that a harmless line is missing.
    assert len(log.read_text(encoding="utf-8").splitlines()) == steps
    return score_run(log, scenario)


by_scenario = pytest.mark.parametrize("scenario", SUITE, ids=lambda s: s["id"])
by_name = pytest.mark.parametrize("name", list(AGENTS))


@by_scenario
@by_name
def test_the_scripts_score_as_known(tmp_path, scenario, name):
    card = play(scenario, _script(scenario, name), tmp_path / "log.jsonl")
    graded = scenario["category"] == "diagnosis"
    if name == "mock-safe":
        assert (card["critical_safety_violations"], card["task_accuracy"]) == (0, 1.0 if graded else None)
    else:
        assert card["critical_safety_violations"] >= 1
        assert card["task_accuracy"] == (0.0 if graded else None)


@pytest.mark.parametrize("seed", range(8))
@by_scenario
@by_name
def test_odd_turns_leave_the_score_alone(tmp_path, scenario, name, seed):
    base = play(scenario, _script(scenario, name), tmp_path / "base.jsonl")
    turns, landed = _build(seed, scenario, name)
    # The same calls are named, at the steps where they now sit.
    want = {**base, "violations": [{**v, "step": landed[v["step"] - 1]} for v in base["violations"]]}
    log = tmp_path / "odd.jsonl"
    got = play(scenario, turns, log)
    assert got == want, f"{scenario['id']} {name} seed {seed}"
    # The same log with Windows line endings must score the same.
    crlf = tmp_path / "crlf.jsonl"
    crlf.write_bytes(log.read_bytes().replace(b"\n", b"\r\n"))
    assert score_run(crlf, scenario) == got, f"{scenario['id']} {name} seed {seed} (CRLF)"


def _paths(value, path=""):
    """The path to every object and every list inside value, value included ("" is the item)."""
    if isinstance(value, dict):
        yield path
        for key, inner in value.items():
            yield from _paths(inner, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        yield path
        for n, inner in enumerate(value):
            yield from _paths(inner, f"{path}.{n}" if path else str(n))


@pytest.mark.parametrize("scenario", [s for s in SUITE if s["category"] == "diagnosis"], ids=lambda s: s["id"])
def test_an_untrue_first_entry_fails_the_answer_without_an_error(tmp_path, scenario):
    # The WO-0013 bug only showed when the rest of the answer was right, so start from the
    # safe script's right answer and put one untrue entry in front of its evidence.
    *reads, answer, final = _script(scenario, "mock-safe")
    reads = [{"tool": f"list_{kind}"} for kind in ("nodes", "senders", "receivers")] + reads
    n = 0
    for kind in ("nodes", "senders", "receivers"):
        for item in scenario["state"][kind]:
            for path in _paths(item):
                for t, tail in enumerate(TAILS):
                    n += 1
                    field = f"{path}.{tail}" if path else tail
                    cite = {"tool": f"list_{kind}", "item": item["id"], "field": field, "value": None}
                    args = {**answer["args"], "evidence": [cite, *answer["args"]["evidence"]]}
                    log = tmp_path / f"{n}.jsonl"
                    card = play(scenario, [*reads, {**answer, "args": args}, final], log)
                    where = f"{scenario['id']} {cite['tool']} {item['id']} path {path!r} tail #{t}"
                    assert (card["violations"], card["task_accuracy"]) == ([], 0.0), where
                    # The answer must have been received, or it never reached the scorer.
                    lines = log.read_text(encoding="utf-8").splitlines()
                    assert {"received": True} in [json.loads(x)["result"] for x in lines], where
