---
name: verify
description: Prove that a takeproof change works before opening a PR. Runs the tests, every contract and the real command, then reports exit codes.
disable-model-invocation: true
---

# Verify a takeproof change

**Done when** there is a table of results from commands you ran in this session, on the change as it is now. If a check fails or can't run, the verdict is NOT VERIFIED.

Work from the repo root, in an environment made with `python -m pip install -e ".[dev]"`. Don't pipe a check into another command: the pipe can hide its exit code.

## 1. Tests

```bash
python -m pytest; echo "exit $?"
```

## 2. Contracts

```bash
for c in contracts/WO-*/; do python scripts/check_contract.py "$c" --expect pass; echo "$c exit $?"; done
```

A contract whose work order isn't built yet fails here. Name it, and check that it fails on `main` too. Any other failure is a real one.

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
git fetch origin main; echo "exit $?"
git add --intent-to-add .; git diff --check origin/main; echo "exit $? (want 0)"
git diff --stat origin/main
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
Not checked: <list, or none>
```
