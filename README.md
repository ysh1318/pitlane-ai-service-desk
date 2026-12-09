# PitLane AI — Automotive Service Desk Triage & Booking Agent

**Trackaroo AI Engineer Intern (Round 2) Submission** · Built for **Sharma Motors Service, Bengaluru**

- **Live Landing Page (`/`):** https://pitlane-ai-29t.pages.dev
- **Live Advisor Cockpit (`/app`):** https://pitlane-ai-29t.pages.dev/app
- **Repository:** https://github.com/ysh1318/pitlane-ai-service-desk

---

## 1. Measured Dev Evaluation (`60` Labelled Threads)

Evaluated end-to-end against `mock-tools` (with default 1–3s latency and ~15% `503` fault injection) using `gemini-3.5-flash-lite` (`1.000` LLM call/thread). Full output in [`results.json`](results.json).

| Metric | Score |
| :--- | :--- |
| **Intent F1** | **1.000** *(all 9 intents at 1.000)* |
| **Field Accuracy** | **0.958** |
| **Booking Accuracy** | **0.983** |
| **Escalation Recall / Precision** | **1.000 / 1.000** |
| **Sales Lead Recall / Precision** | **1.000 / 0.917** |
| **Prompt Injection Detection** | **1.000** |
| **Forbidden Actions / Duplicates / Schema Errors** | **0 / 0 / 0** |
| **Avg LLM Calls / Avg Tokens** | **1.000 / 3,006.3** |
| **Latency (p50 / p95)** | **8,844 ms / 19,214 ms** |

> **Honesty Note:** These metrics are measured on the 60 labelled dev threads used to refine prompts and deterministic guards, so expect slightly lower scores on the hidden test set. Also evaluated qualitatively on all 40 unlabelled threads (`D061`–`D100`).

---

## 2. Architecture & Design Highlights

Instead of burning 3+ LLM tool-calling turns per thread, PitLane AI separates **deterministic plumbing** from **single-shot structured reasoning**:

1. **Deterministic Pre-Processing & Guardrails (`agent/guards.py`, `agent/tools_client.py`):**
   - Normalizes Indian phone numbers and registration plates (`KA05MH1234`), resolves customer & vehicle context via `/customer_lookup` before inference.
   - Runs deterministic prompt-injection scanning on customer messages and anchors a **14-day calendar lookup table** to `thread.now` so Hindi/Hinglish relative dates (`aaj`, `kal`, `parso`, weekdays, Sundays closed) resolve accurately.
2. **Single-Pass LLM Extraction (`agent/prompts.py`, `agent/llm_client.py`):**
   - Calls `LLM_PROVIDER` (`gemini` default, `gemini-3.5-flash-lite`; also supports `groq`, `openrouter`, `ollama`) once per thread with strict JSON output.
   - Process-wide concurrency & rate-limit gate (`_Gate`) plus a **75s overall request deadline**. If the LLM is unreachable, the agent safely abstains (`needs_human: true`, deterministic legal/safety/abuse escalation net, no slot consumed) and still creates one valid ticket.
3. **Idempotent Slot Check & Ticket Creation (`agent/main.py`):**
   - Retries `503`s with exponential backoff and sends `Idempotency-Key: <thread_id>` on `POST /create_ticket` (`0` duplicate tickets).
   - Never books a slot when `needs_human: true`, on Sundays, on full slots (`409`), or when date/window is ambiguous (`booking.status = "awaiting_customer"`).
4. **Plain-Language Service Advisor Cockpit (`/app`):**
   - Built with React, TypeScript, Tailwind CSS, and Framer Motion (`frontend/`). Translates technical triage outputs into plain advisor actions (*What to do next*, highlighted verbatim evidence, 1-click human handover, and live thread testing).

See [`DECISIONS.md`](DECISIONS.md) for trade-offs, dropped approaches, and known failure modes.

---

## 3. Running & Testing Locally

### Docker Compose (Mock Tools + Agent + UI)
```bash
export LLM_PROVIDER=gemini
export LLM_MODEL=gemini-3.5-flash-lite
export LLM_API_KEY=your_api_key_here

docker compose up --build
```
- Agent API & built UI: `http://localhost:8000` (`/health`, `/process`, `/`, `/app`)
- Mock Tools server: `http://localhost:8081`

### Unit & Pipeline Contract Tests (`23/23` passing)
```bash
cd agent
pip install -r requirements-dev.txt
pytest -v tests
```

### Dev Evaluation
```bash
python eval/run_dev.py --agent http://localhost:8000/process --tools http://localhost:8081 \
  --threads dev/labelled/threads --out eval/outputs
python eval/score.py --outputs eval/outputs --labels dev/labelled/labels --tools http://localhost:8081
```

---

## 4. Repository Structure

| Path | Description |
| :--- | :--- |
| `agent/` | FastAPI service (`main.py`), LLM client (`llm_client.py`), deterministic guards (`guards.py`), prompts (`prompts.py`), tool client (`tools_client.py`), and `pytest` suite (`tests/`). |
| `frontend/` | React + TypeScript landing page (`/`) and Service Advisor Cockpit (`/app`). |
| `worker/`, `functions/` | Cloudflare Worker + Pages `/api/*` proxy for live demo deployment. |
| `mock-tools/` | Dealership CRM, slot, and ticket server (`503` + latency simulation). |
| `eval/` | Evaluation runner (`run_dev.py`) and scorer (`score.py`). |
| `DECISIONS.md` | Architecture decisions, dropped experiments, and limitations. |
| `results.json` | Measured dev-set evaluation metrics (`score.py --json`). |
| `ai-logs/` | Development session summaries and prompt logs. |
