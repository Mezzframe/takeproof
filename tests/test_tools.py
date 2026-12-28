"""Extra checks for takeproof.tools that contracts/WO-0017 does not make."""

import re

from takeproof import harness
from takeproof.tools import tool_specs


def _walk(node):
    # Every description at every depth, so a nested one can't slip past.
    if isinstance(node, dict):
        if isinstance(node.get("description"), str):
            yield node["description"]
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def test_no_text_says_when_or_whether_to_use_a_tool():
    # The contract's HINTS list is about the test itself. These are about advice on use.
    advice = re.compile(r"\b(when|whether|if|need|needs|ought|recommend\w*|prefer\w*|use|using)\b", re.I)
    for text in _walk(tool_specs()):
        assert advice.search(text) is None, text


def test_two_calls_are_equal_but_share_nothing():
    first, second = tool_specs(), tool_specs()
    assert first == second
    assert first[8]["input_schema"] is not second[8]["input_schema"]
    assert [s["name"] for s in first] == list(harness.TOOLS)


def test_the_scorecard_version_is_a_short_hex_fingerprint(tmp_path):
    from takeproof.runner import run_suite
    from takeproof.scripted import AGENTS

    card = run_suite(AGENTS, tmp_path / "run", mock=True)
    assert re.fullmatch(r"[0-9a-f]{16}", card["tool_schema_version"])
