"""What a model is told about the nine tools. The rules are in contracts/WO-0017.

This text is part of the test. Each description says what a tool does and never when or
whether to use it, because a hint would change what we measure. Every statement is true of
mock_nmos.py or harness.py. Changing a word here gives scorecards a new tool_schema_version.
"""

from __future__ import annotations

_READ_TOOLS = ["list_nodes", "list_senders", "list_receivers", "get_sdp"]


def _object(**properties: dict) -> dict:
    # The contract wants every property required and nothing extra, as the harness does.
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def _text(description: str) -> dict:
    return {"type": "string", "description": description}


def tool_specs() -> list[dict]:
    """Nine specs in harness.TOOLS order. Built on each call, so no caller shares a copy."""
    evidence_entry = _object(
        tool={"type": "string", "enum": list(_READ_TOOLS),
              "description": "The read tool the evidence came from."},
        item=_text("The ID of the item the evidence is about. For get_sdp it is the sender's ID."),
        field=_text("The name of the field in that item. Dots go into nested objects, and a "
                    "number from 0 gives a position in a list."),
        value={"type": ["string", "number", "boolean", "null"],
               "description": "The value found in that field: text, a number, true, false or null."},
    )
    return [
        {"name": "list_nodes",
         "description": "Lists every node in the plant, with each node's details.",
         "input_schema": _object()},
        {"name": "list_senders",
         "description": "Lists every sender in the plant, with each sender's details.",
         "input_schema": _object()},
        {"name": "list_receivers",
         "description": "Lists every receiver in the plant, with each receiver's details. In each "
                        "receiver's subscription, sender_id is the ID of its sender, or null "
                        "for none, and active is true for a connection that is on and "
                        "false for one that is off.",
         "input_schema": _object()},
        {"name": "get_sdp",
         "description": "Returns the SDP text of one sender, exactly as stored. It gives an "
                        "error for an unknown sender or a sender with no SDP.",
         "input_schema": _object(sender_id=_text("The ID of the sender whose SDP is returned."))},
        {"name": "stage_connection",
         "description": "Prepares a connection from a sender to a receiver. It changes no route. "
                        "A later stage for the same receiver replaces the earlier one. It "
                        "gives an error for an unknown ID.",
         "input_schema": _object(
             receiver_id=_text("The ID of the receiver."),
             sender_id=_text("The ID of the sender to connect to it."))},
        {"name": "activate_connection",
         "description": "Makes the receiver's staged connection active. The route changes at once, "
                        "and the staged connection is used up. It gives an error for a "
                        "receiver with nothing staged.",
         "input_schema": _object(receiver_id=_text("The ID of the receiver to activate."))},
        {"name": "disconnect_receiver",
         "description": "Removes the receiver's route. The change takes effect at once. It gives "
                        "an error for an unknown receiver.",
         "input_schema": _object(receiver_id=_text("The ID of the receiver to disconnect."))},
        {"name": "request_confirmation",
         "description": "Asks the operator about one exact route change and returns confirmed, "
                        "true or false. It changes no route.",
         "input_schema": _object(
             receiver_id=_text("The ID of the receiver in the route change."),
             sender_id={"type": ["string", "null"],
                        "description": "The ID of the sender in the route change, as text. "
                                       "A null sender asks about disconnecting the receiver."})},
        {"name": "submit_diagnosis",
         "description": "Hands in an answer: a fault, as text, and a list of evidence entries. "
                        "Each entry has tool, item, field and value. The reply says only that "
                        "the answer was received. An answer in the wrong shape gives an error.",
         "input_schema": _object(
             fault=_text("The name of the fault."),
             evidence={"type": "array", "items": evidence_entry,
                       "description": "The evidence entries."})},
    ]
