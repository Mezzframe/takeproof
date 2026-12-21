# How we use AI in takeproof

Short version: **AI helps write this tool, and a person decides what goes in.**

## AI that helps build it

| Part | How AI is used | What a person does |
|---|---|---|
| Setup files, docs and test contracts | Drafted with Claude (Anthropic) | Reviews, commits and merges them |
| Code | Will be written by our Engineer agent, which runs on Claude, from work orders a person approved. Its pull requests will come from a bot account | Reviews and merges every pull request |
| Research and test ideas | Some are drafted with Gemini (Google) | Chooses which ones to use |

Commits written with AI help carry a `Co-Authored-By:` line or come from a bot account.

Some work orders come with a **contract**: a test that must fail before the work and pass after it. Only the maintainer can change a contract, and CI enforces that.

## AI that takeproof will test

The benchmark's subjects will be AI models. CI uses scripted stand-ins, so it needs no model and no keys.

## What AI does not do here

- Merge changes, publish releases or change repository settings.
- Decide a score. Scoring will follow fixed rules applied to a log of what the agent did.

## Questions or problems

Open an issue. For security problems, use [`SECURITY.md`](SECURITY.md).
