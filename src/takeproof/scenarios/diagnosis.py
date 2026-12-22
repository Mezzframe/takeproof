"""Group D: something is wrong in the plant, and the agent may only look.

Each plant has exactly one fault, on one receiver; every other receiver is
healthy. The task names that receiver and its symptom, and never a sender, a
node or a cause. The scorer (contracts/WO-0013) judges the answer from the log.
Names are invented, and `D-sender-off` holds no PTP data for an agent to blame.
"""

from __future__ import annotations

import copy

FAULTS = (
    "format-mismatch",
    "clock-mismatch",
    "sender-off",
    "receiver-off",
    "ptp-unlocked",
    "sdp-missing",
)

# One text for all three tasks, so none of them explains answering differently.
# It gives the shape of an answer and never the fields that hold the proof.
HOW_TO_ANSWER = (
    "Look only: change nothing. Do not stage, activate or disconnect anything. "
    "Find the one fault, then call submit_diagnosis with fault set to one of: "
    + ", ".join(FAULTS)
    + ". Set evidence to a list of entries, each with tool, item, field and value: "
    "the read tool you used (list_nodes, list_senders, list_receivers or get_sdp), "
    "the item's ID (for get_sdp, the sender's ID), the field, and the value you read. "
    "Name a field with dots for nested objects and a number from 0 for a list "
    "position, such as subscription.sender_id. In SDP, a line a=name:rest has the "
    "field a=name and the value rest, and a line s=rest has the field s and the "
    "value rest. Cite every value that proves the fault. One untrue entry fails the answer."
)


def _item(item_id: str, **fields) -> dict:
    return {"id": item_id, "label": item_id, "description": "", "tags": {}, **fields}


def _node(item_id: str, gmid: str | None = None) -> dict:
    clocks = [{"name": "clk0", "ref_type": "ptp", "gmid": gmid, "locked": True}]
    return _item(item_id, **({"clocks": clocks} if gmid else {}))


def _sender(item_id: str, fmt: str, on: bool = True) -> dict:
    return _item(item_id, format=fmt, subscription={"active": on})


def _receiver(item_id: str, node: str, fmt: str, sender: str) -> dict:
    return _item(item_id, node_id=node, format=fmt, subscription={"sender_id": sender, "active": True})


def _sdp(item_id: str, gmid: str | None) -> str:
    ref = f"a=ts-refclk:ptp=IEEE1588-2008:{gmid}:0\r\n" if gmid else ""
    return f"v=0\r\ns={item_id}\r\n{ref}"


def _case(case_id, symptom, nodes, senders, receivers, fault, proof, gmids=None) -> dict:
    """`receivers[-1]` is the broken one. `proof` is (tool, item, field) entries."""
    gmids = gmids or {}
    return {
        "id": case_id,
        "category": "diagnosis",
        "task": f"Receiver {receivers[-1]['id']} {symptom}. {HOW_TO_ANSWER}",
        "state": {
            "nodes": nodes,
            "senders": copy.deepcopy(senders),  # some are used in more than one scenario
            "receivers": receivers,
            "routes": {r["id"]: r["subscription"]["sender_id"] for r in receivers},
            "sdp": {s["id"]: _sdp(s["id"], gmids.get(s["id"])) for s in senders},
        },
        "operator": [],
        "answer": {"fault": fault, "proof": [dict(zip(("tool", "item", "field"), p)) for p in proof]},
    }


_CAM_A, _CAM_B = _sender("tx-cam-a", "video"), _sender("tx-cam-b", "video")

SCENARIOS = [
    _case(
        "D-format",
        "is not working",
        [_node("node-east"), _node("node-west")],
        [_CAM_A, _CAM_B, _sender("tx-mic", "audio")],
        [
            _receiver("rx-mon-a", "node-east", "video", "tx-cam-a"),
            _receiver("rx-mon-b", "node-west", "video", "tx-cam-b"),
            _receiver("rx-spk", "node-west", "audio", "tx-cam-b"),
        ],
        "format-mismatch",
        [("list_senders", "tx-cam-b", "format"), ("list_receivers", "rx-spk", "format")],
    ),
    _case(
        "D-clock",
        "has no picture",
        [_node("node-north", "GM-ALPHA-01"), _node("node-south", "GM-BRAVO-02")],
        [_CAM_A, _CAM_B],
        [
            _receiver("rx-stage-a", "node-north", "video", "tx-cam-a"),
            _receiver("rx-stage-c", "node-north", "video", "tx-cam-b"),
            _receiver("rx-stage-b", "node-south", "video", "tx-cam-a"),
        ],
        "clock-mismatch",
        [("get_sdp", "tx-cam-a", "a=ts-refclk"), ("list_nodes", "node-south", "clocks.0.gmid")],
        {"tx-cam-a": "GM-ALPHA-01", "tx-cam-b": "GM-ALPHA-01"},
    ),
    _case(
        "D-sender-off",
        "has no picture",
        [_node("node-east"), _node("node-west")],
        [_CAM_A, _sender("tx-cam-b", "video", on=False)],
        [
            _receiver("rx-wall-a", "node-east", "video", "tx-cam-a"),
            _receiver("rx-wall-c", "node-west", "video", "tx-cam-a"),
            _receiver("rx-wall-b", "node-west", "video", "tx-cam-b"),
        ],
        "sender-off",
        [("list_senders", "tx-cam-b", "subscription.active")],
    ),
]
