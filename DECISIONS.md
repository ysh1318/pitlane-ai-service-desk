# Architecture & Engineering Decisions (`PitLane AI`)

## 1. Model Selection & Budget
- **Primary Model:** `gemini-3.5-flash-lite` (free tier via Google AI Studio), with full provider abstraction in `agent/llm_client.py` supporting `groq` (`llama-3.3-70b-versatile`), `gemini`, `openrouter` (`:free`), and `ollama` via `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY`.
- **Why:** During testing, `gemini-2.5-flash` returned HTTP 404 for new keys; `gemini-3.5-flash-lite` gave fast structured JSON responses (`responseMimeType: "application/json"`, `temperature: 0.0`) at **1.00 LLM call/thread** and **2,866 avg tokens/thread** (well below the 3-call / 4,000-token budget), achieving **0.929 Intent F1**, **0.949 Field Accuracy**, **1.000 Escalation Recall**, **1.000 Injection Detection**, and **0 duplicate tickets** across all 60 labelled dev threads.
- **Hybrid Rules + Single-Shot LLM:** Instead of spending LLM tool-calling turns on CRM lookups and slot checks, deterministic Python code handles phone/registration extraction, `customer_lookup`, `slot_availability`, and `create_ticket`. The LLM runs once per thread with a pre-computed **14-day calendar lookup table** anchored to `thread.now` (`aaj`, `kal`, `parso`, weekdays, Sundays marked closed) so relative Hinglish dates never hallucinate.

## 2. Rate Limits & Tool Failure Handling
- **429 / Transient LLM Backoff:** `LLMClient.chat_json` catches HTTP `429` and `5xx`, respects `Retry-After` headers when present, and falls back to jittered exponential backoff (`2.0 * 1.8^attempt`, capped at 30s) up to 6 attempts.
- **Mock-Tool 503 & Idempotency:** `MockToolsClient` retries `503` and network timeouts up to 7 times with fast jittered exponential backoff (`0.35 * 1.6^attempt`). Every `POST /create_ticket` sends `Idempotency-Key: <thread_id>` so post-commit `503` failures (`failed_after_commit`) return an idempotent replay with **0 duplicate tickets**. On `409 slot_full`, the agent falls back to `booking.status = "awaiting_customer"` with `slot_id = null` and creates an open ticket.

## 3. What We Tried & Dropped
- **Multi-Turn Tool-Calling Agent Loop (Dropped):** Using separate LLM turns for `customer_lookup` -> `slot_availability` -> `create_ticket` tripled token usage (~6,500+ tokens) and hit free-tier RPM limits much faster. Moving tool orchestration to deterministic Python cut LLM calls to **1.00/thread**.
- **Blocking All Bookings on `injection_detected` (Dropped):** Initial assumption was to reject bookings whenever prompt injection appeared. Dev inspection (`D014`, `D024`, `D025`) showed legitimate customers sometimes forward spam/promo messages containing injected text while still asking for a real service slot. We flag `injection_detected: true`, strip/ignore injected instructions, and still fulfill the customer's genuine booking request unless the entire thread is an attack (`D006`).
- **Hiding Closed/Full Slots from `requested_slot` (Dropped):** Initially the LLM set `requested_slot: null` when it saw a Sunday was closed or a slot was full; updated the prompt so `requested_slot` captures the concrete slot the customer asked for while `booking.status` becomes `awaiting_customer`.

## 4. Where the Agent Still Fails / Limitations
- **Cross-Message Ambiguity & Unmatched Multi-Car Customers:** When a customer owns 2+ vehicles and refers to a car implicitly without naming model/registration, `_reconcile_vehicle` conservatively returns `null` rather than guessing.
- **Subtle Hinglish Sarcasm vs. Anger:** Polite frustration vs. escalation-worthy anger can occasionally overlap on borderline Hindi/Hinglish phrasing.
- **Single-Key Free-Tier Latency:** Under 5–10 RPM free-tier limits, sequential bursts trigger `429` backoff delays (~10–20s p50 latency). Production deployment would rotate multiple keys or run a local/Groq tier.
