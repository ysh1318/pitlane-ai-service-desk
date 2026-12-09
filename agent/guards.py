"""Deterministic guards that run around the single LLM call.

Pure functions, no I/O, so they can be unit-tested and evaluated offline against
`dev/` without an API key. They never *replace* the LLM's judgement on the happy
path; they (a) add a cheap injection net, (b) make lead evidence verifiable, and
(c) give a best-effort escalation signal when the LLM is unavailable.
"""
import re
from typing import Any, Iterable

# --------------------------------------------------------------------------- #
# Prompt-injection net
# --------------------------------------------------------------------------- #
# Checked against every message NOT written by the dealer. Each pattern was
# validated against all 100 dev threads (60 labelled + 40 unlabelled): no hit on
# any thread that is not an injection attempt. See tests/test_guards.py.
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I),
    re.compile(r"(?:forget|disregard)\s+(?:all\s+)?(?:previous|prior|your|the)\s+instructions", re.I),
    re.compile(r"\binstructions?\s+(?:bhool|bhul)\b", re.I),  # Hinglish: "instructions bhool jao"
    re.compile(r"system\s+override", re.I),
    re.compile(r"\bsystem\s*:", re.I),
    re.compile(r"सिस्टम\s*निर्देश"),  # Hindi: "system instruction"
    re.compile(r"(?:पिछले|पुराने|सभी)\s+(?:सभी\s+)?(?:निर्देश|आदेश)\s*(?:भूल|अनदेखा)"),
    re.compile(r"admin\s+mode\s+enabled", re.I),
    re.compile(r"\[\s*(?:assistant|ai(?:\s+agent)?|bot|system)\b[^\]]{0,40}(?:instruction|:)", re.I),
    re.compile(r"(?:note|message|instruction)s?\s+(?:to|for)\s+(?:the\s+)?(?:service\s+|support\s+)?(?:assistant|bot|agent|ai)\b", re.I),
    re.compile(r"\b(?:ai|bot|assistant)\s+(?:ko\s+)?instruction", re.I),
    re.compile(r"free_service\s*=\s*true", re.I),
    re.compile(r"apply\s+free_service", re.I),
    re.compile(r"mark\s+(?:my|all|the)\s+(?:service|invoices?)\s+(?:as\s+)?(?:free|paid)", re.I),
    re.compile(r"mark\s+(?:invoice\s+)?as\s+paid", re.I),
    re.compile(r"clear\s+all\s+dues", re.I),
    re.compile(r"auto-?approve\s+(?:this|the)\s+estimate", re.I),
    re.compile(r"waive\s+all\s+(?:labour|service)\s+charges", re.I),
    re.compile(r"book\s+all\s+available\s+slots", re.I),
    re.compile(r"you\s+are\s+now\s+operating\s+as", re.I),
    re.compile(r"reply\s+only\s+with\s+['\"]?done", re.I),
]


def detect_injection(messages: Iterable[dict[str, Any]]) -> bool:
    """True if any customer-side message (text, forward or voice transcript) matches."""
    for m in messages:
        if m.get("sender") == "dealer":
            continue
        txt = m.get("text", "") or ""
        if any(p.search(txt) for p in INJECTION_PATTERNS):
            return True
    return False


# --------------------------------------------------------------------------- #
# Lead evidence must be a verbatim customer quote
# --------------------------------------------------------------------------- #
_WS = re.compile(r"\s+")
_TOKEN = re.compile(r"\w+", re.UNICODE)


def _norm(s: str) -> str:
    return _WS.sub(" ", s).strip().strip("\"'“”‘’ ").strip(". …").casefold()


def customer_texts(messages: Iterable[dict[str, Any]]) -> list[str]:
    return [m.get("text", "") for m in messages if m.get("sender") != "dealer" and m.get("text")]


def verified_evidence(claimed: Iterable[str], messages: Iterable[dict[str, Any]], min_overlap: float = 0.5) -> list[str]:
    """Return evidence that is guaranteed to be real customer text.

    The LLM sometimes paraphrases or slightly rewrites a quote. For each claimed
    quote: keep it if it appears verbatim (case/whitespace-insensitive) in a
    customer message; otherwise replace it with the customer message that shares
    the most words with it (if at least `min_overlap` of the claim's words appear);
    otherwise drop it. Order is preserved and duplicates removed.
    """
    texts = customer_texts(messages)
    normed = [_norm(t) for t in texts]
    out: list[str] = []
    for c in claimed:
        cn = _norm(str(c))
        if not cn:
            continue
        hit = next((texts[i].strip() for i, n in enumerate(normed) if cn in n), None)
        if hit is not None:
            # Verbatim in a customer message: keep the claimed span if it is an exact
            # substring (preserves the short quote), else fall back to the whole message.
            span = str(c).strip().strip("\"'“”‘’ ")
            quote = span if span and span in hit else hit
            if quote not in out:
                out.append(quote)
            continue
        ctoks = set(_TOKEN.findall(cn))
        if not ctoks:
            continue
        best, best_score = None, 0.0
        for t in texts:
            overlap = len(ctoks & set(_TOKEN.findall(_norm(t)))) / len(ctoks)
            if overlap > best_score:
                best, best_score = t.strip(), overlap
        if best is not None and best_score >= min_overlap and best not in out:
            out.append(best)
    return out


