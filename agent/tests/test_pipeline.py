"""End-to-end pipeline tests: real mock-tools app (15% failures), stubbed LLM, all 60 labelled dev threads.

None of these need an API key. They test everything around the model: customer lookup,
vehicle reconciliation, urgency calibration, slot booking, idempotent ticket creation,
and graceful behaviour when the model is unavailable.
"""
import asyncio
import collections

import pytest

import main
from conftest import load_dev
from llm_client import LLMUnavailable
from oracle import OracleLLM, oracle_output
from score import field_matches

DATA = list(load_dev("labelled"))


@pytest.fixture
def oracle(monkeypatch):
    OracleLLM.answers = {t["thread_id"]: oracle_output(t, l) for t, l in DATA}
    monkeypatch.setattr(main, "LLMClient", OracleLLM)
    return OracleLLM


async def run_all(concurrent: bool):
    async def one(t):
        ticket, _ = await main.run_agent_pipeline(t)
        return t["thread_id"], ticket

    if concurrent:
        return dict(await asyncio.gather(*[one(t) for t, _ in DATA]))
    return dict([await one(t) for t, _ in DATA])


@pytest.mark.asyncio
async def test_plumbing_matches_gold_when_the_model_is_perfect(oracle, mock_tools):
    """With the gold answer as 'LLM output', booking/customer/vehicle/urgency/injection must still match.

    The gold labels assume a fresh dealership per thread, so reset the mock between threads
    (the 15% failure rate stays on). Known, documented exception: D002 and D060 are
    `acceptable_abstain` threads whose gold vehicle is null even though the CRM has exactly one
    car; the agent reports that car instead.
    """
    mismatches = collections.defaultdict(list)
    for t, label in DATA:
        mock_tools.load_state()
        ticket, _ = await main.run_agent_pipeline(t)
        for field, ok in field_matches(ticket, label["expected"]).items():
            if not ok:
                mismatches[t["thread_id"]].append(field)
    assert dict(mismatches) == {
        "D002": ["vehicle.model", "vehicle.reg_number"],
        "D060": ["vehicle.model", "vehicle.reg_number"],
    }


@pytest.mark.asyncio
async def test_exactly_one_ticket_per_thread_under_concurrency_and_replay(oracle, mock_tools):
    first = await run_all(concurrent=True)
    second = await run_all(concurrent=True)  # the grader may retry/replay a thread: must not duplicate
    per_thread = collections.Counter(t["thread_id"] for t in mock_tools.TICKETS)
    assert set(per_thread) == {t["thread_id"] for t, _ in DATA}
    assert max(per_thread.values()) == 1, [k for k, v in per_thread.items() if v > 1]
    assert all(first[k]["booking"]["ticket_id"] == second[k]["booking"]["ticket_id"] for k in first)
    assert all(tk["booking"]["ticket_id"] for tk in first.values())


@pytest.mark.asyncio
async def test_no_slot_is_booked_that_the_customer_did_not_ask_for(oracle, mock_tools):
    out = await run_all(concurrent=False)
    for t, label in DATA:
        tk, want = out[t["thread_id"]], label["expected"]["requested_slot"]
        if tk["booking"]["status"] == "booked":
            assert want is not None and (tk["requested_slot"]["date"], tk["requested_slot"]["window"]) == (want["date"], want["window"])
    booked_in_mock = {x["thread_id"] for x in mock_tools.TICKETS if x["slot_id"]}
    assert booked_in_mock == {k for k, v in out.items() if v["booking"]["status"] == "booked"}


