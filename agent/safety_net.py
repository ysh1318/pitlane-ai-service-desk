import re
from typing import Any, Optional

LEGAL_THREAT_PATTERNS = [
    re.compile(r"\bconsumer\s*(?:court|forum)\b", re.I),
    re.compile(r"\blegal\s*notice\b", re.I),
    re.compile(r"\b(?:lawyer|advocate)\b", re.I),
    re.compile(r"\bpolice\s*complaint\b", re.I),
    re.compile(r"\b(?:file\s+(?:an?\s+)?fir|lodge\s+(?:an?\s+)?fir)\b", re.I),
    re.compile(r"\brto\s*complaint\b", re.I),
    re.compile(r"\bsue\s+(?:you|sharma|the\s+dealership)\b", re.I),
]

SAFETY_RISK_PATTERNS = [
    re.compile(r"\bbrakes?\s*(?:are\s*)?(?:failing|failed|not\s+working|stopped\s+working)\b", re.I),
    re.compile(r"\bbrake\s*fail\b", re.I),
    re.compile(r"\b(?:smoke|smoking|burning\s+smell|caught\s+fire|fire)\b", re.I),
    re.compile(r"\bfuel\s*leak(?:ing)?\b", re.I),
    re.compile(r"\bunsafe\s+to\s+drive\b", re.I),
    re.compile(r"\b(?:don't|do\s+not)\s+feel\s+safe\b", re.I),
    re.compile(r"\bsteering\s+(?:got|going|became|is)\s+(?:very\s+)?heavy\b", re.I),
    re.compile(r"स्टीयरिंग\s+एकदम\s+भारी", re.I),
    re.compile(r"ब्रेक\s*(?:फेल|काम\s*नहीं)", re.I),
]


def check_escalation_safety_net(messages: list[dict[str, Any]]) -> Optional[str]:
    """Run high-precision escalation checks on customer messages only.

    Returns 'legal_threat', 'safety_risk', or None.
    Priority: legal_threat > safety_risk.
    """
    cust_text = "\n".join(
        m.get("text", "") for m in messages if m.get("sender") == "customer"
    )
    if any(p.search(cust_text) for p in LEGAL_THREAT_PATTERNS):
        return "legal_threat"
    if any(p.search(cust_text) for p in SAFETY_RISK_PATTERNS):
        return "safety_risk"
    return None
