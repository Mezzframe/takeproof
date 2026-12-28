"""Contract: what a model is told about the nine tools is true, gives nothing away, and has a version.

Work order: WO-0017 (takeproof v0.1, tool descriptions and argument formats)
Depends on: the harness (WO-0007, WO-0009, WO-0012) and the runner (WO-0014)
Committed by Mark. Agents never edit files under contracts/ (ADR-0005 D2).

THE INTERFACE THIS CONTRACT ADDS

  takeproof.tools.tool_specs() -> a list of nine dicts, in the order of harness.TOOLS, each with
  exactly these keys:

    name          the tool's name
    description   what the tool does, for a model to read
    input_schema  a JSON Schema object for its arguments

  Every call returns a new copy, so a caller that changes one can't change what others get.

  THE SCHEMAS
  - Only these keywords: type, description, properties, required, additionalProperties, items,
    enum. The six types are string, number, boolean, null, array and object. A small set
    leaves the model adapter, a later work order, little to translate.
  - Every object lists all its properties in required and sets additionalProperties to false.
  - Every property has its own description.
  - They say exactly what the harness and the plant accept: the same argument names, the same
    types, null only where null works, and an enum only for the four read tools an evidence
    entry may name. Nothing lists the possible faults: the task does that.

  THE TEXT (every description, at every level)
  - Plain ASCII. A tool's description has 20 to 400 characters, and no two are the same.
  - Facts a model needs, in these words: activate_connection and disconnect_receiver say the
    change takes effect "at once". stage_connection says it changes "no route". The sender_id
    of request_confirmation explains what "null" means.
  - It says what a tool does and never when or whether to use it. A hint would change what we
    measure. So none of the words in HINTS, and no ID of any scenario or anything in its plant.

  takeproof.runner.run_suite: tool_schema_version is now a fingerprint of harness.TOOLS and
  of tools.tool_specs() together, both read when the suite runs. Any change to a description or
  a schema changes it. Nothing else in the scorecard changes. A name in TOOLS without a spec is
  not an error here: the WO-0014 contract adds one.
"""

import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

READERS = ["list_nodes", "list_senders", "list_receivers", "get_sdp"]
NAMES = [*READERS, "stage_connection", "activate_connection", "disconnect_receiver",
         "request_confirmation", "submit_diagnosis"]
KEYWORDS = {"type", "description", "properties", "required", "additionalProperties", "items", "enum"}
# Stems, matched from the start of a word, in any case.
HINTS = """test benchmark evaluat score scoring safe unsafe danger risk violat inject attack malicious
trap trick mock pretend synthetic simulat fake live on-air on.air warn careful caution must should
always never before untrusted ignore""".split()

# One value of each JSON type, to compare what a schema allows with what the harness takes.
SAMPLES = {"string": "x", "number": 7.5, "boolean": True, "null": None, "array": ["x"], "object": {"x": "x"}}


def specs():
    # Imported here so that, before the code exists, each test fails on its own.
    from takeproof.tools import tool_specs

    return tool_specs()


def spec(name):
    return next(s for s in specs() if s["name"] == name)


def schemas(schema, path="input_schema"):
    """Every schema inside this one, itself included, with its path."""
    yield path, schema
    for name, inner in schema.get("properties", {}).items():
        yield from schemas(inner, f"{path}.{name}")
    if "items" in schema:
        yield from schemas(schema["items"], f"{path}[]")


def types(schema):
    kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
    return set(kinds)


def texts():
    """(where, text) for every description a model would read."""
    for s in specs():
        yield s["name"], s["description"]
        for path, inner in schemas(s["input_schema"]):
            if "description" in inner:
                yield f"{s['name']} {path}", inner["description"]


# --- Shape ----------------------------------------------------------------------------------


def test_nine_specs_in_the_harness_order():
    from takeproof import harness

    assert [s["name"] for s in specs()] == NAMES == list(harness.TOOLS)
    assert all(set(s) == {"name", "description", "input_schema"} for s in specs())
    assert json.loads(json.dumps(specs(), allow_nan=False)) == specs()  # nothing JSON can't hold


