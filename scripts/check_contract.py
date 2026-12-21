#!/usr/bin/env python3
"""Run a work-order contract and check that it fails, or passes, for the right reason.

    python scripts/check_contract.py contracts/WO-0007 --expect fail
    python scripts/check_contract.py contracts/WO-0007 --expect pass

Why not just look at pytest's exit code? A contract that's skipped, empty or broken
isn't a real result. So this counts tests, and any skip or setup error is a problem.

It ignores the repo's conftest.py and pytest settings, because a PR could use either
one to skip the contract. Needs pytest; everything else is standard library.
"""

import argparse
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def run_contract(contract: Path, src: Path) -> tuple[int, dict[str, int]]:
    """Run pytest on the contract against the code in src. Return exit code and counts."""
    if not list(contract.glob("test_*.py")):
        raise SystemExit(f"No test_*.py files in {contract}")
    with tempfile.TemporaryDirectory() as tmp:
        report, settings = Path(tmp, "report.xml"), Path(tmp, "pytest.ini")
        settings.write_text("[pytest]\n", encoding="utf-8")
        command = [
            sys.executable, "-m", "pytest", str(contract.resolve()),
            "-c", str(settings), "--noconftest", "-p", "no:cacheprovider",
            "-q", "--tb=line", f"--junitxml={report}",
            # pytest adds src itself, once it's running. With PYTHONPATH, a file such as
            # src/pytest.py would load instead of the real pytest and could fake a pass.
            "-o", f"pythonpath={src.resolve()}",
        ]  # fmt: skip
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        for name in ("PYTEST_ADDOPTS", "PYTHONPATH"):
            env.pop(name, None)
        code = subprocess.run(command, env=env, cwd=tmp).returncode
        counts = dict.fromkeys(("tests", "failures", "errors", "skipped"), 0)
        if report.exists():
            for suite in ET.parse(report).getroot().iter("testsuite"):
                for key in counts:
                    counts[key] += int(suite.get(key, 0))
        return code, counts


def problem(expect: str, code: int, counts: dict[str, int]) -> str | None:
    """Return why the result isn't what we expected, or None if it is."""
    if counts["tests"] == 0:
        return "no tests ran"
    if counts["errors"] or counts["skipped"]:
        return "the contract has errors or skipped tests, so its result can't be trusted"
    if expect == "fail" and not (code == 1 and counts["failures"]):
        return "it already passes, so it proves nothing about the new code"
    if expect == "pass" and (code != 0 or counts["failures"]):
        return "the code doesn't meet the contract yet"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("contract", type=Path, help="folder, e.g. contracts/WO-0007")
    parser.add_argument("--src", type=Path, default=Path("src"), help="code to test (default: src)")
    parser.add_argument("--expect", choices=("fail", "pass"), required=True)
    args = parser.parse_args()

    code, counts = run_contract(args.contract, args.src)
    summary = ", ".join(f"{value} {key}" for key, value in counts.items())
    why = problem(args.expect, code, counts)
    if why:
        print(f"NOT OK: expected {args.expect}, but {why} ({summary})")
        return 1
    print(f"OK: {args.contract.name}: {args.expect}, as expected ({summary})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
