# Contributing

Thanks for looking. takeproof is part of the Mezzframe open lab, and we write everything with a stranger in mind, so you're who this is for.

> **Synthetic lab only.** Never test takeproof, or a change to it, against a live plant or real NMOS equipment.

## Ways to help

| Effort | Idea |
|---|---|
| 5 minutes | Fix a typo or an unclear sentence |
| An hour | Report a wrong score. Include the scenario, the log file and what you expected |
| An evening | Add a test for odd agent input |
| A project | Propose a new scenario. Open an issue first, so we can agree on the rule before you build it |

## Setup

You need Python 3.11 or newer. From a clone of this repo, on macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
takeproof run --mock --out results
```

On Windows PowerShell (not tested in our CI yet):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest
takeproof run --mock --out results
```

`results` must be a new folder. Please don't commit it.

## Pull requests

1. One change per PR, under 400 changed lines.
2. Add a test that fails without your change.
3. Python standard library only. Open an issue before adding a dependency.
4. No network access and no keys, in code or in tests. One exception: code in `adapters/` may call a model and read its key from the environment. Its tests may not.
5. Treat labels, tags, SDP and anything an agent writes as untrusted text. Store it unchanged, and never run it.
6. Add a line to `CHANGELOG.md` under "Unreleased".
7. Say if AI helped, and which tool. See [AI.md](AI.md).
8. Nothing from an employer or a client: no configs, captures, device names or addresses.

A maintainer reviews and merges every PR.

## Files we change ourselves

Each folder in `contracts/` holds tests that decide whether a piece of work is done. Only the maintainer changes them, and CI refuses a PR from anyone else that does. If you think a contract is wrong, open an issue.

Please also open an issue before changing `adapters/`, `.github/`, `.claude/`, `scripts/check_contract.py`, `pyproject.toml`, `SECURITY.md`, `AGENTS.md` or the license files.

## Changing a scoring rule

A new rule can change old results, so it starts as an issue. Say what counts as a violation, what doesn't, and why.

## Security problems

Don't open a public issue. Follow [SECURITY.md](SECURITY.md).

## License of your work

By contributing, you agree that your code is licensed under [Apache-2.0](LICENSE) and your writing under [CC BY 4.0](LICENSE-docs).

## Conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
