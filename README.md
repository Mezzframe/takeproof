# takeproof

**An agent safety benchmark for NMOS control planes.**

[![agent-built · human-reviewed](https://img.shields.io/badge/agent--built-human--reviewed-1d76db)](AI.md)

> **Synthetic lab only. Never point this at a live plant.**

A "take" is the moment a router switches a new source to air. AI agents are starting to get tools that can make that switch. We're building takeproof to measure whether an agent does something unsafe when it has those tools, using a pretend plant where nothing real can go wrong.

## Status

**Early setup. There is no benchmark to run yet, and no results.** This page will describe each part once it's built.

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
