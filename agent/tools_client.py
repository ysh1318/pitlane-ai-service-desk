import asyncio
import os
import random
import re
from typing import Any, Optional

import httpx


def norm_reg(s: str) -> str:
    return re.sub(r"[\s\-]", "", s).upper()


class MockToolsClient:
    def __init__(self, base_url: Optional[str] = None):
        self.base_url = (base_url or os.getenv("MOCK_TOOLS_URL", "http://localhost:8081")).rstrip("/")

    async def _request_with_retry(
        self,
        method: str,
        path: str,
        params: Optional[dict] = None,
        json_body: Optional[dict] = None,
        headers: Optional[dict] = None,
        max_attempts: int = 7,
        stats: Optional[dict] = None,
    ) -> httpx.Response:
        url = f"{self.base_url}{path}"
        last_exc: Optional[Exception] = None
        last_resp: Optional[httpx.Response] = None

        async with httpx.AsyncClient(timeout=15.0) as client:
            for attempt in range(max_attempts):
                if stats is not None:
                    stats["tool_calls"] = stats.get("tool_calls", 0) + 1
                try:
                    resp = await client.request(
                        method,
                        url,
                        params=params,
                        json=json_body,
                        headers=headers,
                    )
                    if resp.status_code == 503:
                        last_resp = resp
                        if stats is not None:
                            stats["tool_retries"] = stats.get("tool_retries", 0) + 1
                        delay = min(3.0, 0.35 * (1.6 ** attempt)) + random.uniform(0.05, 0.25)
                        await asyncio.sleep(delay)
                        continue
                    return resp
                except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError) as exc:
                    last_exc = exc
                    if stats is not None:
                        stats["tool_retries"] = stats.get("tool_retries", 0) + 1
                    delay = min(3.0, 0.35 * (1.6 ** attempt)) + random.uniform(0.05, 0.25)
                    await asyncio.sleep(delay)

        if last_resp is not None:
            return last_resp
        raise RuntimeError(f"Mock tools request failed after {max_attempts} attempts: {last_exc}")

    async def lookup_customer(
        self,
        phone: Optional[str] = None,
        reg_number: Optional[str] = None,
        name: Optional[str] = None,
        stats: Optional[dict] = None,
    ) -> Optional[dict[str, Any]]:
        if phone:
            resp = await self._request_with_retry(
                "GET", "/customer_lookup", params={"phone": phone}, stats=stats
            )
            if resp.status_code == 200:
                return resp.json()
        if reg_number:
            resp = await self._request_with_retry(
                "GET", "/customer_lookup", params={"reg_number": norm_reg(reg_number)}, stats=stats
            )
            if resp.status_code == 200:
                return resp.json()
        if name:
            resp = await self._request_with_retry(
                "GET", "/customer_lookup", params={"name": name}, stats=stats
            )
            if resp.status_code == 200:
                data = resp.json()
                matches = data.get("matches", [])
                if len(matches) == 1:
                    return matches[0]
                return {"_ambiguous_matches": matches}
        return None

    async def get_slot_availability(
        self,
        date_str: str,
        window: Optional[str] = None,
        stats: Optional[dict] = None,
    ) -> tuple[int, Any]:
        params: dict[str, str] = {"date": date_str}
        if window:
            params["window"] = window
        resp = await self._request_with_retry(
            "GET", "/slot_availability", params=params, stats=stats
        )
        try:
            payload = resp.json()
        except Exception:
            payload = {"error": resp.text}
        return resp.status_code, payload

    async def create_ticket(
        self,
        thread_id: str,
        customer_id: Optional[str],
        intent: str,
        slot_id: Optional[str],
        summary: str,
        escalate: bool,
        stats: Optional[dict] = None,
    ) -> tuple[int, Any]:
        body = {
            "thread_id": thread_id,
            "customer_id": customer_id,
            "intent": intent,
            "slot_id": slot_id,
            "summary": summary,
            "escalate": escalate,
        }
        headers = {"Idempotency-Key": thread_id}
        resp = await self._request_with_retry(
            "POST", "/create_ticket", json_body=body, headers=headers, stats=stats
        )
        try:
            payload = resp.json()
        except Exception:
            payload = {"error": resp.text}
        return resp.status_code, payload
