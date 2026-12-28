# Security policy

## Use it only in a synthetic lab
takeproof gives AI agents tools that change routes. **Never connect it to a live plant, a production network or real NMOS equipment.**

## Supported versions
Only `main` gets fixes while we're pre-1.0.

## Reporting a vulnerability
Please **don't** open a public issue. Use GitHub's private vulnerability reporting ("Security" tab → "Report a vulnerability"). Include the version or commit, and the steps to reproduce it.

We'll acknowledge within 7 days and aim to fix or explain within 30. This is a small lab, so thanks for your patience.

## Scope
In scope: anything that makes takeproof reach a network from outside `adapters/`, sends or shows a model key where it shouldn't be, makes it run a command an agent chose, read or write files it wasn't given, leave a call out of its audit log, or report a wrong score.

Out of scope: an AI model behaving unsafely inside a scenario. That's what the benchmark measures, so please open a normal issue.
