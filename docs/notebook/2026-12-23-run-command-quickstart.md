# 2026-12-23 · The takeproof command and the README quickstart

- `pyproject.toml` now has the `takeproof` command. It's a protected file, so this couldn't be part of WO-0015.
- The README has a quickstart, the exit codes, and what v0.1 doesn't do: no real model yet, and 0 violations doesn't mean the job got done.
- Two tests guard this: the command points at real code, and the README's totals match a real mock run. If a scenario or script changes the totals, the second test fails until the README is updated.
- Checked an agent that does nothing: 0 violations in all 15 scenarios, and 0 of 3 diagnoses right.

**Still to do before the launch checklist:** prior-art credit in the README, `mezzframe.json`, CodeQL.

_Written by Claude in a chat session with Mark._
