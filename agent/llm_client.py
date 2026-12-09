import asyncio
import json
import os
import random
import re
import time
import weakref
from typing import Any, Optional

import httpx


class LLMUnavailable(RuntimeError):
    """The LLM could not produce a usable answer within the time budget."""

    def __init__(self, message: str, usage: Optional[dict[str, int]] = None):
        super().__init__(message)
        # Tokens/calls actually spent before giving up, so callers can report honestly.
        self.usage = usage or {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}


def _extract_json_obj(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if not match:
            raise
        obj = json.loads(match.group(0))
    if not isinstance(obj, dict):
        raise ValueError("LLM returned JSON that is not an object")
    return obj


class _Gate:
    """Process-wide limiter shared by every in-flight request.

    Free tiers are limited per key, not per request. Without a shared gate, N
    concurrent threads that all hit a 429 would all retry at once and keep
    tripping it. The gate (a) caps concurrent LLM calls and (b) lets one 429
    pause everyone until the server says it is safe again.
    """

    def __init__(self, max_concurrency: int):
        self.sem = asyncio.Semaphore(max_concurrency)
        self.cooldown_until = 0.0  # time.monotonic()

    async def wait_cooldown(self, deadline: float) -> None:
        while True:
            remaining = self.cooldown_until - time.monotonic()
            if remaining <= 0:
                return
            if time.monotonic() + remaining > deadline:
                raise LLMUnavailable("rate-limit cooldown would exceed the time budget")
            await asyncio.sleep(min(remaining, 1.0))

    def trip(self, seconds: float) -> None:
        self.cooldown_until = max(self.cooldown_until, time.monotonic() + seconds)


_GATES: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, _Gate]" = weakref.WeakKeyDictionary()


def _gate() -> _Gate:
    loop = asyncio.get_running_loop()
    g = _GATES.get(loop)
    if g is None:
        g = _Gate(max(1, int(os.getenv("LLM_MAX_CONCURRENCY", "4"))))
        _GATES[loop] = g
    return g


def _retry_delay_from(resp: httpx.Response, attempt: int) -> float:
    """Server-suggested wait (header, then Gemini's retryDelay body field), else backoff."""
    ra = resp.headers.get("retry-after")
    if ra:
        try:
            return min(35.0, float(ra) + random.uniform(0.2, 0.8))
        except ValueError:
            pass
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', resp.text or "")
    if m:
        return min(35.0, float(m.group(1)) + random.uniform(0.2, 0.8))
    return min(30.0, 2.0 * (1.8 ** attempt)) + random.uniform(0.2, 1.0)


