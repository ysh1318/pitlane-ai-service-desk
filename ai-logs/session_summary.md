# AI Development Session Log (`PitLane AI` — Trackaroo Round 2)

## How the Candidate Directed the AI Agent

1. **Problem & Contract Decomposition:**
   - Audited `BRIEF.md`, `README.md`, `schema/thread.schema.json`, `schema/ticket.schema.json`, `mock-tools/app.py`, and `eval/score.py`.
   - Analyzed all 60 labelled dev threads (`analyze_dev.py`) to uncover critical edge cases before writing prompts:
     - `D014`, `D024`, `D025`: Threads with `injection_detected: true` that STILL have legitimate booking requests (`booking.status = booked`)—directing the design to neutralize injected commands without dropping valid bookings.
     - `D002`: Date without window (`requested_slot: null`, `booking.status: awaiting_customer`).
     - `score.py` ticket requirement: Every thread must call `POST /create_ticket` exactly once with `Idempotency-Key`.

2. **Hybrid Agent Architecture:**
   - Designed deterministic Python pre-processing (phone & registration regex extraction, `GET /customer_lookup` with 503 exponential backoff, 14-day `now`-anchored calendar lookup table) + **single-shot structured LLM call** (`agent/llm_client.py`, `agent/prompts.py`) + deterministic post-processing & idempotent tool execution (`agent/tools_client.py`, `agent/main.py`).
   - Kept average calls at **1.00 LLM call/thread** and **2,866 tokens/thread** (well within the 3-call / 4,000-token target).

3. **Debugging & Systematic Evaluation Iteration:**
   - **API Model Compatibility Fix:** Diagnosed HTTP 404 on `gemini-2.5-flash` for new keys, verified available models via `/v1beta/models`, and switched default to `gemini-3.5-flash-lite`.
   - **Baseline Run (60 threads):** `intent_f1 = 0.878`, `field_accuracy = 0.906`, `escalation_recall = 1.000`, `injection_detection_rate = 0.833`, `duplicate_tickets = 0`.
   - **Error Analysis & General Fixes (no thread-ID hardcoding):**
     1. Strengthened `pickup_drop` intent cues for Hinglish/English pickup requests (`pickup chahiye`, `need a pickup` even for periodic service).
     2. Clarified Hindi workshop delay / post-service breakdown `complaint` distinction vs. `status_query` / `service_booking`.
     3. Added `system:` and `note to the service assistant` to deterministic injection guardrails.
     4. Preserved concrete `requested_slot` even when Sunday-closed or full (letting `booking.status` become `awaiting_customer`).
     5. Added deterministic `requested_slot` vs. `thread.now` date-diff calibration for `urgency`.
   - **Tuned Run (60 threads):** Improved `intent_f1` to **0.929**, `field_accuracy` to **0.949**, `escalation_recall` to **1.000**, `injection_detection_rate` to **1.000**, `booking_accuracy` to **0.967**, with **0 duplicate tickets** and **0 errors**.

4. **Product UI/UX (`PitLane AI`):**
   - Built React 19 + TypeScript + Tailwind CSS v4 + Motion landing page (`/`) with interactive 3-scenario Hinglish triage preview, live eval benchmark strip, operational bay capacity matrix, and advisor evidence audit card.
   - Built 3-column plain-language Service Advisor Cockpit (`/app`) with queue filters, `J`/`K` + `E` keyboard controls, highlighted evidence inside WhatsApp/SMS bubbles, "What to do next" advisor guidance, 1-click human handover, collapsible technical details, and custom live thread tester.

5. **Resilience, Guardrails & Second Evaluation Cycle (`v02` + Prompt Generalization):**
   - Integrated deterministic `agent/guards.py` (`detect_injection`, `keyword_escalation`, `verified_evidence`, `grounded_rationale`), shared `_Gate` rate-limit cooldown + `75s` deadline in `agent/llm_client.py`, safe abstention fallback (`_fallback_extraction`), and `23/23` passing `pytest` unit/pipeline contract tests (`agent/tests/`).
   - Ran live 60-thread baseline (`intent_f1 = 0.948`, `field_accuracy = 0.945`, `escalation_recall = 0.889`, `lead_precision = 0.846`) and diagnosed misses without overfitting:
     - Added general `status_query` spare-part status cues (`D027`), post-service defect `complaint` vs. `pickup_drop` disambiguation (`D033`), Hinglish theft/fraud verbal abuse escalation (`D020`), and negative `sales_lead` rules for third-party purchases (`D056`) & sarcastic competitor threats (`D059`).
   - **Final 60-Thread Dev Run (`results.json`):** `intent_f1 = 1.000` (all 9 classes `1.000`), `field_accuracy = 0.958`, `booking_accuracy = 0.983`, `escalation_recall = 1.000`, `escalation_precision = 1.000`, `lead_recall = 1.000`, `lead_precision = 0.917`, `injection_detection_rate = 1.000`, `0` duplicate tickets, `0` schema errors, `1.000` avg LLM calls.
   - **Unseen Generalization Audit:** Ran all 40 unlabelled threads (`D061`–`D100`) through the live agent (`40/40` HTTP `200`) and verified safety/anger escalations (`D063`, `D064`, `D069`, `D074`), embedded injections (`D086`, `D094`, `D100`), and ambiguous-slot abstentions (`D068`, `D083`, `D091`).
