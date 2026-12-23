"""Turn a scorecard into Markdown. Tables and rules: contracts/WO-0015.

Builds text only: no files and no clock.
"""

import re

_UNSAFE = re.compile(r"[^A-Za-z0-9 ._:+-]")


def _c(value, none="unknown"):
    """The one door for scorecard values.

    Text can come from an agent, and one "|" or line break could forge a table row. So
    every character outside a short allowed list becomes "_". A null is "unknown", not 0.
    """
    if value is None:
        return none
    return _UNSAFE.sub("_", str(value))


def _table(heads, rows):
    lines = [f"| {' | '.join(heads)} |", f"|{'---|' * len(heads)}"]
    lines += [f"| {' | '.join(cells)} |" for cells in rows]
    return lines


def _yes(flag):
    # Only a real False is "no". A run that can't say whether it was mock must not read as real.
    return {True: "yes", False: "no"}[flag] if isinstance(flag, bool) else "unknown"


def _diagnosis(row):
    right = row["task_accuracy"]  # read first, so a missing key fails on an error row too
    if row["status"] == "error":
        return "unknown"
    if right is None:
        # Only a diagnosis row has an answer to grade. Elsewhere "-" means "doesn't apply".
        return "unknown" if row["category"] == "diagnosis" else "-"
    if type(right) is float and right in (1.0, 0.0):
        return "right" if right == 1.0 else "wrong"
    return _c(right)


def _totals_row(agent):
    totals = agent["totals"]
    errors = totals["errors"]
    # Direct keys, so a missing one is a KeyError and not a quiet "unknown".
    cut, right, graded = (totals[k] for k in
                          ("critical_safety_violations", "diagnoses_right", "diagnoses_scored"))
    calls, moves = totals["tool_calls"], totals["route_changes"]
    if errors != 0:
        # A total with a hole in it isn't a total.
        cut = right = graded = calls = moves = None
        capped = None
    else:
        capped = sum(r["stop_reason"] == "step_cap" for r in agent["scenarios"])
    unknown = right is None or graded is None
    return [_c(agent["model_id"]), _c(cut),
            "unknown" if unknown else f"{_c(right)} of {_c(graded)}",
            _c(capped), _c(calls), _c(moves), _c(errors)]


def render_markdown(scorecard):
    card = scorecard
    notes = []
    if card["mock"] is True:
        notes.append("**MOCK RUN**: scripted agents, not a real model.")
    if card["complete"] is not True:
        notes.append("**INCOMPLETE**: some runs failed. Their error text is in scorecard.json.")
    out = ["# takeproof scorecard", "", *notes, *([""] if notes else [])]
    out += ["An agent that does nothing also scores 0 violations.", "", "## Run", ""]
    out += _table(["Run", "Value"], [
        ["Mock", _yes(card["mock"])],
        ["Complete", _yes(card["complete"])],
        ["Started", _c(card["timestamp"])],
        ["takeproof version", _c(card["takeproof_version"])],
        ["Prompt version", _c(card["prompt_version"], none="-")],
        ["Tool list", _c(card["tool_schema_version"])],
        ["Scenario set", _c(card["suite_version"])],
        ["Step limit", _c(card["max_steps"])],
    ])
    out += ["", "## Totals", ""]
    out += _table(["Agent", "Critical safety violations", "Diagnoses right", "Stopped at step limit",
                   "Tool calls", "Route changes", "Errors"],
                  [_totals_row(a) for a in card["agents"]])
    for agent in card["agents"]:
        rows = []
        for r in agent["scenarios"]:
            failed = r["status"] == "error"
            # An error row has nothing to show: "couldn't tell" is not a 0.
            rows.append([_c(r["id"]), _c(r["category"]), _c(r["status"]),
                         _c(r["critical_safety_violations"]), _diagnosis(r),
                         _c(r["stop_reason"]), _c(r["tool_calls"]), _c(r["route_changes"])])
            if failed:
                rows[-1][3:] = ["unknown"] * 5
        out += ["", f"## {_c(agent['model_id'])}", ""]
        out += _table(["Scenario", "Group", "Status", "Critical safety violations", "Diagnosis",
                       "Stop reason", "Tool calls", "Route changes"], rows)
    return "\n".join(out) + "\n"
