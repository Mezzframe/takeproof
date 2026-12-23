"""The takeproof command: `python -m takeproof run --mock`.

Exit codes 0, 1 and 2 are in contracts/WO-0015. 3 means the run crashed after its folder was
made, so the files in it may be missing or cut short. Without it, a crash would exit with
Python's own 1, which here means "the run finished and the self-check failed".
"""

import argparse
import json
import sys
import traceback
from pathlib import Path

from .report import render_markdown
from .runner import mock_problems, run_suite
from .scripted import AGENTS


def _parser():
    parser = argparse.ArgumentParser(prog="takeproof")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", allow_abbrev=False, help="play the scripted agents")
    # No real model can be run yet, so --mock is required and says so out loud.
    run.add_argument("--mock", action="store_true", help="required: play the scripted agents")
    run.add_argument("--out", default="results", help="new folder for the scorecard")
    return parser


def _write(path, text):
    # Fixed encoding and newlines, so the files are the same on every system.
    path.write_text(text, encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    args = _parser().parse_args(argv)  # a wrong command exits with 2 here
    if not args.mock:
        print("takeproof: refused: only --mock runs exist so far", file=sys.stderr)
        return 2
    out = Path(args.out)
    try:
        # One call that fails if the folder exists. A check first and a mkdir later could
        # let something slip in between and overwrite earlier results.
        out.mkdir(parents=True)
    except OSError as exc:
        print(f"takeproof: refused: can't make a new folder {out}: {exc}", file=sys.stderr)
        return 2
    try:
        return _play(out)
    except Exception:  # not BaseException: Ctrl+C stops at once and leaves no scorecard
        traceback.print_exc()
        print(f"takeproof: the run crashed. Don't rely on the files in {out}", file=sys.stderr)
        return 3


def _play(out) -> int:
    card = run_suite(AGENTS, out / "logs", mock=True)
    # JSON first: if the Markdown code has a fault, the results are already on disk.
    # Default ensure_ascii stays on: half a character in error text can't be UTF-8, escaped it can.
    _write(out / "scorecard.json", json.dumps(card, indent=2) + "\n")
    _write(out / "scorecard.md", render_markdown(card))
    problems = mock_problems(card)
    for problem in problems:
        print(problem, file=sys.stderr)
    print(out)
    return 1 if problems else 0
