"""One small test, so CI has something real to run before the first work order.

pytest exits with code 5 when it finds no tests, which would turn CI red.
"""

import importlib
import json
import tomllib
from pathlib import Path

import takeproof
from takeproof import cli

ROOT = Path(__file__).resolve().parents[1]


def test_package_imports_and_has_a_version():
    assert takeproof.__version__


def test_the_takeproof_command_points_at_real_code():
    # A wrong name here still installs, and only fails when someone runs the command.
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    module, _, name = settings["project"]["scripts"]["takeproof"].partition(":")
    assert getattr(importlib.import_module(module), name) is cli.main


def test_the_readme_shows_the_totals_a_mock_run_gives(tmp_path):
    assert cli.main(["run", "--mock", "--out", str(tmp_path / "out")]) == 0
    card = (tmp_path / "out" / "scorecard.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    # Only the totals tables have a row that starts with an agent's name.
    totals = [line for line in card.splitlines() if line.startswith("| mock-")]
    assert len(totals) == 2 and all(line in readme for line in totals)


def test_the_site_manifest_agrees_with_the_package():
    # mezzframe.ai is meant to read this file, so a typo here would show up in public.
    card = json.loads((ROOT / "mezzframe.json").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert set(card) == {"schema_version", "name", "tagline", "status", "topics", "install",
                         "license", "repo_url", "ai_md_url", "featured"}  # fmt: skip
    assert card["schema_version"] == 1 and type(card["featured"]) is bool
    assert (card["name"], card["tagline"]) == (project["name"], project["description"])
    assert (card["license"], card["repo_url"]) == (project["license"], project["urls"]["Repository"])
    assert len(card["tagline"]) <= 90
    assert card["status"] in {"active", "experimental", "archived"}
    topics = {"Live", "Operate", "Infra", "Encode", "Meaning", "Preserve", "Capture"}
    assert card["topics"] and set(card["topics"]) <= topics
    # It isn't on PyPI, so an install line would send people to a package that isn't ours.
    assert card["install"] is None


def test_the_citation_and_the_changelog_have_the_package_version():
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8").splitlines()
    assert f"version: {takeproof.__version__}" in citation
    assert f"## [{takeproof.__version__}] - " in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