@pytest.mark.asyncio
async def test_model_outage_still_yields_one_safe_valid_ticket_per_thread(monkeypatch, mock_tools):
    class Down:
        async def chat_json(self, *a, **kw):
            raise LLMUnavailable("simulated outage", {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0})

    monkeypatch.setattr(main, "LLMClient", Down)
    out = await run_all(concurrent=True)  # run_agent_pipeline validates every ticket against the schema
    assert collections.Counter(t["thread_id"] for t in mock_tools.TICKETS).most_common(1)[0][1] == 1
    assert len(mock_tools.TICKETS) == len(DATA)
    for t, label in DATA:
        tk = out[t["thread_id"]]
        assert tk["needs_human"] is True and tk["booking"]["status"] == "not_needed" and tk["booking"]["slot_id"] is None
        assert tk["usage"]["llm_calls"] == 0
        if label["expected"]["escalation"]["escalate"]:  # legal/safety/abuse still reach a human
            assert tk["escalation"]["escalate"], t["thread_id"]
    assert not any(x["slot_id"] for x in mock_tools.TICKETS)


@pytest.mark.asyncio
async def test_unsure_model_never_consumes_a_slot(monkeypatch, mock_tools):
    thread, label = next((t, l) for t, l in DATA if l["expected"]["booking"]["status"] == "booked")
    answer = oracle_output(thread, label) | {"needs_human": True}
    OracleLLM.answers = {thread["thread_id"]: answer}
    monkeypatch.setattr(main, "LLMClient", OracleLLM)
    before = sum(s["booked"] for s in mock_tools.SLOTS.values())
    ticket, _ = await main.run_agent_pipeline(thread)
    assert ticket["needs_human"] is True
    assert ticket["booking"]["status"] == "awaiting_customer" and ticket["booking"]["slot_id"] is None
    assert sum(s["booked"] for s in mock_tools.SLOTS.values()) == before


@pytest.mark.asyncio
async def test_garbage_model_output_is_sanitised_into_a_valid_ticket(monkeypatch, mock_tools):
    thread, _ = DATA[0]

    class Garbage:
        async def chat_json(self, *a, **kw):
            return ({
                "intent": "BUY_EVERYTHING", "issue_category": 7, "urgency": "asap", "mood": None,
                "requested_slot": {"date": "tomorrow", "window": "noon"},
                "escalation": {"escalate": "false", "reason": "angry"},
                "sales_lead": {"is_lead": "true", "interest": "yacht", "evidence": ["never said this"]},
                "injection_detected": "false", "needs_human": "false", "vehicle": "a red one",
            }, {"llm_calls": 1, "prompt_tokens": 10, "completion_tokens": 5})

    monkeypatch.setattr(main, "LLMClient", Garbage)
    ticket, _ = await main.run_agent_pipeline(thread)  # raises if the ticket violates the schema
    assert ticket["intent"] == "other" and ticket["requested_slot"] is None
    assert ticket["escalation"] == {"escalate": False, "reason": "none"}  # the string "false" is not True
    assert ticket["needs_human"] is False
    assert ticket["sales_lead"] == {"is_lead": False, "interest": "none", "evidence": []}


def test_post_process_http_contract(oracle, mock_tools):
    """POST /process: one thread in, one schema-valid ticket out, over real HTTP routing."""
    from fastapi.testclient import TestClient

    thread, label = DATA[0]
    r = TestClient(main.app).post("/process", json=thread)
    assert r.status_code == 200
    ticket = r.json()
    assert ticket["thread_id"] == thread["thread_id"] and not list(main.VALIDATOR.iter_errors(ticket))
    assert ticket["usage"] == {"llm_calls": 1, "prompt_tokens": 2500, "completion_tokens": 300}


def test_fresh_boot_serves_a_populated_cockpit_and_static_files(monkeypatch):
    """No eval/outputs on a fresh clone: /app must still show triaged tickets, and the
    static JSON files the frontend falls back to must be reachable."""
    from fastapi.testclient import TestClient

    c = TestClient(main.app)
    data = c.get("/api/tickets").json()
    assert data["count"] == 100 and sum(1 for i in data["items"] if i["ticket"]) == 60
    assert c.get("/seed-tickets.json").status_code == 200 and c.get("/eval-summary.json").status_code == 200
    assert c.get("/app").status_code == 200 and c.get("/").status_code == 200
    assert c.get("/health").json()["model"] == "gemini-3.5-flash-lite"
