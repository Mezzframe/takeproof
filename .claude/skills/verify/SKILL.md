---
name: verify
description: Prove that a takeproof change works before opening a PR. Runs the tests, every contract and the real command, then reports exit codes.
disable-model-invocation: true
---

# Verify a takeproof change

**Done when** there is a table of results from commands you ran in this session, on the change as it is now. If a check fails or can't run, the verdict is NOT VERIFIED. The one exception is a contract this PR doesn't build, once you've proved it isn't built yet (step 2).

Work from the repo root, in an environment made with `python -m pip install -e ".[dev]"`. Don't pipe a check into another command: the pipe can hide its exit code.

## 1. Tests

```bash
python -m pytest; echo "exit $?"
```

## 2. Contracts

```bash
for c in contracts/WO-*/; do python scripts/check_contract.py "$c" --expect pass; echo "$c exit $?"; done
```

At least one contract must run. "No matches found" is a failure, not a pass.

A contract whose work order isn't built yet fails here. To claim that, prove it: run it against `main`'s code and put the last line in the report. If it doesn't say `OK: ... fail, as expected`, the failure is yours.

Never excuse the contract of a work order this PR builds, even in part. It fails on `main` too, so the proof can't tell unbuilt code from your bug.

```bash
wo=WO-NNNN # the failing contract
git fetch origin main; base=$(mktemp -d); git archive -o "$base/main.tar" origin/main src; tar -xf "$base/main.tar" -C "$base"
python scripts/check_contract.py "contracts/$wo" --src "$base/src" --expect fail; echo "exit $? (want 0)"
```

## 3. The real command

```bash
out=$(mktemp -d)
takeproof run --mock --out "$out/run"; echo "exit $? (want 0)"
test -s "$out/run/scorecard.json" && test -s "$out/run/scorecard.md"; echo "exit $? (want 0: both files written)"
cp -R "$out/run" "$out/before"
takeproof run --mock --out "$out/run"; echo "exit $? (want 2: the folder exists)"
diff -r "$out/before" "$out/run"; echo "exit $? (want 0: earlier results untouched)"
takeproof run --out "$out/none"; echo "exit $? (want 2: no --mock)"
test ! -e "$out/none"; echo "exit $? (want 0: no folder made)"
```

Exit codes 1 (the self-check failed) and 3 (the run crashed) need a planted fault, so a normal run can't show them. `tests/test_cli.py` covers both. Say that, and don't claim you saw them.

## 4. The change itself

```bash
git status --short # a stray file? deal with it first
git fetch origin main; echo "exit $? (want 0)"
# A copy of the index, so new files are checked and your staging area stays as it is.
tmp=$(mktemp -d); cp "$(git rev-parse --git-path index)" "$tmp/index"
GIT_INDEX_FILE="$tmp/index" git add --intent-to-add .
GIT_INDEX_FILE="$tmp/index" git diff --check origin/main; echo "exit $? (want 0)"
GIT_INDEX_FILE="$tmp/index" git diff --stat origin/main
```

- 400 changed lines or fewer.
- Name every changed file that `AGENTS.md` lists under "Never change". Those need Mark.
- No new dependency, network access or key.

## 5. Try to break it

Try at least one input the tests don't cover, aimed at what changed: text from an agent, a damaged log, a missing field, a failure halfway. Say what you tried and what happened.

## Rules

- Never edit `contracts/`, and never weaken or skip a test to get a pass.
- Fix what you find, then run every check again. Results from before the fix don't count.

## Report

Put this in the PR:

```
Verified: yes | NOT VERIFIED
Commit: <sha>, plus any uncommitted changes
| Check | Command | Exit code | Result |
Tried to break it with: <input> -> <what happened>
Excused contracts: <name, plus its last line against main, or none>
Not checked: <list, or none>
```
