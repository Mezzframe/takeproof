# 2026-12-23 · A /verify skill for Claude Code sessions

- `.claude/skills/verify/SKILL.md` tells a Claude Code session how to prove a change before a PR: the tests, every contract, the real command with its exit codes, then one attempt to break the change.
- **You type `/verify`.** Claude can't start it by itself for now (`disable-model-invocation`), and its description stays out of other sessions.
- **It doesn't replace CI.** CI still decides. The report is written by the session that made the change, so read it as a claim you can rerun.
- **It isn't for the Engineer agent,** which has no shell.
- `CODEOWNERS` now names `.claude/` and `REVIEW.md`. `REVIEW.md` doesn't exist yet. This marks who owns them. Nothing here requires an owner's approval to merge.
- **Limit:** a bug that no test, contract or step 5 attempt touches still ends as "Verified: yes". It means these checks passed, not that the change is right.
- A second model reviewed the skill. From that: a contract may only be excused with proof from `main`, and the whitespace check no longer touches your staging area.

_Written by Claude in a chat session with Mark._
