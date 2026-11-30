"""Money handling — the one place rupees and grams are calculated.

Rules (see README / DECISIONS):
* Rupees: Decimal, exactly 2 decimal places.
* Gold: Decimal, exactly 4 decimal places, ROUND_DOWN so a buyer is
  never credited more gold than they paid for.
* No float anywhere in a money path. A float that slips in here is a bug.
* Per-transaction limits come from the real app (Task 1 screenshots):
  buy Rs 10 to Rs 50,000 per transaction; SIP from Rs 100.
"""
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP, InvalidOperation

CENT = Decimal("0.01")
GRAM = Decimal("0.0001")

MIN_PURCHASE = Decimal("10.00")
MAX_PURCHASE = Decimal("50000.00")
MIN_SIP = Decimal("100.00")
MAX_SIP = Decimal("50000.00")

# Implied by the Task 1 proof: Rs 10.00 bought 0.0007 g
# (10 / 0.0007 = 14285.71 per gram). Used only as the last-resort
# fallback price when no live price and no last-known price exist.
FALLBACK_PRICE_PER_GRAM = Decimal("14285.71")


def parse_money(raw):
    """Parse a rupee amount strictly.

    Returns Decimal quantised to 2dp, or None if the input is not a
    well-formed amount with at most 2 decimal places. Negative values
    parse fine here — validation (not parsing) rejects them, so the
    caller can give a precise error instead of a generic parse failure.
    """
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        # Floats are not accepted from callers; convert via str only for
        # int. A float amount is a caller bug — refuse it loudly.
        if isinstance(raw, float):
            return None
        raw = str(raw)
    if not isinstance(raw, str):
        return None
    s = raw.strip().replace(",", "").replace("₹", "").replace("Rs", "").replace("rs", "").strip()
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    if d == d.to_integral_value():
        return d.quantize(CENT)
    # More than 2 decimal places: reject, do not silently round money.
    if -d.as_tuple().exponent > 2:
        return None
    return d.quantize(CENT, rounding=ROUND_HALF_UP)


def grams_for(amount: Decimal, price_per_gram: Decimal) -> Decimal:
    """Gold grams for a rupee amount at a price. ROUND_DOWN, 4dp.

    This is the function the rounding test targets: changing
    ROUND_DOWN to ROUND_HALF_UP (or using float) must fail the tests.
    """
    if price_per_gram <= 0:
        raise ValueError("price_per_gram must be positive")
    return (amount / price_per_gram).quantize(GRAM, rounding=ROUND_DOWN)


def validate_purchase_amount(amount: Decimal):
    """Return an error string, or None if the amount can be bought."""
    if amount is None:
        return "I could not read an amount. Please say it like 'Buy gold worth 500 rupees'."
    if amount <= 0:
        return f"Rs {amount:.2f} is not a valid purchase amount. Amounts must be above Rs 0."
    if amount < MIN_PURCHASE:
        return (
            f"Rs {amount:.2f} is below the minimum purchase of Rs {MIN_PURCHASE:.2f}. "
            "The smallest digital gold purchase is Rs 10.00."
        )
    if amount > MAX_PURCHASE:
        return (
            f"Rs {amount:.2f} is above the maximum of Rs {MAX_PURCHASE:.2f} per transaction. "
            "Please split it into smaller purchases of Rs 50,000.00 or less."
        )
    return None


def validate_sip_amount(amount: Decimal):
    if amount is None:
        return "I could not read an amount for the SIP."
    if amount <= 0:
        return f"Rs {amount:.2f} is not a valid SIP amount. Amounts must be above Rs 0."
    if amount < MIN_SIP:
        return (
            f"Rs {amount:.2f} is below the minimum SIP of Rs {MIN_SIP:.2f} per instalment. "
            "Gold SIPs start at Rs 100.00."
        )
    if amount > MAX_SIP:
        return f"Rs {amount:.2f} is above the maximum of Rs {MAX_SIP:.2f} per instalment."
    return None
