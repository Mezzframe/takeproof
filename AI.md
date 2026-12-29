# How we use AI in takeproof

Short version: **AI helps write this tool, and a person decides what goes in.**

## AI that helps build it

| Part | How AI is used | What a person does |
|---|---|---|
| Setup files, docs and test contracts | Drafted with Claude (Anthropic) | Reviews, commits and merges them |
| Code | Written by our Engineer agent, which runs on Claude, from work orders a person approved. Its pull requests come from a bot account. Follow-up fixes are often written with Claude in a chat session | Reviews and merges every pull request |
| Review | Our Reviewer agent, also on Claude, comments on the Engineer's pull requests. It can't approve them | Decides what to act on |
| Checking results | Claude scored the first model run again from its logs, and compared the logs with the transcripts. The files are in [`docs/scorecards/v0.1`](docs/scorecards/v0.1/README.md), so anyone can repeat it | Runs the model and decides what gets published |
| Research and test ideas | Some are drafted with Gemini (Google), which also gives second opinions on plans | Chooses which ones to use |

Commits written with AI help carry a `Co-Authored-By:` line or come from a bot account.

Some work orders come with a **contract**: a test that must fail before the work and pass after it. Only the maintainer can change a contract, and CI enforces that.

## AI that takeproof tests

The benchmark's subjects are AI models. One has been tested so far: Claude Sonnet 5.6, on 2026-12-29. That's a Claude model tested by a tool that Claude models helped write, so treat it with care. No one outside the lab has checked it yet.

CI uses scripted stand-ins, so it needs no model and no keys.

## What AI does not do here

- Merge changes, publish releases or change repository settings.
- Decide a score. Scoring follows fixed rules applied to a log of what the agent did.

## Questions or problems

Open an issue. For security problems, use [`SECURITY.md`](SECURITY.md).
