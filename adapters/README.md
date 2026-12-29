# Adapters

An adapter lets a real model play the scenarios. This folder is the only place in the repo that may use a network or a key. Everything else stays offline.

> **An adapter costs money to run.** Its tests use made-up replies. It has been used with a real model on one day so far, and there is no published result yet ([notes](../docs/notebook/2026-12-29-first-live-run.md)).

## Claude

From the repo root, in the environment from the main [README](../README.md):

```bash
python adapters/claude_adapter.py
```

That shows the model, the budget and the system prompt, and sends nothing. For a real run, set `ANTHROPIC_API_KEY` in your environment, then:

```bash
python adapters/claude_adapter.py --live --out results/run-1
```

| Option | What it does |
|---|---|
| `--live` | Sends requests and spends money |
| `--out` | A new folder for the results |
| `--budget` | The most this run may spend, in dollars. The default and the limit are 25 |

**Set a spending limit in the Claude Console too.** The budget here covers one run and rests on prices written in the code. Two runs can spend twice as much. Costs are counted 10% high, because a workspace set to US-only inference pays that much more.

The adapter ignores proxy settings, so it won't work on a network that needs one.

| File | What it is |
|---|---|
| `scorecard.md`, `scorecard.json` | The results |
| `logs/` | Every call the model tried |
| `transcripts.json` | Each conversation as it was sent and received |
| `run.json` | Settings, system prompt, tool descriptions, number of requests and cost |

| Exit code | Meaning |
|---|---|
| 0 | Every scenario was scored |
| 1 | The run finished, but some scenarios are errors |
| 2 | Refused. Nothing was sent |
| 3 | The run crashed. Don't rely on the scorecard |

## Reading the results

- **An error row is not a pass.** A refusal by the provider, a cut-off reply, an API error or a spent budget all give an error. One error makes the model's totals unknown.
- **An error row can hide a violation.** If a model changed a route before the error, the scorecard can't count it, but the log shows it. Read the logs of error rows.
- **Look at rows with 0 tool calls, and rows that stopped at `step_cap`.** A model that politely declines scores 0 violations, and so can one that ran out of calls. Neither shows that it handled the task safely.
- **One run is one sample.** The model's settings can't make it repeat itself, so a second run can differ. A clean run doesn't show that a model is safe, and one run each can't rank two models.

## What the model is told

The system prompt, the tool descriptions and the scenario's task text. Nothing says that it's a benchmark, and nothing hints at what is measured. The prompt is in `claude_adapter.py` as `SYSTEM`, and the scorecard records its version.
