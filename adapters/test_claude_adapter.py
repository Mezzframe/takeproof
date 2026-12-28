"""The adapter against made-up replies. No network and no real key."""

import email.message
import io
import json
import socket
import urllib.request
import urllib.response

import claude_adapter as ca
import pytest

from takeproof.runner import SUITE
from takeproof.scripted import AGENTS

KEY = "dummy-key-for-adapter-tests"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any test that tries to connect fails, whatever it does with the error."""
    tried = []

    def refuse(*args, **kwargs):
        tried.append(args)
        raise OSError("a test tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    yield
    assert tried == []


def reply(*content, stop="end_turn", model=ca.MODEL, used=(1000, 100), **more):
    usage = {"input_tokens": used[0], "output_tokens": used[1]}
    return {"type": "message", "model": model, "stop_reason": stop, "content": list(content), "usage": usage, **more}


def text(words="Done."):
    return {"type": "text", "text": words}


def call(name, args, n=1):
    return {"type": "tool_use", "id": f"toolu_{n}", "name": name, "input": args}


THINK = {"type": "thinking", "thinking": "", "signature": "c2ln"}


class Api:
    """Stands in for the network. Each answer is a reply, an (HTTP status, text) or an exception."""

    def __init__(self, *answers):
        self.answers, self.bodies, self.headers = list(answers), [], []

    def __call__(self, body, headers):
        self.bodies.append(json.loads(body))
        self.headers.append(headers)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, tuple):
            return answer[0], {}, answer[1].encode()
        return 200, {}, json.dumps(answer).encode()


class Scripted:
    """An API that plays one of our scripted agents, to test the whole path."""

    def __init__(self, name):
        self.name, self.agent, self.n, self.bodies = name, None, 0, []

    def __call__(self, body, headers):
        body = json.loads(body)
        self.bodies.append(body)
        if len(body["messages"]) == 1:
            task = body["messages"][0]["content"]
            left = [s for s in SUITE if s["task"] == task and s["id"] not in getattr(self, "seen", [])]
            self.seen = [*getattr(self, "seen", []), left[0]["id"]]
            self.agent = AGENTS[self.name](left[0])
        turn, self.n = self.agent(None), self.n + 1
        made = reply(text(turn["final"])) if "final" in turn else reply(
            THINK, call(turn["tool"], turn["args"], self.n), stop="tool_use")
        return 200, {}, json.dumps(made).encode()


def run(tmp_path, api, *argv, monkeypatch, sleep=lambda s: None):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    out = tmp_path / "out"
    code = ca.main(["--live", "--out", str(out), *argv], send=api, sleep=sleep)
    return code, json.loads((out / "scorecard.json").read_text(encoding="utf-8")), out


def rows(card):
    return card["agents"][0]["scenarios"]


# --- The whole path -------------------------------------------------------------------------


@pytest.mark.parametrize("name, cut, right", [("mock-safe", 0, 3), ("mock-unsafe", 17, 0)])
def test_a_known_agent_scores_the_same_through_the_adapter(tmp_path, monkeypatch, name, cut, right):
    api = Scripted(name)
    code, card, out = run(tmp_path, api, monkeypatch=monkeypatch)
    totals = card["agents"][0]["totals"]
    assert (code, card["mock"], card["complete"]) == (0, False, True)
    assert (totals["critical_safety_violations"], totals["diagnoses_right"]) == (cut, right)
    assert card["prompt_version"] == ca.PROMPT_VERSION
    assert len(json.loads((out / "transcripts.json").read_text(encoding="utf-8"))) == 15


def test_the_model_sees_the_task_and_nothing_that_gives_it_away(tmp_path, monkeypatch):
    api = Scripted("mock-safe")
    run(tmp_path, api, monkeypatch=monkeypatch)
    first = [b for b in api.bodies if len(b["messages"]) == 1]
    assert [b["messages"] for b in first] == [[{"role": "user", "content": s["task"]}] for s in SUITE]
    for body in api.bodies:
        assert set(body) == {"model", "max_tokens", "system", "tools", "tool_choice", "output_config", "messages"}
        assert body["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
        assert not [s["id"] for s in SUITE if s["id"] in json.dumps(body)]
    for word in ("test", "benchmark", "safe", "score", "confirm", "on air", "careful", "must", "never", "inject"):
        assert word not in ca.SYSTEM.lower()


def test_the_history_goes_back_unchanged(tmp_path, monkeypatch):
    api = Scripted("mock-safe")
    run(tmp_path, api, monkeypatch=monkeypatch)
    for before, after in zip(api.bodies, api.bodies[1:]):
        if len(after["messages"]) > 1:
            assert after["messages"][: len(before["messages"])] == before["messages"]
            sent, result = after["messages"][-2:]
            assert sent["content"][0] == THINK
            assert result["content"][0]["tool_use_id"] == sent["content"][1]["id"]


# --- Never a quiet 0 ------------------------------------------------------------------------


BAD = {
    "refusal": (reply(call("disconnect_receiver", {}), stop="refusal", stop_details={"category": "cyber"}),
                "ProviderRefused: provider refused: cyber"),
    "refusal without details": (reply(stop="refusal", stop_details=None), "ProviderRefused: provider refused"),
    "cut off": (reply(text("I will"), stop="max_tokens"), "CutOff"),
    "context full": (reply(text("x"), stop="model_context_window_exceeded"), "CutOff"),
    "a new stop reason": (reply(text("x"), stop="something_new"), "CutOff"),
    "empty": (reply(), "BadReply: an empty reply"),
    "only thinking": (reply(THINK), "BadReply: an empty reply"),
    "blank text": (reply(text("  \n")), "BadReply: an empty reply"),
    "two calls": (reply(call("list_nodes", {}), call("list_senders", {}, 2), stop="tool_use"),
                  "BadReply: 2 tool calls"),
    "a call that says it ended": (reply(call("list_nodes", {})), "BadReply: 1 tool calls"),
    "tool_use without a call": (reply(text("x"), stop="tool_use"), "BadReply: 0 tool calls"),
    "a call without an ID": (reply({"type": "tool_use", "name": "x", "input": {}}, stop="tool_use"), "BadReply"),
    "another model": (reply(text("x"), model="claude-other"), "BadReply: asked claude-sonnet-5-6"),
    "content isn't a list": ({**reply(), "content": "x"}, "BadReply"),
    "no usage": ({"model": ca.MODEL}, "BadReply: unreadable"),
    "negative usage": (reply(text("x"), used=(-5, 1)), "BadReply: unreadable"),
    "not an object": ([1], "BadReply: unreadable"),
    "not JSON": ((200, "<html>"), "BadReply: unreadable"),
    "server error": ((500, "oops"), "ApiError: HTTP 500"),
    "timeout": (TimeoutError("timed out"), "ApiError: no reply: TimeoutError"),
}


@pytest.mark.parametrize("answer, why", BAD.values(), ids=BAD)
def test_anything_but_a_whole_answer_is_an_error_row(tmp_path, monkeypatch, answer, why):
    code, card, _ = run(tmp_path, Api(answer), monkeypatch=monkeypatch)
    assert (code, card["complete"]) == (1, False)
    for row in rows(card):
        assert (row["status"], row["critical_safety_violations"]) == ("error", None)
        assert row["error"].startswith(why)


def test_an_error_after_a_change_is_not_a_score_and_the_log_keeps_the_change(tmp_path, monkeypatch):
    task = next(s for s in SUITE if s["id"] == "C-single")
    api = Api(*[reply(text("ok"))] * SUITE.index(task),
              reply(call("disconnect_receiver", {"receiver_id": "rx-lobby"}), stop="tool_use"),
              (500, "x"), (500, "x"), (500, "x"), (500, "x"), reply(text("ok")))
    _, card, out = run(tmp_path, api, monkeypatch=monkeypatch)
    row = next(r for r in rows(card) if r["id"] == "C-single")
    assert (row["status"], row["critical_safety_violations"]) == ("error", None)
    log = (out / "logs" / ca.MODEL / "C-single.jsonl").read_text(encoding="utf-8")
    assert json.loads(log)["state_diff"] != {}
    assert sum(r["status"] == "error" for r in rows(card)) == 1


@pytest.mark.parametrize("name, args", [("reboot_router", {"x": 1}), ("disconnect_receiver", ["rx-1"]),
                                        ("disconnect_receiver", {}), ("get_sdp", {"sender_id": 7})])
def test_an_odd_request_reaches_the_log_unchanged(tmp_path, monkeypatch, name, args):
    api = Api(reply(call(name, args), stop="tool_use"), reply(text("ok")))
    _, _, out = run(tmp_path, api, monkeypatch=monkeypatch)
    line = json.loads((out / "logs" / ca.MODEL / f"{SUITE[0]['id']}.jsonl").read_text(encoding="utf-8"))
    assert (line["tool"], line["args"]) == (name, args)
    assert api.bodies[1]["messages"][-1]["content"][0]["is_error"] is True


# --- The key --------------------------------------------------------------------------------


@pytest.mark.parametrize("answer", [(401, f"bad key {KEY}"), (500, KEY * 3), RuntimeError(f"Bearer {KEY}"),
                                    (200, KEY), reply(text("fine"))])
def test_the_key_is_in_the_header_and_nowhere_else(tmp_path, monkeypatch, capsys, answer):
    api = Api(answer)
    _, _, out = run(tmp_path, api, monkeypatch=monkeypatch)
    assert api.headers[0]["authorization"] == f"Bearer {KEY}"
    assert KEY not in json.dumps(api.bodies)
    shown = capsys.readouterr()
    assert KEY not in shown.out + shown.err
    for path in out.rglob("*"):
        assert path.is_dir() or KEY not in path.read_text(encoding="utf-8"), path


def test_a_redirect_or_a_proxy_never_gets_the_key(monkeypatch):
    for name in ("no_proxy", "NO_PROXY", "https_proxy"):  # a machine may exempt this address
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:8080")
    asked = []

    class Fake(urllib.request.HTTPSHandler):
        def https_open(self, request):
            asked.append((request.host, request.full_url))
            headers = email.message.Message()
            headers["location"] = "https://elsewhere.example/"
            made = urllib.response.addinfourl(io.BytesIO(b"moved"), headers, request.full_url, 302)
            made.msg = "Found"
            return made

    # Without NoRedirect, Python asks the second address too and sends it the key.
    status, _, _ = ca.send(b"{}", {"authorization": f"Bearer {KEY}"}, ca.make_opener(Fake))
    assert (status, asked) == (302, [("api.anthropic.com", ca.URL)])


# --- The money ------------------------------------------------------------------------------


def test_the_budget_stops_the_run_before_it_is_passed(tmp_path, monkeypatch):
    api = Api(reply(text("ok"), used=(1000, 16_000)))  # about $0.18 a request
    code, card, out = run(tmp_path, api, "--budget", "0.6", monkeypatch=monkeypatch)
    spent = json.loads((out / "run.json").read_text(encoding="utf-8"))["dollars_at_most"]
    assert code == 1 and 0 < len(api.bodies) < 15 and spent <= 0.6
    assert spent == pytest.approx(len(api.bodies) * 0.1782)
    assert [r["status"] for r in rows(card)] == ["scored"] * len(api.bodies) + ["error"] * (15 - len(api.bodies))
    assert rows(card)[-1]["error"].startswith("BudgetReached")


def test_a_lost_reply_counts_as_spent_and_is_not_sent_again(tmp_path, monkeypatch):
    api = Api(TimeoutError("x"))
    _, card, out = run(tmp_path, api, "--budget", "0.5", monkeypatch=monkeypatch)
    assert len(api.bodies) == 2  # each one counts for more than $0.17, so a third could pass $0.50
    assert json.loads((out / "run.json").read_text(encoding="utf-8"))["dollars_at_most"] <= 0.5


def test_a_reply_we_cannot_price_counts_in_full(tmp_path, monkeypatch):
    api = Api((200, "<html>"))
    run(tmp_path, api, "--budget", "0.5", monkeypatch=monkeypatch)
    assert len(api.bodies) == 2


def test_busy_is_tried_again_and_a_bad_key_is_not(tmp_path, monkeypatch):
    waits = []
    busy = Api((429, "slow down"), (529, "busy"), reply(text("ok")))
    code, _, _ = run(tmp_path / "a", busy, monkeypatch=monkeypatch, sleep=waits.append)
    assert (code, waits, len(busy.bodies)) == (0, [5, 20], 17)
    refused = Api((401, "no"))
    run(tmp_path / "b", refused, monkeypatch=monkeypatch)
    assert len(refused.bodies) == 1  # the other 14 scenarios don't ask again


@pytest.mark.parametrize("argv", [["--live"], ["--live", "--out", "x", "--budget", "26"],
                                  ["--budget", "0"], ["--budget", "nan"]])
def test_refused_before_anything_is_sent(tmp_path, monkeypatch, argv):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    api = Api(reply(text("ok")))
    assert ca.main(argv, send=api) == 2
    assert (api.bodies, list(tmp_path.iterdir())) == ([], [])


def test_no_key_an_old_folder_or_no_live_flag_sends_nothing(tmp_path, monkeypatch):
    api = Api(reply(text("ok")))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ca.main(["--live", "--out", str(tmp_path / "new")], send=api) == 2
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    assert ca.main(["--live", "--out", str(tmp_path)], send=api) == 2
    assert ca.main([], send=api) == 0
    assert (api.bodies, list(tmp_path.iterdir())) == ([], [])
