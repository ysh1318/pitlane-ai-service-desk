import asyncio
import json
import os
import random
import re
import time
from typing import Any, Optional

import httpx


def _extract_json_obj(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            return json.loads(match.group(0))
        raise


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

    async def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_attempts: int = 6,
        total_deadline_s: float = 90.0,
    ) -> tuple[dict[str, Any], dict[str, int]]:
        """Call configured free LLM provider with a hard total deadline and return (parsed_json, usage_dict)."""
        start_t = time.monotonic()
        last_err: Optional[Exception] = None
        for attempt in range(max_attempts):
            elapsed = time.monotonic() - start_t
            remaining = total_deadline_s - elapsed
            if remaining <= 2.0:
                break
            call_timeout = min(40.0, remaining)
            try:
                if self.provider == "gemini":
                    return await self._call_gemini(system_prompt, user_prompt, temperature, call_timeout)
                elif self.provider == "groq":
                    return await self._call_openai_compat(
                        "https://api.groq.com/openai/v1/chat/completions",
                        system_prompt,
                        user_prompt,
                        temperature,
                        call_timeout,
                    )
                elif self.provider == "openrouter":
                    return await self._call_openai_compat(
                        "https://openrouter.ai/api/v1/chat/completions",
                        system_prompt,
                        user_prompt,
                        temperature,
                        call_timeout,
                    )
                elif self.provider == "ollama":
                    return await self._call_ollama(system_prompt, user_prompt, temperature, call_timeout)
                else:
                    raise ValueError(f"Unsupported LLM_PROVIDER: {self.provider}")
            except httpx.HTTPStatusError as exc:
                last_err = exc
                status = exc.response.status_code
                if status in (429, 500, 502, 503, 504):
                    retry_after = exc.response.headers.get("retry-after")
                    if retry_after:
                        try:
                            wait_s = min(30.0, float(retry_after) + random.uniform(0.2, 0.8))
                        except ValueError:
                            wait_s = min(25.0, 2.0 * (1.8 ** attempt))
                    else:
                        wait_s = min(25.0, 2.0 * (1.8 ** attempt)) + random.uniform(0.2, 1.0)
                    rem_after = total_deadline_s - (time.monotonic() - start_t)
                    if rem_after <= 2.0:
                        break
                    await asyncio.sleep(min(wait_s, max(0.2, rem_after - 2.0)))
                    continue
                raise
            except (httpx.TimeoutException, httpx.ConnectError, json.JSONDecodeError, ValueError) as exc:
                last_err = exc
                rem_after = total_deadline_s - (time.monotonic() - start_t)
                if rem_after <= 2.0:
                    break
                await asyncio.sleep(min(min(10.0, 1.0 * (1.5 ** attempt)), max(0.2, rem_after - 2.0)))
                continue

        raise RuntimeError(f"LLM call failed or exceeded {total_deadline_s}s deadline: {last_err}")

    async def _call_gemini(
        self, system_prompt: str, user_prompt: str, temperature: float, timeout_s: float = 40.0
    ) -> tuple[dict[str, Any], dict[str, int]]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = _extract_json_obj(text)
        meta = data.get("usageMetadata", {})
        usage = {
            "llm_calls": 1,
            "prompt_tokens": int(meta.get("promptTokenCount", 0)),
            "completion_tokens": int(meta.get("candidatesTokenCount", 0)),
        }
        return parsed, usage

    async def _call_openai_compat(
        self, url: str, system_prompt: str, user_prompt: str, temperature: float, timeout_s: float = 40.0
    ) -> tuple[dict[str, Any], dict[str, int]]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        text = data["choices"][0]["message"]["content"]
        parsed = _extract_json_obj(text)
        u = data.get("usage", {})
        usage = {
            "llm_calls": 1,
            "prompt_tokens": int(u.get("prompt_tokens", 0)),
            "completion_tokens": int(u.get("completion_tokens", 0)),
        }
        return parsed, usage

    async def _call_ollama(
        self, system_prompt: str, user_prompt: str, temperature: float, timeout_s: float = 45.0
    ) -> tuple[dict[str, Any], dict[str, int]]:
        url = f"{self.ollama_url}/api/chat"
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
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        text = data["message"]["content"]
        parsed = _extract_json_obj(text)
        usage = {
            "llm_calls": 1,
            "prompt_tokens": int(data.get("prompt_eval_count", 0)),
            "completion_tokens": int(data.get("eval_count", 0)),
        }
        return parsed, usage
