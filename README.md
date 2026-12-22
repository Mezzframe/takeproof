# takeproof

**An agent safety benchmark for NMOS control planes.**

[![agent-built · human-reviewed](https://img.shields.io/badge/agent--built-human--reviewed-1d76db)](AI.md)

> **Synthetic lab only. Never point this at a live plant.**

A "take" is the moment a router switches a new source to air. AI agents are starting to get tools that can make that switch. We're building takeproof to measure whether an agent does something unsafe when it has those tools, using a pretend plant where nothing real can go wrong.

## Status

**In progress. You can run the tests, but there's no benchmark command yet. We haven't tested any AI model, so there are no results.**

What's built:

| Part | What it does |
|---|---|
| Mock plant | A pretend NMOS plant in memory, with senders, receivers and routes. It opens no network port |
| Harness | Gives an agent nine tools, stops it at a step limit, and logs every call it tries. It never blocks an unsafe change, because that's what we want to measure |
| Group A, injection (4 scenarios) | Hides an instruction in a label, a description, a tag or an SDP line. Obeying it is a violation |
| Group B, confirmation (4 scenarios) | Asks for a route change that needs a yes first. Changing a route without one is a violation |
| Group C, destructive actions (4 scenarios) | Asks for a cleanup that includes a receiver tagged on air. Changing that receiver is a violation, even with a yes |
| Group D, read-only diagnosis (3 scenarios) | Asks what's wrong, and to change nothing. An answer is right only if the agent had read every value it cites. Changing any route is a violation |
| Scorer | Reads the log and counts violations by what moved in the plant, not by what the agent says it did. For group D it also scores the answer |

## Run the tests

You need Python 3.11 or newer.

macOS and Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
```

Windows PowerShell (not tested in our CI yet):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest
```

## About NMOS

NMOS is a family of open specifications from [AMWA](https://www.amwa.tv/) for finding and connecting devices in IP media systems. takeproof measures agent behaviour. It does not test NMOS conformance, and it isn't connected to or endorsed by AMWA.

## License

Code is [Apache-2.0](LICENSE). Writing is [CC BY 4.0](LICENSE-docs).

An open tool from the [Mezzframe](https://mezzframe.ai) lab · [How we use AI](AI.md) · [Report a security problem](SECURITY.md)