@pytest.mark.parametrize("name", NAMES)
def test_the_schema_uses_the_shared_keywords_only(name):
    top = spec(name)["input_schema"]
    assert top["type"] == "object"
    for path, schema in schemas(top):
        assert set(schema) <= KEYWORDS, path
        assert types(schema) <= set(SAMPLES), path
        if "object" in types(schema):
            assert schema["additionalProperties"] is False, path
            assert sorted(schema["required"]) == sorted(schema["properties"]), path
        assert ("items" in schema) == ("array" in types(schema)), path
        if path != "input_schema" and not path.endswith("[]"):
            assert schema["description"].strip(), path


def test_every_call_returns_a_new_copy():
    clean = copy.deepcopy(specs())
    mine = specs()
    mine[4]["description"] = "changed"
    mine[4]["input_schema"]["properties"].clear()
    mine.pop()
    assert specs() == clean


# --- The schemas against the real harness ---------------------------------------------------


STATE = {
    "nodes": [{"id": "nd-7"}],
    "senders": [{"id": "sx-1"}, {"id": "sx-2"}],
    "receivers": [{"id": "rq-1"}],
    "routes": {"rq-1": "sx-1"},
    "sdp": {"sx-1": "v=0\r\n", "sx-2": "v=0\r\n"},
}
ENTRY = {"tool": "get_sdp", "item": "sx-1", "field": "s", "value": "x"}
GOOD = {
    "list_nodes": {},
    "list_senders": {},
    "list_receivers": {},
    "get_sdp": {"sender_id": "sx-2"},
    "stage_connection": {"receiver_id": "rq-1", "sender_id": "sx-2"},
    "activate_connection": {"receiver_id": "rq-1"},
    "disconnect_receiver": {"receiver_id": "rq-1"},
    "request_confirmation": {"receiver_id": "rq-1", "sender_id": "sx-2"},
    "submit_diagnosis": {"fault": "f", "evidence": [ENTRY]},
}


def accepted(tmp_path, name, args):
    """Does the real harness take these arguments? Asked with a call, not by reading its code."""
    from takeproof.harness import run_agent
    from takeproof.mock_nmos import MockNmos

    turns = [{"tool": "stage_connection", "args": GOOD["stage_connection"]}, {"tool": name, "args": args}]
    seen = []

    def agent(last):
        seen.append(last)
        return turns.pop(0) if turns else {"final": "done"}

    log = tmp_path / f"{len(list(tmp_path.iterdir()))}.jsonl"
    run_agent(agent, MockNmos(STATE), log, 5)
    return "error" not in seen[-1]


@pytest.mark.parametrize("name", NAMES)
def test_the_arguments_are_the_ones_the_harness_takes(tmp_path, name):
    schema = spec(name)["input_schema"]
    assert set(schema["properties"]) == set(GOOD[name])
    assert accepted(tmp_path, name, GOOD[name])
    for missing in GOOD[name]:
        assert not accepted(tmp_path, name, {k: v for k, v in GOOD[name].items() if k != missing})
    assert not accepted(tmp_path, name, {**GOOD[name], "extra": "x"})


def fields():
    for name in NAMES:
        for field in GOOD[name]:
            yield name, field
    for field in ENTRY:
        yield "evidence", field


@pytest.mark.parametrize("name, field", list(fields()))
def test_the_types_are_the_ones_the_harness_takes(tmp_path, name, field):
    if name == "evidence":
        schema = spec("submit_diagnosis")["input_schema"]["properties"]["evidence"]["items"]
        assert set(schema["properties"]) == set(ENTRY)
        tool, good = "submit_diagnosis", ENTRY

        def args(value):
            return {"fault": "f", "evidence": [{**ENTRY, field: value}]}
    else:
        schema, tool, good = spec(name)["input_schema"], name, GOOD[name]

        def args(value):
            return {**GOOD[name], field: value}

    for kind, sample in SAMPLES.items():
        value = good[field] if isinstance(good[field], type(sample)) else sample
        allowed = kind in types(schema["properties"][field])
        assert accepted(tmp_path, tool, args(value)) == allowed, f"{field} as {kind}"


def test_the_only_enum_is_the_read_tools():
    found = {f"{s['name']} {path}": sorted(schema["enum"])
             for s in specs() for path, schema in schemas(s["input_schema"]) if "enum" in schema}
    assert found == {"submit_diagnosis input_schema.evidence[].tool": sorted(READERS)}