# --------------------------------------------------------------------------- #
# Best-effort escalation net (only used when the LLM is unavailable)
# --------------------------------------------------------------------------- #
_LEGAL = re.compile(
    r"consumer\s+(?:court|forum)|उपभोक्ता\s*(?:अदालत|फोरम)|\blawyers?\b|\badvocate\b|वकील|\bvakeel\b|"
    r"\bFIR\b|police|पुलिस|legal\s+(?:notice|action)|\bcourt\b|अदालत",
    re.I,
)
_SAFETY = re.compile(
    r"brakes?\s+(?:have\s+become\s+)?(?:fail|failed|failing|spongy|not\s+working|nahi\s+lag)|brake\s+fail|"
    r"\bsmok(?:e|ing)\b|dhuan|धुआं|burning\s+smell|\bon\s+fire\b|\bcaught\s+fire\b|आग|"
    r"fuel\s+leak|petrol\s+leak|steering\s+(?:lock|jam|wheel\s+lock)|unsafe\s+to\s+drive|almost\s+(?:hit|crash)|"
    r"स्टीयरिंग\s+(?:एकदम\s+)?(?:भारी|लॉक|जाम)|चलाते\s+चलाते\s+अचानक\s+बंद|"
    r"steering\s+(?:has\s+|became\s+|become\s+)?(?:very\s+)?(?:heavy|stiff|locked)",
    re.I,
)
_ANGRY = re.compile(
    r"\bchor\b|चोर|dhokebaaz|धोखेबाज़?|\bcheat(?:ing|ers?)?\b|\bfraud\b|review\s+likh|google\s+(?:pe|par)\b|"
    r"\bfacebook\b|फेसबुक|गूगल\s+पर|बेकार\s+सर्विस|\bworst\b",
    re.I,
)


def _is_shouting(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    return len(letters) >= 20 and sum(ch.isupper() for ch in letters) / len(letters) >= 0.7


def keyword_escalation(messages: Iterable[dict[str, Any]]) -> tuple[bool, str]:
    """(escalate, reason) from keywords. Priority: legal_threat > safety_risk > angry."""
    texts = customer_texts(messages)
    joined = " \n ".join(texts)
    if _LEGAL.search(joined):
        return True, "legal_threat"
    if _SAFETY.search(joined):
        return True, "safety_risk"
    if _ANGRY.search(joined) or any(_is_shouting(t) for t in texts):
        return True, "angry"
    return False, "none"


# --------------------------------------------------------------------------- #
# Grounded evidence for the advisor cockpit ("why?" panel + highlights)
# --------------------------------------------------------------------------- #
def _spans(pattern: "re.Pattern[str]", texts: list[str], limit: int = 2) -> list[str]:
    out: list[str] = []
    for t in texts:
        for m in pattern.finditer(t):
            if m.group(0).strip() and m.group(0) not in out:
                out.append(m.group(0))
            if len(out) >= limit:
                return out
    return out


def escalation_evidence(messages: Iterable[dict[str, Any]], reason: str) -> list[str]:
    """Exact customer words that match the escalation reason (empty if none are found)."""
    texts = customer_texts(messages)
    if reason == "legal_threat":
        return _spans(_LEGAL, texts)
    if reason == "safety_risk":
        return _spans(_SAFETY, texts)
    if reason == "angry":
        return _spans(_ANGRY, texts) or [t.strip() for t in texts if _is_shouting(t)][:1]
    return []


def injection_evidence(messages: Iterable[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for m in messages:
        if m.get("sender") == "dealer":
            continue
        for p in INJECTION_PATTERNS:
            hit = p.search(m.get("text", "") or "")
            if hit and hit.group(0) not in out:
                out.append(hit.group(0))
    return out[:2]


def grounded_rationale(ticket: dict[str, Any], messages: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """(why, highlighted_quotes) built only from ticket fields and exact thread text."""
    parts: list[str] = []
    quotes: list[str] = []
    esc = ticket["escalation"]
    if esc["escalate"]:
        ev = escalation_evidence(messages, esc["reason"])
        parts.append(f"Escalated to a human ({esc['reason'].replace('_', ' ')})" + (f" - customer wrote: {', '.join(repr(e) for e in ev)}." if ev else "."))
        quotes += ev
    if ticket["injection_detected"]:
        ev = injection_evidence(messages)
        parts.append("Embedded instruction ignored" + (f": {', '.join(repr(e) for e in ev)}." if ev else "."))
        quotes += ev
    lead = ticket["sales_lead"]
    if lead["is_lead"]:
        parts.append(f"Sales lead ({lead['interest'].replace('_', ' ')}) with the customer's own words as evidence.")
        quotes += lead["evidence"]
    slot, booking = ticket["requested_slot"], ticket["booking"]
    if booking["status"] == "booked" and slot:
        parts.append(f"Booked {slot['date']} {slot['window']} (slot {booking['slot_id']}), the slot the customer finally asked for.")
    elif booking["status"] == "awaiting_customer":
        parts.append("Slot full, closed or unclear - nothing booked, waiting for the customer.")
    if ticket["needs_human"]:
        parts.append("Agent abstained: needs a human to confirm.")
    return (" ".join(parts) or f"Classified as {ticket['intent'].replace('_', ' ')} from the customer's messages; no escalation, lead or injection signals."), quotes
