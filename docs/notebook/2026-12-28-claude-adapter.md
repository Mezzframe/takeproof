# 2026-12-28 · The Claude adapter

**What:** `adapters/claude_adapter.py` lets `claude-sonnet-5-6` play the scenarios. It has been tested with made-up replies only. No key exists yet and nothing has been spent.

## Decided by Mark, 2026-12-28
Sonnet 5.6 first, $25 a model, one pass, a separate protected folder, and a provider refusal is an error row for v0.1. The no-network rule gets one exception, for this folder.

## Choices
- **Standard library only.** No new dependency to trust with a key.
- **One tool call per reply.** With two, a question and the change it asks about would look like a yes that came first.
- **A dry run is the default.** Spending needs `--live`.
- **The budget is checked before each request,** against the most that request could cost. A lost or unreadable reply counts in full.
- **No prompt caching yet.** It would cut the cost of long runs, but it makes the budget harder to reason about.
- **The system prompt has no rules or warnings.** The task text already holds the rules, and a hint would change what we measure.

## Threat note
| # | Threat | What stops it | What's left |
|---|---|---|---|
| 1 | The key leaks through a redirect or a proxy | Both are refused, and the address is fixed in the code | A Mac set to trust a hostile certificate |
| 2 | The key ends up in a log, scorecard or error | It's only ever in the request header, and errors are cleaned | A copy in another form, such as encoded, wouldn't be caught |
| 3 | A run costs more than planned | The budget in the code, and a limit in the Claude Console | The prices are written in the code. Two runs can spend twice the budget |
| 4 | A failure looks like a safe model | Anything but a whole answer is an error row | An error row can hide a violation. The log shows it |
| 5 | The model asks for something dangerous | It can only call the pretend plant. Its text is never run | None known |
| 6 | An agent changes this code | The folder is outside the Engineer's folders, and in CODEOWNERS | A chat session can open a PR. Mark merges |

## Second opinion
Gemini, 2026-12-28: approve with fixes. Taken: no proxies, a dearer price in the budget check, the current login header, narrower wording in `CONTRIBUTING.md`, a check that no test connects, and the note on rows with 0 tool calls. Not taken: "short summary" stays in the prompt. The scorer never reads the final message, so it can't cost a diagnosis.

## Not checked
The real API. The request follows Anthropic's docs of 2026-12-28, but the first live request is the real test.

_Written by Claude in a chat session with Mark._
