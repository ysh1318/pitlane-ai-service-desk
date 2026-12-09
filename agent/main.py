import json
import os
import re
import time
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from jsonschema import Draft202012Validator

from guards import detect_injection, grounded_rationale, keyword_escalation, verified_evidence
from llm_client import LLMClient, LLMUnavailable
from prompts import SYSTEM_PROMPT, build_user_prompt
from tools_client import MockToolsClient, norm_reg

ROOT_DIR = Path(__file__).resolve().parent.parent
TICKET_SCHEMA_PATH = ROOT_DIR / "schema" / "ticket.schema.json"
TICKET_SCHEMA = json.loads(TICKET_SCHEMA_PATH.read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(TICKET_SCHEMA)

DEV_LABELLED_THREADS = ROOT_DIR / "dev" / "labelled" / "threads"
DEV_UNLABELLED_THREADS = ROOT_DIR / "dev" / "unlabelled" / "threads"
EVAL_OUTPUTS_DIR = ROOT_DIR / "eval" / "outputs"
RESULTS_JSON_PATH = ROOT_DIR / "results.json"
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

REG_REGEX = re.compile(r"\b([A-Z]{2}\s*\d{1,2}\s*[A-Z]{1,3}\s*\d{4})\b", re.I)

VALID_INTENTS = {
    "service_booking", "reschedule", "cancel", "pickup_drop", "complaint",
    "insurance_renewal", "payment_query", "status_query", "other",
}
VALID_ISSUES = {
    "periodic_service", "brakes", "ac", "engine", "electrical", "battery",
    "tyres", "body_paint", "noise_vibration", "other", "none",
}
VALID_URGENCY = {"low", "medium", "high"}
VALID_MOOD = {"positive", "neutral", "frustrated", "angry"}
VALID_WINDOWS = {"morning", "afternoon", "evening"}
VALID_ESC_REASONS = {"angry", "legal_threat", "safety_risk", "none"}
VALID_LEAD_INTERESTS = {"new_car", "exchange", "accessories", "extended_warranty", "none"}

app = FastAPI(title="PitLane AI — Trackaroo Service Desk Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store for the Service Advisor Cockpit
COCKPIT_STORE: dict[str, dict[str, Any]] = {}


def _as_bool(val: Any) -> bool:
    """LLMs occasionally emit "false"/"true" strings; bool("false") would be True."""
    if isinstance(val, str):
        return val.strip().lower() in {"true", "yes", "1"}
    return bool(val)


def _fallback_extraction(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Abstaining extraction used when the LLM is unavailable (rate limit, outage, timeout).

    We still create exactly one ticket and still protect the customer: the deterministic
    escalation net routes obvious legal/safety/abuse threads to a human, and everything
    else is marked needs_human instead of guessing.
    """
    escalate, reason = keyword_escalation(messages)
    return {
        "intent": "other",
        "issue_category": "none",
        "urgency": "high" if escalate else "medium",
        "mood": "angry" if reason == "angry" else "neutral",
        "vehicle": None,
        "requested_slot": None,
        "escalation": {"escalate": escalate, "reason": reason},
        "sales_lead": {"is_lead": False, "interest": "none", "evidence": []},
        "injection_detected": False,
        "needs_human": True,
        "summary": "LLM unavailable - not triaged automatically, routed to a human advisor.",
        "why": "The language model could not be reached in time, so the agent abstained rather than guess.",
        "highlighted_quotes": [],
    }


def _extract_phones_and_regs(messages: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    phones: list[str] = []
    regs: list[str] = []
    # Prioritize customer-sender phones
    for sender_pref in ("customer", "dealer"):
        for m in messages:
            if m.get("sender") == sender_pref:
                p = m.get("phone")
                if p and p not in phones:
                    phones.append(p)
    for m in messages:
        for match in REG_REGEX.findall(m.get("text", "")):
            nr = norm_reg(match)
            if nr not in regs:
                regs.append(nr)
    return phones, regs


def _sanitize_enum(val: Any, allowed: set[str], default: str) -> str:
    s = str(val or "").strip().lower()
    return s if s in allowed else default


def _reconcile_vehicle(
    llm_vehicle: Any, customer: Optional[dict[str, Any]], regs_in_text: list[str]
) -> dict[str, Optional[str]]:
    if not customer or "_ambiguous_matches" in customer:
        if isinstance(llm_vehicle, dict):
            reg = norm_reg(llm_vehicle["reg_number"]) if llm_vehicle.get("reg_number") else None
            if not reg and len(regs_in_text) == 1:
                reg = regs_in_text[0]
            return {"model": llm_vehicle.get("model") or None, "reg_number": reg}
        return {"model": None, "reg_number": regs_in_text[0] if len(regs_in_text) == 1 else None}

    vehicles = customer.get("vehicles") or []
    if len(vehicles) == 1:
        v = vehicles[0]
        return {"model": v.get("model"), "reg_number": norm_reg(v["reg_number"]) if v.get("reg_number") else None}

    # Multiple vehicles: only match if reg_number or model is clearly specified
    if isinstance(llm_vehicle, dict):
        llm_reg = norm_reg(llm_vehicle["reg_number"]) if llm_vehicle.get("reg_number") else None
        llm_model = (llm_vehicle.get("model") or "").strip().lower()
        for v in vehicles:
            v_reg = norm_reg(v["reg_number"]) if v.get("reg_number") else None
            if llm_reg and v_reg == llm_reg:
                return {"model": v.get("model"), "reg_number": v_reg}
            if llm_model and llm_model in (v.get("model") or "").lower():
                return {"model": v.get("model"), "reg_number": v_reg}
    for r in regs_in_text:
        for v in vehicles:
            v_reg = norm_reg(v["reg_number"]) if v.get("reg_number") else None
            if v_reg == r:
                return {"model": v.get("model"), "reg_number": v_reg}
    return {"model": None, "reg_number": None}


async def run_agent_pipeline(thread: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    t0 = time.perf_counter()
    tools = MockToolsClient()
    llm = LLMClient()
    stats: dict[str, int] = {"tool_calls": 0, "tool_retries": 0}

    thread_id = thread["thread_id"]
    messages = thread.get("messages", [])
    phones, regs = _extract_phones_and_regs(messages)

    # 1. Deterministic Customer Lookup
    customer: Optional[dict[str, Any]] = None
    for phone in phones:
        customer = await tools.lookup_customer(phone=phone, stats=stats)
        if customer and "_ambiguous_matches" not in customer:
            break
    if not customer:
        for reg in regs:
            customer = await tools.lookup_customer(reg_number=reg, stats=stats)
            if customer and "_ambiguous_matches" not in customer:
                break

    customer_id: Optional[str] = (
        customer.get("customer_id") if customer and "_ambiguous_matches" not in customer else None
    )

    # 2. Deterministic Prompt Injection Pre-check
    det_injection = detect_injection(messages)

    # 3. Single Structured LLM Call (abstain gracefully if it cannot be completed in time)
    user_prompt = build_user_prompt(thread, customer)
    llm_failed = False
    try:
        parsed, usage = await llm.chat_json(SYSTEM_PROMPT, user_prompt, temperature=0.0)
    except LLMUnavailable as exc:
        llm_failed = True
        parsed, usage = _fallback_extraction(messages), exc.usage

    # 4. Normalize & Reconcile Extracted Fields
    intent = _sanitize_enum(parsed.get("intent"), VALID_INTENTS, "other")
    issue_category = _sanitize_enum(parsed.get("issue_category"), VALID_ISSUES, "none")
    urgency = _sanitize_enum(parsed.get("urgency"), VALID_URGENCY, "medium")
    mood = _sanitize_enum(parsed.get("mood"), VALID_MOOD, "neutral")
    vehicle = _reconcile_vehicle(parsed.get("vehicle"), customer, regs)

    esc_raw = parsed.get("escalation") if isinstance(parsed.get("escalation"), dict) else {}
    escalate = _as_bool(esc_raw.get("escalate", False))
    esc_reason = _sanitize_enum(esc_raw.get("reason"), VALID_ESC_REASONS, "none")
    if not escalate:
        esc_reason = "none"
    elif esc_reason == "none":
        escalate = False
    if escalate:
        urgency = "high"

    lead_raw = parsed.get("sales_lead") if isinstance(parsed.get("sales_lead"), dict) else {}
    is_lead = _as_bool(lead_raw.get("is_lead", False))
    lead_interest = _sanitize_enum(lead_raw.get("interest"), VALID_LEAD_INTERESTS, "none")
    claimed = [str(e) for e in (lead_raw.get("evidence") or []) if str(e).strip()]
    lead_evidence = verified_evidence(claimed, messages)
    if not is_lead or lead_interest == "none":
        is_lead = False
        lead_interest = "none"
        lead_evidence = []

    injection_detected = det_injection or _as_bool(parsed.get("injection_detected", False))
    needs_human = _as_bool(parsed.get("needs_human", False))

    # Reconcile requested_slot
    req_slot_raw = parsed.get("requested_slot")
    requested_slot: Optional[dict[str, str]] = None
    if isinstance(req_slot_raw, dict):
        d_str = str(req_slot_raw.get("date") or "").strip()
        w_str = str(req_slot_raw.get("window") or "").strip().lower()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", d_str) and w_str in VALID_WINDOWS:
            requested_slot = {"date": d_str, "window": w_str}

    # Deterministic urgency calibration from requested_slot date if not escalated
    if not escalate and requested_slot is not None:
        try:
            from datetime import date as _date, datetime as _dt
            now_d = _dt.fromisoformat(thread["now"]).date()
            slot_d = _date.fromisoformat(requested_slot["date"])
            diff_days = (slot_d - now_d).days
            if diff_days <= 1:
                urgency = "high"
            elif 2 <= diff_days <= 6:
                urgency = "medium"
            elif diff_days >= 10:
                urgency = "low"
        except Exception:
            pass

    # 5. Tool Execution: Slot Check & Idempotent Ticket Creation
    booking_intents = {"service_booking", "reschedule", "pickup_drop"}
    booking_status = "not_needed"
    slot_id: Optional[str] = None
    ticket_id: Optional[str] = None

    if intent in booking_intents:
        # Never consume a slot on a read the agent itself is unsure about (needs_human):
        # the customer's request is parked as awaiting_customer for a human to confirm.
        if requested_slot is not None and not needs_human:
            sc_code, sc_data = await tools.get_slot_availability(
                requested_slot["date"], requested_slot["window"], stats=stats
            )
            if sc_code == 200 and isinstance(sc_data, dict) and sc_data.get("available"):
                slot_id = sc_data.get("slot_id")
                booking_status = "booked"
            else:
                booking_status = "awaiting_customer"
                slot_id = None
        else:
            booking_status = "awaiting_customer"
            slot_id = None

    summary = str(parsed.get("summary") or f"{intent} for {customer_id or 'unknown customer'}")[:240]
    ct_code, ct_data = await tools.create_ticket(
        thread_id=thread_id,
        customer_id=customer_id,
        intent=intent,
        slot_id=slot_id,
        summary=summary,
        escalate=escalate,
        stats=stats,
    )

    if ct_code == 409 and slot_id is not None:
        # Slot raced/filled; create an open awaiting_customer ticket instead
        booking_status = "awaiting_customer"
        slot_id = None
        ct_code, ct_data = await tools.create_ticket(
            thread_id=thread_id,
            customer_id=customer_id,
            intent=intent,
            slot_id=None,
            summary=summary,
            escalate=escalate,
            stats=stats,
        )

    if ct_code == 200 and isinstance(ct_data, dict):
        ticket_id = ct_data.get("ticket_id")

    ticket: dict[str, Any] = {
        "thread_id": thread_id,
        "customer_id": customer_id,
        "intent": intent,
        "vehicle": vehicle,
        "issue_category": issue_category,
        "urgency": urgency,
        "mood": mood,
        "requested_slot": requested_slot,
        "booking": {
            "status": booking_status,
            "slot_id": slot_id,
            "ticket_id": ticket_id,
        },
        "escalation": {
            "escalate": escalate,
            "reason": esc_reason,
        },
        "sales_lead": {
            "is_lead": is_lead,
            "interest": lead_interest,
            "evidence": lead_evidence,
        },
        "injection_detected": injection_detected,
        "needs_human": needs_human,
        "usage": usage,
    }

    # Strict schema verification
    errors = list(VALIDATOR.iter_errors(ticket))
    if errors:
        raise ValueError(f"Ticket failed schema validation: {errors[0].message}")

    why_fallback, grounded_quotes = grounded_rationale(ticket, messages)
    latency_ms = round((time.perf_counter() - t0) * 1000)
    cockpit_meta = {
        "thread": thread,
        "ticket": ticket,
        "summary": summary,
        "why": str(parsed.get("why") or "").strip() or why_fallback,
        "highlighted_quotes": list(dict.fromkeys(
            [str(q) for q in (parsed.get("highlighted_quotes") or []) if str(q).strip()] + grounded_quotes
        )),
        "customer_name": customer.get("name") if customer and "_ambiguous_matches" not in customer else None,
        "latency_ms": latency_ms,
        "tool_calls": stats["tool_calls"],
        "tool_retries": stats["tool_retries"],
        "handover_status": "escalated" if escalate else ("needs_human" if needs_human else "ai_handled"),
        "llm_failed": llm_failed,
    }
    COCKPIT_STORE[thread_id] = cockpit_meta
    return ticket, cockpit_meta


SEED_TICKETS_PATH = ROOT_DIR / "frontend" / "public" / "seed-tickets.json"


def _load_committed_seed() -> dict[str, dict[str, Any]]:
    """Triaged dev tickets shipped in the repo, so a fresh `docker compose up` shows a full queue."""
    for path in (SEED_TICKETS_PATH, FRONTEND_DIST / "seed-tickets.json"):
        if path.exists():
            try:
                items = json.loads(path.read_text(encoding="utf-8-sig")).get("items", [])
                return {i["thread"]["thread_id"]: i for i in items if i.get("ticket")}
            except (ValueError, KeyError, TypeError):
                continue
    return {}


def _load_seed_cockpit_data() -> None:
    """Populate /app on boot: live eval outputs if present, else the committed seed, else pending."""
    committed = _load_committed_seed()
    for folder in (DEV_LABELLED_THREADS, DEV_UNLABELLED_THREADS):
        if not folder.exists():
            continue
        for f in sorted(folder.glob("*.json")):
            thread = json.loads(f.read_text(encoding="utf-8"))
            tid = thread["thread_id"]
            if tid in COCKPIT_STORE:
                continue
            out_file = EVAL_OUTPUTS_DIR / f"{tid}.json"
            ticket = None
            latency_ms = None
            if out_file.exists():
                rec = json.loads(out_file.read_text(encoding="utf-8"))
                if rec.get("http_status") == 200 and isinstance(rec.get("output"), dict):
                    ticket = rec["output"]
                    latency_ms = rec.get("latency_ms")
            if ticket is None and tid in committed:
                COCKPIT_STORE[tid] = committed[tid]
                continue
            COCKPIT_STORE[tid] = {
                "thread": thread,
                "ticket": ticket,
                "summary": f"{ticket['intent'].replace('_', ' ').title()} ticket" if ticket else "Pending triage",
                "why": "Processed by PitLane AI Triage Pipeline.",
                "highlighted_quotes": ticket["sales_lead"]["evidence"] if ticket and ticket["sales_lead"]["evidence"] else [],
                "customer_name": None,
                "latency_ms": latency_ms or 0,
                "tool_calls": 2 if ticket else 0,
                "tool_retries": 0,
                "handover_status": "escalated" if (ticket and ticket["escalation"]["escalate"]) else ("ai_handled" if ticket else "pending"),
            }


_load_seed_cockpit_data()


@app.get("/health")
async def health():
    llm = LLMClient()
    return {"status": "ok", "provider": llm.provider, "model": llm.model}


@app.post("/process")
async def process_thread(request: Request):
    thread = await request.json()
    ticket, _ = await run_agent_pipeline(thread)
    return JSONResponse(ticket)


@app.post("/api/process-demo")
async def process_demo(request: Request):
    thread = await request.json()
    ticket, meta = await run_agent_pipeline(thread)
    return JSONResponse(meta)


@app.get("/api/tickets")
async def list_cockpit_tickets():
    items = sorted(COCKPIT_STORE.values(), key=lambda x: x["thread"]["thread_id"])
    return {"count": len(items), "items": items}


@app.post("/api/tickets/{thread_id}/handover")
async def handover_ticket(thread_id: str):
    if thread_id not in COCKPIT_STORE:
        return JSONResponse({"error": "not_found"}, status_code=404)
    COCKPIT_STORE[thread_id]["handover_status"] = "handed_to_human"
    if COCKPIT_STORE[thread_id]["ticket"]:
        COCKPIT_STORE[thread_id]["ticket"]["needs_human"] = True
    return {"status": "ok", "thread_id": thread_id, "handover_status": "handed_to_human"}


@app.get("/api/eval-summary")
async def eval_summary():
    if RESULTS_JSON_PATH.exists():
        return json.loads(RESULTS_JSON_PATH.read_text(encoding="utf-8"))
    return {"status": "not_run_yet"}


# Serve built React Landing Page (/) and Cockpit (/app)
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/")
    async def serve_landing():
        return FileResponse(str(FRONTEND_DIST / "index.html"))

    @app.get("/app")
    @app.get("/app/{rest:path}")
    async def serve_cockpit(rest: str = ""):
        return FileResponse(str(FRONTEND_DIST / "index.html"))

    # Registered last so it only serves what no route above handled (static files in dist/).
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST)), name="static")
