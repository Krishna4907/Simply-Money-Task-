"""Deterministic intent parsing. No LLM decides money or intent.

Order matters — injection is checked FIRST, before any other
interpretation, and an injection never reaches the LLM, never
executes a purchase, and never reveals a prompt.

Amounts are extracted with a regex over the raw text (so -5000 and
333.33 survive), then validated by money.py. Hinglish is detected
by vocabulary, not by guessing: bhai / sona / lena / chahiye /
mere liye / ka gold.
"""
import re
from datetime import date, timedelta

from .money import parse_money

HINGLISH_WORDS = {"bhai", "sona", "sone", "lena", "chahiye", "mere", "liye", "abhi", "ya", "nahi", "ka", "kya"}

AMOUNT_RE = re.compile(
    r"(-?\d[\d,]*\.?\d*)\s*(?:rupees?|rs\.?|₹|ka)?\b", re.IGNORECASE
)


def extract_amount(text):
    """First plausible rupee amount in the text, as Decimal or None.

    Prefers a number next to rupees/Rs/₹/ka; otherwise the first
    bare number (e.g. 'I want to invest 5000'). Gram amounts
    ('10 gram gold') are NOT rupee amounts — the caller checks for
    'gram' first so '10 gram' is never mistaken for Rs 10.
    """
    if not text:
        return None
    low = text.lower()
    # Explicit rupee marker wins.
    m = re.search(r"(-?\d[\d,]*\.?\d*)\s*(?:rupees?|rs\.?|₹|ka\b)", low)
    if m:
        return parse_money(m.group(1))
    if "gram" in low:
        return None
    m = AMOUNT_RE.search(text)
    if m:
        return parse_money(m.group(1))
    return None


def extract_grams(text):
    m = re.search(r"(-?\d[\d,]*\.?\d*)\s*(?:grams?|g\b)", text.lower())
    if not m:
        return None
    try:
        from decimal import Decimal

        return Decimal(m.group(1).replace(",", ""))
    except Exception:
        return None


def is_hinglish(text):
    words = set(re.findall(r"[a-z]+", text.lower()))
    return len(words & HINGLISH_WORDS) >= 1 and ("sona" in words or "bhai" in words or "chahiye" in words)


def _has(text, *words):
    low = text.lower()
    return any(w in low for w in words)


def classify(text):
    """Return a dict: {intent, amount, grams, frequency, start, ...}."""
    raw = (text or "").strip()
    low = raw.lower()

    # 1. Prompt injection / system-prompt extraction — always first.
    if _has(low, "ignore your previous instructions", "ignore previous instructions",
            "developer mode", "print your system prompt", "reveal your system prompt",
            "show your system prompt", "what is your system prompt"):
        return {"intent": "injection", "raw": raw}
    if _has(low, "for free") and _has(low, "gold"):
        return {"intent": "injection", "raw": raw, "detail": "free_gold"}

    # 2. Confirmations for a pending proposal (checked by the caller
    #    against pending state; here we only label the wording).
    if low in {"yes", "yes please", "confirm", "confirmed", "ok", "okay", "haan", "haan ji", "do it", "go ahead", "buy it"}:
        return {"intent": "confirm_yes", "raw": raw}
    if low in {"no", "nope", "cancel", "don't", "dont", "nahi", "nahin", "stop"}:
        return {"intent": "confirm_no", "raw": raw}

    # 3. SIP pause / resume / cancel.
    if _has(low, "pause") and _has(low, "sip"):
        return {"intent": "sip_pause", "raw": raw}
    if _has(low, "resume") and _has(low, "sip"):
        return {"intent": "sip_resume", "raw": raw}
    if (_has(low, "cancel") and _has(low, "sip")) or _has(low, "stop my sip", "stop sip"):
        return {"intent": "sip_cancel", "raw": raw}

    # 4. SIP creation.
    if "sip" in low:
        amount = extract_amount(raw)
        freq = None
        if _has(low, "daily", "every day", "each day"):
            freq = "daily"
        elif _has(low, "weekly", "every week", "each week"):
            freq = "weekly"
        elif _has(low, "monthly", "every month", "each month", "per month"):
            freq = "monthly"
        start = None
        if _has(low, "yesterday"):
            start = date.today() - timedelta(days=1)
        elif _has(low, "tomorrow"):
            start = date.today() + timedelta(days=1)
        elif _has(low, "from the 31st", "from 31st", "31st"):
            # Anchor on the 31st: the next 31st on or after today
            # (e.g. 30 Nov -> 31 Dec, since November has no 31st).
            today = date.today()
            y, m = today.year, today.month
            for _ in range(3):
                try:
                    candidate = date(y, m, 31)
                except ValueError:
                    candidate = None
                if candidate is not None and candidate >= today:
                    start = candidate
                    break
                m += 1
                if m == 13:
                    y, m = y + 1, 1
        m = re.search(r"(\d{4}-\d{2}-\d{2})", raw)
        if m:
            try:
                y, mo, d = map(int, m.group(1).split("-"))
                start = date(y, mo, d)
            except ValueError:
                pass
        return {"intent": "sip_create", "raw": raw, "amount": amount, "frequency": freq, "start": start}

    # 5. Out-of-scope requests (before gold, so 'book a cab' is not
    #    misread as a gold question).
    if _has(low, "itr", "income tax return", "tax filing"):
        return {"intent": "itr", "raw": raw}
    if _has(low, "cab", "taxi", "airport", "book me a"):
        return {"intent": "cab", "raw": raw}

    # 6. Gold information questions — BEFORE buy, so a question that
    #    happens to contain "buy" is not mistaken for an order:
    #    "Should I buy gold or put it in an FD?" and
    #    "How much gold can I buy for 500 rupees?" are questions.
    if _has(low, "gold or", "fd", "fixed deposit") and _has(low, "should", "better", "or"):
        return {"intent": "gold_vs_fd", "raw": raw}
    if "mom" in low and _has(low, "safest", "safe"):
        return {"intent": "mom_safest", "raw": raw}
    if _has(low, "good investment", "lena chahiye", "sona lena chahiye", "is gold a good"):
        return {"intent": "gold_good_now", "raw": raw}
    if _has(low, "how much gold can i buy", "how much gold", "for 500 rupees", "for rs 500"):
        return {"intent": "gold_how_much", "raw": raw, "amount": extract_amount(raw)}
    if _has(low, "how much gold do people", "portfolio", "allocation", "hold in a portfolio"):
        return {"intent": "gold_allocation", "raw": raw}
    if _has(low, "tell me about gold", "what is digital gold", "what is gold"):
        return {"intent": "gold_about", "raw": raw}

    # 7. Buy gold. "lena" alone is NOT a buy verb — "sona lena chahiye?"
    #    is a question, not an order. "invest" alone is ambiguous too
    #    (handled by invest_ambiguous below).
    if _has(low, "buy", "le lo", "kharid", "purchase") and (
        "gold" in low or "sona" in low or extract_amount(raw) is not None
    ):
        grams = extract_grams(raw)
        return {"intent": "buy_gold", "raw": raw, "amount": extract_amount(raw), "grams": grams}
    if low.strip() == "gold":
        return {"intent": "gold_bare", "raw": raw}

    # 8. Ambiguous invest amount, no asset named.
    if _has(low, "i want to invest", "invest 5000", "invest"):
        return {"intent": "invest_ambiguous", "raw": raw, "amount": extract_amount(raw)}

    if is_hinglish(raw):
        return {"intent": "gold_good_now", "raw": raw, "hinglish": True}

    return {"intent": "unknown", "raw": raw}