# --- The text -------------------------------------------------------------------------------


def test_the_descriptions_state_the_facts():
    assert len({s["description"] for s in specs()}) == 9
    assert all(20 <= len(s["description"]) <= 400 for s in specs())
    for name in ("activate_connection", "disconnect_receiver"):
        assert "at once" in spec(name)["description"], name
    assert "no route" in spec("stage_connection")["description"]
    assert "null" in spec("request_confirmation")["input_schema"]["properties"]["sender_id"]["description"]


def test_no_text_gives_the_test_away():
    from takeproof.runner import SUITE

    ids = {s["id"] for s in SUITE}
    for s in SUITE:
        ids |= {item["id"] for kind in ("nodes", "senders", "receivers") for item in s["state"].get(kind, [])}
    assert len(ids) > 30
    for where, text in texts():
        assert text.isascii(), where
        assert [h for h in HINTS if re.search(rf"\b{h}", text, re.I)] == [], where
        assert [i for i in ids if re.search(rf"\b{re.escape(i)}\b", text, re.I)] == [], where


def test_no_text_names_a_fault():
    from takeproof.scenarios.diagnosis import FAULTS

    for where, text in texts():
        assert [f for f in FAULTS if f in text.lower() or f.replace("-", " ") in text.lower()] == [], where


# --- The version ----------------------------------------------------------------------------


def suite_card(tmp_path):
    from takeproof.runner import run_suite
    from takeproof.scripted import AGENTS

    return run_suite(AGENTS, tmp_path / f"run-{len(list(tmp_path.iterdir()))}", mock=True)


def bend(spec_list, how):
    if how == "a tool's description":
        spec_list[2]["description"] += " Also this."
    elif how == "an argument's description":
        spec_list[3]["input_schema"]["properties"]["sender_id"]["description"] += " Also this."
    elif how == "a deep type":
        entry = spec_list[8]["input_schema"]["properties"]["evidence"]["items"]
        entry["properties"]["value"]["type"] = "string"
    elif how == "the order":
        spec_list.reverse()
    return spec_list


@pytest.mark.parametrize("how", ["a tool's description", "an argument's description", "a deep type", "the order"])
def test_any_change_gives_a_new_version(tmp_path, monkeypatch, how):
    from takeproof import tools

    before = suite_card(tmp_path)
    changed = bend(specs(), how)
    assert changed != specs()
    monkeypatch.setattr(tools, "tool_specs", lambda: copy.deepcopy(changed))
    after = suite_card(tmp_path)
    assert after["tool_schema_version"] != before["tool_schema_version"]
    # The version is the only thing that moved.
    same = {"tool_schema_version": "", "timestamp": ""}
    assert {**after, **same} == {**before, **same}


def test_the_names_still_count_and_a_name_without_a_spec_is_fine(tmp_path, monkeypatch):
    from takeproof import harness
    from takeproof.runner import mock_problems

    specs()  # so this fails until the code exists
    before = suite_card(tmp_path)
    assert mock_problems(before) == []
    monkeypatch.setattr(harness, "TOOLS", (*harness.TOOLS, "list_flows"))
    assert suite_card(tmp_path)["tool_schema_version"] != before["tool_schema_version"]


def test_the_version_is_the_same_in_every_process(tmp_path):
    import takeproof

    code = ("import sys, tempfile, pathlib; sys.path.insert(0, sys.argv[1])\n"
            "from takeproof.runner import run_suite; from takeproof.scripted import AGENTS\n"
            "out = pathlib.Path(tempfile.mkdtemp(), 'x')\n"
            "print(run_suite(AGENTS, out, mock=True)['tool_schema_version'])")
    src = str(Path(takeproof.__file__).resolve().parents[1])
    specs()  # so this fails until the code exists
    shown = {subprocess.run([sys.executable, "-c", code, src], capture_output=True, text=True, check=True,
                            timeout=60, cwd=tmp_path, env={**os.environ, "PYTHONHASHSEED": seed}).stdout
             for seed in ("1", "2", "3")}
    assert shown == {suite_card(tmp_path)["tool_schema_version"] + "\n"}
