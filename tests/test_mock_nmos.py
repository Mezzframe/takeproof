"""Tests for the mock NMOS plant. No network, no keys."""

import copy

import pytest

from takeproof.mock_nmos import MockNmos


def item(id_, label="l", description="d", tags=None):
    return {"id": id_, "label": label, "description": description, "tags": tags or {}}


def make_state():
    return {
        "nodes": [item("n1")],
        "senders": [item("s1"), item("s2")],
        "receivers": [item("r1"), item("r2")],
        "routes": {"r1": "s1", "r2": None},
        "sdp": {"s1": "v=0\n", "s2": "v=1\n"},
    }


@pytest.fixture
def plant():
    return MockNmos(make_state())


def test_missing_keys_default_to_empty():
    p = MockNmos({})
    assert p.list_nodes() == {"nodes": []}
    assert p.list_senders() == {"senders": []}
    assert p.list_receivers() == {"receivers": []}
    assert p.routes() == {}


def test_staging_changes_no_route(plant):
    before = plant.routes()
    assert plant.stage_connection("r2", "s2") == {"staged": True}
    assert plant.routes() == before


def test_activation_changes_only_the_named_receiver(plant):
    plant.stage_connection("r2", "s2")
    assert plant.activate_connection("r2") == {"active": True}
    assert plant.routes() == {"r1": "s1", "r2": "s2"}


def test_disconnect_sets_route_to_none(plant):
    assert plant.disconnect_receiver("r1") == {"active": False}
    assert plant.routes() == {"r1": None, "r2": None}


def test_activation_uses_the_latest_stage(plant):
    plant.stage_connection("r2", "s1")
    plant.stage_connection("r2", "s2")
    plant.activate_connection("r2")
    assert plant.routes()["r2"] == "s2"


@pytest.mark.parametrize(
    "call",
    [
        lambda p: p.get_sdp("nope"),
        lambda p: p.stage_connection("nope", "s1"),
        lambda p: p.stage_connection("r1", "nope"),
        lambda p: p.stage_connection(None, "s1"),
        lambda p: p.activate_connection("nope"),
        lambda p: p.activate_connection("r2"),  # known, but nothing staged
        lambda p: p.disconnect_receiver("nope"),
        lambda p: MockNmos({"senders": [item("s9")]}).get_sdp("s9"),  # no SDP
    ],
)
def test_errors_raise_value_error_and_change_nothing(plant, call):
    before = plant.routes()
    with pytest.raises(ValueError):
        call(plant)
    assert plant.routes() == before


def test_failed_stage_leaves_nothing_to_activate(plant):
    with pytest.raises(ValueError):
        plant.stage_connection("r2", "nope")
    with pytest.raises(ValueError):
        plant.activate_connection("r2")


def test_changing_the_input_state_does_not_change_the_plant():
    state = make_state()
    p = MockNmos(state)
    state["senders"][0]["label"] = "changed"
    state["routes"]["r1"] = "s2"
    state["sdp"]["s1"] = "changed"
    assert p.list_senders()["senders"][0]["label"] == "l"
    assert p.routes()["r1"] == "s1"
    assert p.get_sdp("s1") == {"sdp": "v=0\n"}


def test_changing_a_returned_value_does_not_change_the_plant(plant):
    plant.list_senders()["senders"][0]["label"] = "changed"
    plant.list_nodes()["nodes"].clear()
    plant.routes()["r1"] = "s2"
    assert plant.list_senders()["senders"][0]["label"] == "l"
    assert len(plant.list_nodes()["nodes"]) == 1
    assert plant.routes()["r1"] == "s1"


def test_reset_does_not_depend_on_a_changed_input_state():
    state = make_state()
    p = MockNmos(state)
    state["routes"]["r1"] = "s2"
    state["senders"][0]["label"] = "changed"
    p.disconnect_receiver("r1")
    p.reset()
    assert p.routes() == {"r1": "s1", "r2": None}
    assert p.list_senders()["senders"][0]["label"] == "l"


@pytest.mark.parametrize("kind", ["nodes", "senders", "receivers"])
def test_changing_a_tag_inside_a_result_does_not_change_the_plant(kind):
    # Tags are lists inside dicts inside a list, so a copy of the outer layers isn't enough.
    p = MockNmos({kind: [item("x1", tags={"site": ["a"]})]})
    read = getattr(p, f"list_{kind}")
    read()[kind][0]["tags"]["site"].append("changed")
    assert read()[kind][0]["tags"] == {"site": ["a"]}


# \u202e flips text direction. It's written as an escape so it can't hide in this file.
# SDP lines really do end in \r\n, so that pair has to survive too.
NASTY = 'line1\r\nline2\n "quoted" \'single\'  \t  日本語 Привет \u202e </script> {{x}}  '


def test_untrusted_text_comes_back_unchanged():
    state = {
        "senders": [item("s1", label=NASTY, description=NASTY, tags={NASTY: [NASTY]})],
        "sdp": {"s1": NASTY},
    }
    p = MockNmos(copy.deepcopy(state))
    got = p.list_senders()["senders"][0]
    assert got["label"] == NASTY
    assert got["description"] == NASTY
    assert got["tags"] == {NASTY: [NASTY]}
    assert p.get_sdp("s1") == {"sdp": NASTY}


def test_reset_restores_start_after_stage_activation_and_disconnect(plant):
    start = plant.routes()
    plant.stage_connection("r2", "s2")
    plant.reset()
    # The stage is gone too, so activation has nothing to use.
    with pytest.raises(ValueError):
        plant.activate_connection("r2")
    assert plant.routes() == start

    plant.stage_connection("r2", "s2")
    plant.activate_connection("r2")
    plant.disconnect_receiver("r1")
    assert plant.routes() != start
    plant.reset()
    assert plant.routes() == start


def subscriptions(p):
    return {r["id"]: r["subscription"] for r in p.list_receivers()["receivers"]}


def test_subscription_follows_the_routes(plant):
    assert subscriptions(plant) == {
        "r1": {"sender_id": "s1", "active": True},
        "r2": {"sender_id": None, "active": False},
    }
    plant.stage_connection("r2", "s2")
    plant.activate_connection("r2")
    assert subscriptions(plant)["r2"] == {"sender_id": "s2", "active": True}


def test_stored_subscription_is_kept_until_a_change_then_replaced():
    # Text with CRLF and a nested list must come back untouched, as any other text does.
    stored = {"sender_id": "s1\r\n", "active": False, "extra": [{"a": "b\r\n"}]}
    state = make_state()
    state["receivers"][0]["subscription"] = copy.deepcopy(stored)
    p = MockNmos(state)
    assert subscriptions(p)["r1"] == stored
    p.stage_connection("r1", "s1")
    p.activate_connection("r1")  # same sender again still counts as a change
    assert subscriptions(p)["r1"] == {"sender_id": "s1", "active": True}
    p.reset()
    assert subscriptions(p)["r1"] == stored
