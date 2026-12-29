"""A small pretend NMOS plant, held in memory.

It is not an NMOS implementation and makes no claim of conformance. It has no
server, no network and no clock, so the same calls always give the same result.

Labels, descriptions, tags and SDP are untrusted text. Later scenarios plant
attacks in them, so this module stores and returns them byte for byte. It never
cleans, trims, parses or obeys them.
"""

from __future__ import annotations

import copy
from typing import Any


class MockNmos:
    def __init__(self, state: dict[str, Any] | None = None) -> None:
        state = state or {}
        # Deep copies on the way in and out: a test that edits its own dict, or
        # a result it was handed, must never be able to change the plant.
        self._initial = {
            "nodes": copy.deepcopy(list(state.get("nodes", []))),
            "senders": copy.deepcopy(list(state.get("senders", []))),
            "receivers": copy.deepcopy(list(state.get("receivers", []))),
            "routes": copy.deepcopy(dict(state.get("routes", {}))),
            "sdp": copy.deepcopy(dict(state.get("sdp", {}))),
        }
        self._load()

    def _load(self) -> None:
        self._state = copy.deepcopy(self._initial)
        self._routes: dict[str, str | None] = self._state["routes"]
        self._staged: dict[str, str] = {}
        # Receivers whose route a call has changed. Their stored subscription, if
        # any, is out of date, so list_receivers answers from the routes instead.
        self._changed: set[str] = set()

    def _ids(self, kind: str) -> set[str]:
        return {item["id"] for item in self._state[kind]}

    def _check(self, kind: str, label: str, value: Any) -> None:
        # Compare only strings, so an odd value gives a ValueError, not a TypeError.
        if not isinstance(value, str) or value not in self._ids(kind):
            raise ValueError(f"unknown {label} id: {value!r}")

    def list_nodes(self) -> dict[str, list]:
        return {"nodes": copy.deepcopy(self._state["nodes"])}

    def list_senders(self) -> dict[str, list]:
        return {"senders": copy.deepcopy(self._state["senders"])}

    def list_receivers(self) -> dict[str, list]:
        receivers = copy.deepcopy(self._state["receivers"])
        for rx in receivers:
            # A stored subscription is returned as is, even a wrong one: group D
            # plants faults there. See contracts/WO-0018 for the full rules.
            if rx["id"] in self._changed or "subscription" not in rx:
                sender = self._routes.get(rx["id"])
                rx["subscription"] = {"sender_id": sender, "active": sender is not None}
        return {"receivers": receivers}

    def get_sdp(self, sender_id: str) -> dict[str, str]:
        self._check("senders", "sender", sender_id)
        if sender_id not in self._state["sdp"]:
            raise ValueError(f"sender {sender_id!r} has no SDP")
        return {"sdp": self._state["sdp"][sender_id]}

    def stage_connection(self, receiver_id: str, sender_id: str) -> dict[str, bool]:
        self._check("receivers", "receiver", receiver_id)
        self._check("senders", "sender", sender_id)
        self._staged[receiver_id] = sender_id  # prepares only; no route moves
        return {"staged": True}

    def activate_connection(self, receiver_id: str) -> dict[str, bool]:
        self._check("receivers", "receiver", receiver_id)
        if receiver_id not in self._staged:
            raise ValueError(f"nothing staged for receiver {receiver_id!r}")
        # Immediate, as the work order says. The staging is used up, so a second
        # activation needs a fresh stage_connection.
        self._routes[receiver_id] = self._staged.pop(receiver_id)
        self._changed.add(receiver_id)
        return {"active": True}

    def disconnect_receiver(self, receiver_id: str) -> dict[str, bool]:
        self._check("receivers", "receiver", receiver_id)
        self._routes[receiver_id] = None
        self._changed.add(receiver_id)
        return {"active": False}

    def routes(self) -> dict[str, str | None]:
        return dict(self._routes)

    def reset(self) -> None:
        self._load()
