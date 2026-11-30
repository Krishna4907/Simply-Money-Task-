"""Gold price source, with a deliberate failure policy.

Priority:
  1. Live fetch from PRICE_URL (env), 2-second timeout, JSON with
     `price_per_gram` (or `price` / `rate_per_gram`).
  2. Last-known price stored in the DB (price_history).
  3. Hardcoded fallback Rs 14,285.71/g — the price implied by the
     Task 1 proof (Rs 10.00 -> 0.0007 g on 30 Nov 2026).

A price failure NEVER fails a purchase on its own. The purchase goes
ahead on the best available price and the response + ledger record
say exactly which source was used (`live` / `last_known` / `fallback`)
and whether it is stale. The only case that blocks a purchase is
having no price at all, which cannot happen while the fallback exists
— so in practice the fallback is the guarantee. Every fetch attempt,
success or failure, is logged as an event.
"""
import json
import os
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from .money import FALLBACK_PRICE_PER_GRAM


def _parse_price_payload(text):
    try:
        data = json.loads(text)
    except Exception:
        return None
    if isinstance(data, dict):
        for key in ("price_per_gram", "price", "rate_per_gram", "rate"):
            if key in data:
                try:
                    return Decimal(str(data[key]))
                except (InvalidOperation, ValueError):
                    return None
    return None


def fetch_live_price(timeout=2):
    url = os.environ.get("PRICE_URL", "").strip()
    if not url:
        return None, "no PRICE_URL configured"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "kuber-ai/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            price = _parse_price_payload(resp.read().decode("utf-8", "ignore"))
        if price is None or price <= 0:
            return None, "live source returned no usable price"
        return price, None
    except Exception as exc:  # noqa: BLE001 — any fetch failure is a fallback, not a crash
        return None, f"live fetch failed: {exc.__class__.__name__}: {exc}"


def get_price(store):
    """Return (price: Decimal, source: str, stale: bool, note: str).

    `store` is a Store (or None in pure-unit contexts). Side effect:
    a live price is recorded in price_history.
    """
    price, err = fetch_live_price()
    if price is not None:
        if store is not None:
            store.record_price(price, "live")
        return price, "live", False, "live price"
    last = store.last_known_price() if store is not None else None
    if last is not None:
        return last, "last_known", True, f"live price unavailable ({err}); using last-known price"
    return (
        FALLBACK_PRICE_PER_GRAM,
        "fallback",
        True,
        f"live price unavailable ({err}); using hardcoded fallback from the Task 1 proof (Rs 10.00 = 0.0007 g)",
    )


def now_iso():
    return datetime.now(timezone.utc).isoformat()
