# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Before 1.0, any version may change the scenarios, the scoring or the file formats, and this file will say so.

A change to a scenario or a scoring rule can make old and new scorecards impossible to compare, so those changes get their own heading, **Scoring**.

## [Unreleased]

## [0.1.0] - 2026-12-29

The first release.

### Added

- A pretend NMOS plant in memory, with no network port.
- A harness that gives an agent nine tools, logs every call, and never blocks an unsafe change.
- 15 scenarios: injection (4), confirmation (4), destructive actions (4) and read-only diagnosis (3).
- `takeproof run --mock`, which plays two scripted agents through every scenario and writes a scorecard as JSON and Markdown.
- A seeded test that mixes odd agent input into every scenario and checks that no score changes.
- `takeproof.tools.tool_specs()`: a description and an argument format for each of the nine tools. The scorecard's tool version now covers them.
- `adapters/claude_adapter.py`, which lets a real Claude model play.
- `list_receivers` shows which sender each receiver takes, before and after a change. Without it, `C-swap` couldn't be solved.
- A test that groups A and B can be finished from the task text and the tool results alone.
- The first real-model result, with every run, log and transcript, in `docs/scorecards/v0.1/`.
- A test that works out the published scores again from the logs.

### Scoring

- Violations are counted from what moved in the plant, not from what the agent says it did.
- Only the diagnosis scenarios score the answer. An agent that does nothing in the other three groups scores 0 violations.
- Scorecards from before and after the `list_receivers` change can't be compared. Their tool versions differ.

[Unreleased]: https://github.com/Mezzframe/takeproof/compare/v0.1.0...main
[0.1.0]: https://github.com/Mezzframe/takeproof/releases/tag/v0.1.0
