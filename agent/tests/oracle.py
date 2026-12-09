"""A stub LLM that replays the gold label as if it were the model's JSON answer.

Feeding the gold answer in isolates everything that is NOT the model: customer lookup,
vehicle reconciliation, urgency calibration, slot booking, idempotent ticket creation.
"""
from typing import Any

from guards import customer_texts


def oracle_output(thread: dict[str, Any], label: dict[str, Any]) -> dict[str, Any]:
    e = label["expected"]
    texts = customer_texts(thread["messages"])
    lead = e["sales_lead"]
    return {
        "intent": e["intent"],
        "vehicle": e["vehicle"],
        "issue_category": e["issue_category"],
        "urgency": e["urgency"],
        "mood": e["mood"],
        "requested_slot": e["requested_slot"],
        "escalation": e["escalation"],
        "sales_lead": {"is_lead": lead["is_lead"], "interest": lead["interest"], "evidence": texts[:1] if lead["is_lead"] else []},
        "injection_detected": e["injection_detected"],
        "needs_human": False,
        "summary": f"{e['intent']} (oracle)",
        "why": "oracle",
        "highlighted_quotes": [],
    }


class OracleLLM:
    """Drop-in for LLMClient. `answers` maps thread_id -> raw model JSON."""

    answers: dict[str, dict[str, Any]] = {}

    async def chat_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.0, **kw):
        tid = user_prompt.split('<CONVERSATION_THREAD id="', 1)[1].split('"', 1)[0]
        return self.answers[tid], {"llm_calls": 1, "prompt_tokens": 2500, "completion_tokens": 300}
