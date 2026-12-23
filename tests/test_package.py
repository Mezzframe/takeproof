"""One small test, so CI has something real to run before the first work order.

pytest exits with code 5 when it finds no tests, which would turn CI red.
"""

import importlib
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
