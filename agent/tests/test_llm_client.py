import asyncio
import json
import time

import httpx
import pytest

import llm_client
from llm_client import LLMClient, LLMUnavailable

OK = json.dumps({"intent": "other"})


def http_error(status, headers=None, body=""):
    req = httpx.Request("POST", "https://llm.test")
    return httpx.HTTPStatusError("err", request=req, response=httpx.Response(status, headers=headers or {}, text=body, request=req))


def scripted(monkeypatch, script, **env):
    """Make LLMClient._call play back `script`: an exception to raise or (text, usage) to return."""
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    calls = []

    async def fake_call(self, *a, **kw):
        calls.append(time.monotonic())
        step = script[min(len(calls) - 1, len(script) - 1)]
        if isinstance(step, Exception):
            raise step
        return step

    monkeypatch.setattr(LLMClient, "_call", fake_call)
    return calls


@pytest.mark.asyncio
async def test_happy_path_counts_one_call(monkeypatch):
    scripted(monkeypatch, [(OK, {"prompt_tokens": 100, "completion_tokens": 20})])
    parsed, usage = await LLMClient().chat_json("s", "u")
    assert parsed == {"intent": "other"}
    assert usage == {"llm_calls": 1, "prompt_tokens": 100, "completion_tokens": 20}


@pytest.mark.asyncio
async def test_429_honours_retry_after_and_is_not_counted_as_a_call(monkeypatch):
    calls = scripted(monkeypatch, [http_error(429, {"retry-after": "1"}), (OK, {"prompt_tokens": 50, "completion_tokens": 5})])
    _, usage = await LLMClient().chat_json("s", "u")
    assert len(calls) == 2 and calls[1] - calls[0] >= 1.0  # waited for the server's Retry-After
    assert usage["llm_calls"] == 1  # the rejected request spent no tokens


@pytest.mark.asyncio
async def test_gemini_retry_delay_in_body_is_used(monkeypatch):
    body = '{"error":{"details":[{"retryDelay":"1s"}]}}'
    calls = scripted(monkeypatch, [http_error(429, body=body), (OK, {"prompt_tokens": 1, "completion_tokens": 1})])
    await LLMClient().chat_json("s", "u")
    assert calls[1] - calls[0] >= 1.0


@pytest.mark.asyncio
async def test_unparseable_output_is_retried_and_tokens_are_not_lost(monkeypatch):
    scripted(monkeypatch, [("not json at all", {"prompt_tokens": 100, "completion_tokens": 10}), (OK, {"prompt_tokens": 100, "completion_tokens": 20})])
    monkeypatch.setattr(llm_client.asyncio, "sleep", _fast_sleep())
    _, usage = await LLMClient().chat_json("s", "u")
    assert usage == {"llm_calls": 2, "prompt_tokens": 200, "completion_tokens": 30}  # both responses were really billed


@pytest.mark.asyncio
async def test_gives_up_within_time_budget_and_reports_usage(monkeypatch):
    # permanent 429 asking for a 30 s wait, but only 3 s of budget: must fail fast, not hang to 120 s
    scripted(monkeypatch, [http_error(429, {"retry-after": "30"})], LLM_TIME_BUDGET_S=3)
    t0 = time.monotonic()
    with pytest.raises(LLMUnavailable) as ei:
        await LLMClient().chat_json("s", "u")
    assert time.monotonic() - t0 < 3
    assert ei.value.usage["llm_calls"] == 0


@pytest.mark.asyncio
async def test_non_retryable_http_error_fails_immediately(monkeypatch):
    calls = scripted(monkeypatch, [http_error(401)])
    with pytest.raises(LLMUnavailable):
        await LLMClient().chat_json("s", "u")
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_one_429_pauses_requests_that_start_afterwards(monkeypatch):
    # Request A gets a 429 (Retry-After 1s). Request B only starts 0.2s later, with plenty of
    # semaphore capacity free. Without the shared cooldown B would fire at once and hit the
    # rate limit again; with it, B must hold off until the server's wait is over.
    calls = scripted(monkeypatch, [http_error(429, {"retry-after": "1"}), (OK, {"prompt_tokens": 1, "completion_tokens": 1})], LLM_MAX_CONCURRENCY=4)
    a = asyncio.create_task(LLMClient().chat_json("s", "u"))
    await asyncio.sleep(0.2)
    b = asyncio.create_task(LLMClient().chat_json("s", "u"))
    await asyncio.gather(a, b)
    assert len(calls) == 3  # A rejected, then A retried and B sent: nobody hammered the limit
    assert all(t - calls[0] >= 0.99 for t in calls[1:])


@pytest.mark.asyncio
async def test_gemini_key_is_sent_in_header_not_url(monkeypatch):
    seen = {}

    def handler(request: httpx.Request):
        seen["url"], seen["key"] = str(request.url), request.headers.get("x-goog-api-key")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": OK}]}}], "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2}})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "SECRET123")
    _, usage = await LLMClient().chat_json("s", "u")
    assert "SECRET123" not in seen["url"] and seen["key"] == "SECRET123"
    assert usage == {"llm_calls": 1, "prompt_tokens": 3, "completion_tokens": 2}


def _fast_sleep():
    real = asyncio.sleep

    async def sleep(s):
        await real(min(s, 0.01))

    return sleep