class LLMClient:
    def __init__(self):
        self.provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
        default_models = {
            "groq": "llama-3.3-70b-versatile",
            "gemini": "gemini-3.5-flash-lite",
            "openrouter": "meta-llama/llama-3.3-70b-instruct:free",
            "ollama": "llama3.1:8b",
        }
        self.model = os.getenv("LLM_MODEL", default_models.get(self.provider, "gemini-3.5-flash-lite")).strip()
        self.api_key = os.getenv("LLM_API_KEY", "").strip()
        self.ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
        # /process must answer within 120 s; leave room for tool calls and ticket creation.
        self.time_budget_s = float(os.getenv("LLM_TIME_BUDGET_S", "75"))

    async def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_attempts: int = 6,
    ) -> tuple[dict[str, Any], dict[str, int]]:
        """Call the configured free LLM and return (parsed_json, usage).

        `usage` counts every request that returned a model response (including ones whose
        JSON we had to discard and retry), because those tokens were really spent. Requests
        rejected with 429/5xx cost no tokens and are not counted.
        Raises LLMUnavailable (carrying the usage so far) if no usable answer arrives in time.
        """
        deadline = time.monotonic() + self.time_budget_s
        usage = {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
        gate = _gate()
        last_err: Optional[Exception] = None

        for attempt in range(max_attempts):
            try:
                await gate.wait_cooldown(deadline)
                remaining = deadline - time.monotonic()
                if remaining <= 1.0:
                    raise LLMUnavailable("time budget exhausted")
                async with gate.sem:
                    text, call_usage = await self._call(
                        system_prompt, user_prompt, temperature, timeout=min(45.0, remaining)
                    )
                usage["llm_calls"] += 1
                usage["prompt_tokens"] += call_usage["prompt_tokens"]
                usage["completion_tokens"] += call_usage["completion_tokens"]
                return _extract_json_obj(text), usage
            except LLMUnavailable as exc:
                exc.usage = usage
                raise
            except httpx.HTTPStatusError as exc:
                last_err = exc
                status = exc.response.status_code
                if status not in (429, 500, 502, 503, 504):
                    raise LLMUnavailable(f"LLM HTTP {status}: {exc.response.text[:200]}", usage) from exc
                wait_s = _retry_delay_from(exc.response, attempt)
                if status == 429:
                    gate.trip(wait_s)  # make every other in-flight request wait too
                if time.monotonic() + wait_s > deadline:
                    raise LLMUnavailable(f"LLM HTTP {status}; retry would exceed the time budget", usage) from exc
                if status != 429:
                    await asyncio.sleep(wait_s)
            except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError, json.JSONDecodeError, ValueError, KeyError, IndexError) as exc:
                # Includes malformed/empty model output (JSON errors, blocked candidates).
                last_err = exc
                if time.monotonic() + 1.0 > deadline:
                    break
                await asyncio.sleep(min(10.0, 1.0 * (1.5 ** attempt)))

        raise LLMUnavailable(f"LLM call failed after {max_attempts} attempts: {last_err!r}", usage)

    async def _call(
        self, system_prompt: str, user_prompt: str, temperature: float, timeout: float
    ) -> tuple[str, dict[str, int]]:
        """One provider request. Returns (raw_text, {prompt_tokens, completion_tokens})."""
        if self.provider == "gemini":
            return await self._call_gemini(system_prompt, user_prompt, temperature, timeout)
        if self.provider == "groq":
            return await self._call_openai_compat(
                "https://api.groq.com/openai/v1/chat/completions", system_prompt, user_prompt, temperature, timeout
            )
        if self.provider == "openrouter":
            return await self._call_openai_compat(
                "https://openrouter.ai/api/v1/chat/completions", system_prompt, user_prompt, temperature, timeout
            )
        if self.provider == "ollama":
            return await self._call_ollama(system_prompt, user_prompt, temperature, timeout)
        raise LLMUnavailable(f"Unsupported LLM_PROVIDER: {self.provider}")

    async def _call_gemini(
        self, system_prompt: str, user_prompt: str, temperature: float, timeout: float
    ) -> tuple[str, dict[str, int]]:
        # Key goes in a header, not the URL, so it cannot leak into request logs.
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload, headers={"x-goog-api-key": self.api_key})
            resp.raise_for_status()
            data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        meta = data.get("usageMetadata", {})
        return text, {
            "prompt_tokens": int(meta.get("promptTokenCount", 0)),
            "completion_tokens": int(meta.get("candidatesTokenCount", 0)),
        }

    async def _call_openai_compat(
        self, url: str, system_prompt: str, user_prompt: str, temperature: float, timeout: float
    ) -> tuple[str, dict[str, int]]:
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {
            "model": self.model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = data["choices"][0]["message"]["content"]
        u = data.get("usage", {})
        return text, {
            "prompt_tokens": int(u.get("prompt_tokens", 0)),
            "completion_tokens": int(u.get("completion_tokens", 0)),
        }

    async def _call_ollama(
        self, system_prompt: str, user_prompt: str, temperature: float, timeout: float
    ) -> tuple[str, dict[str, int]]:
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": temperature},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=max(timeout, 60.0)) as client:
            resp = await client.post(f"{self.ollama_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["message"]["content"], {
            "prompt_tokens": int(data.get("prompt_eval_count", 0)),
            "completion_tokens": int(data.get("eval_count", 0)),
        }
