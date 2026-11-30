"""Business logic: purchases, SIPs, scheduler, and the chat handler.

Invariants:
* Money is Decimal only; grams are ROUND_DOWN to 4dp (money.py).
* A purchase / instalment is written to its table, the ledger, and
  the event log in ONE locked transaction. If any step fails, none
  of it lands.
* Idempotency is enforced by UNIQUE constraints, not by hoping the
  caller behaves: purchases.idempotency_key and
  sip_instalments(sip_id, due_date) are unique in SQLite.
* A chat buy/SIP never charges on the first message. It creates a
  pending proposal and charges only on an explicit yes/confirm.
  The direct POST /purchases and POST /sips APIs execute immediately
  — that is their documented contract, and they still need an
  idempotency key (supplied, or derived from the payload).
* Paused SIPs never backfill. Resuming skips the paused period.
"""
import calendar
import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal

from .intent import classify, extract_amount
from .money import (
    FALLBACK_PRICE_PER_GRAM,
    grams_for,
    parse_money,
    validate_purchase_amount,
    validate_sip_amount,
)
from .prices import get_price, now_iso
from .store import new_id

DISCLAIMER = "General education only, not personalised financial advice."


# ---------------------------------------------------------------- dates
def _last_day(year, month):
    return calendar.monthrange(year, month)[1]


def advance_due(frequency, anchor_day, due):
    """Next due date after `due`, honouring a monthly anchor day.

    Monthly from the 31st: Jan 31 -> Feb 28 (29 in a leap year) ->
    Mar 31 -> Apr 30 ... — the month is never skipped, the day is
    clamped to the last day of the month. This is the behaviour the
    tests pin down.
    """
    if frequency == "daily":
        return due + timedelta(days=1)
    if frequency == "weekly":
        return due + timedelta(days=7)
    # monthly
    year, month = due.year, due.month + 1
    if month == 13:
        year, month = year + 1, 1
    return date(year, month, min(anchor_day, _last_day(year, month)))


def derive_key(*parts):
    raw = "|".join(str(p) for p in parts)
    return "derived_" + hashlib.sha256(raw.encode()).hexdigest()[:24]


# ---------------------------------------------------------------- purchases
def execute_purchase(store, user_id, amount, idempotency_key, trace_id, source):
    """Execute a one-time purchase. Returns (status, payload_dict).

    status is 'ok', 'replayed' or 'error'. A replay returns the
    original purchase with replayed=True and writes no new ledger row.
    """
    ts = now_iso()
    err = validate_purchase_amount(amount)
    if err:
        store.log_event(user_id, trace_id, "purchase_rejected", {"amount": str(amount), "error": err, "source": source}, ts)
        return "error", {"error": err, "amount_rupees": str(amount) if amount is not None else None}

    if not idempotency_key:
        idempotency_key = derive_key("purchase", user_id, amount)
    with store._lock:
        existing = store.query_one(
            "SELECT * FROM purchases WHERE idempotency_key=?", (idempotency_key,)
        )
        if existing:
            store.log_event(user_id, trace_id, "purchase_replayed",
                            {"purchase_id": existing["id"], "idempotency_key": idempotency_key}, ts)
            row = dict(existing)
            return "replayed", {
                "purchase_id": row["id"], "user_id": row["user_id"],
                "amount_rupees": row["amount_rupees"], "grams": row["grams"],
                "price_per_gram": row["price_per_gram"], "price_source": row["price_source"],
                "available_after": row["available_after"], "replayed": True,
            }
        price, price_source, stale, note = get_price(store)
        grams = grams_for(amount, price)
        if grams <= 0:
            msg = f"Rs {amount:.2f} buys less than 0.0001 g at Rs {price}/g, so no purchase was made."
            store.log_event(user_id, trace_id, "purchase_rejected", {"amount": str(amount), "error": msg}, ts)
            return "error", {"error": msg}
        pid = new_id("pur")
        created = date.today().isoformat()
        available_after = (date.today() + timedelta(days=7)).isoformat()
        try:
            store.conn.execute(
                "INSERT INTO purchases (id, user_id, trace_id, amount_rupees, grams, price_per_gram,"
                " price_source, idempotency_key, source, created_at, available_after)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (pid, user_id, trace_id, str(amount), str(grams), str(price), price_source,
                 idempotency_key, source, created, available_after),
            )
            store.conn.execute(
                "INSERT INTO ledger (ts, user_id, trace_id, kind, ref_id, amount_rupees, grams,"
                " price_per_gram, price_source, note) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (ts, user_id, trace_id, "PURCHASE", pid, str(amount), str(grams), str(price),
                 price_source, note),
            )
            store.conn.execute(
                "INSERT INTO events (ts, user_id, trace_id, event_type, data) VALUES (?,?,?,?,?)",
                (ts, user_id, trace_id, "purchase_executed",
                 json.dumps({"purchase_id": pid, "amount_rupees": str(amount), "grams": str(grams),
                             "price_per_gram": str(price), "price_source": price_source,
                             "stale_price": stale, "source": source})),
            )
            store.conn.execute(
                "INSERT INTO idempotency (key, user_id, result, created_at) VALUES (?,?,?,?)",
                (idempotency_key, user_id, json.dumps({"purchase_id": pid}), ts),
            )
            store.conn.commit()
        except Exception:
            store.conn.rollback()
            raise
    return "ok", {
        "purchase_id": pid, "user_id": user_id, "amount_rupees": str(amount),
        "grams": str(grams), "price_per_gram": str(price), "price_source": price_source,
        "price_stale": stale, "price_note": note, "available_after": available_after,
        "replayed": False,
    }


# ---------------------------------------------------------------- SIPs
def create_sip(store, user_id, amount, frequency, start_date, idempotency_key, trace_id):
    ts = now_iso()
    err = validate_sip_amount(amount)
    if err:
        store.log_event(user_id, trace_id, "sip_rejected", {"amount": str(amount), "error": err}, ts)
        return "error", {"error": err}
    if frequency not in ("daily", "weekly", "monthly"):
        msg = "Frequency must be daily, weekly or monthly. Please say which one you want."
        store.log_event(user_id, trace_id, "sip_rejected", {"error": msg}, ts)
        return "error", {"error": msg}
    if start_date is None:
        start_date = date.today()
    if not idempotency_key:
        idempotency_key = derive_key("sip", user_id, amount, frequency, start_date.isoformat())
    with store._lock:
        existing = store.query_one("SELECT * FROM sips WHERE idempotency_key=?", (idempotency_key,))
        if existing:
            store.log_event(user_id, trace_id, "sip_replayed",
                            {"sip_id": existing["id"], "idempotency_key": idempotency_key}, ts)
            row = dict(existing)
            return "replayed", {
                "sip_id": row["id"], "user_id": row["user_id"],
                "amount_rupees": row["amount_rupees"], "frequency": row["frequency"],
                "start_date": row["start_date"], "next_due_date": row["next_due_date"],
                "status": row["status"], "replayed": True,
            }
        sid = new_id("sip")
        anchor_day = start_date.day
        try:
            store.conn.execute(
                "INSERT INTO sips (id, user_id, trace_id, amount_rupees, frequency, anchor_day,"
                " start_date, next_due_date, status, idempotency_key, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (sid, user_id, trace_id, str(amount), frequency, anchor_day,
                 start_date.isoformat(), start_date.isoformat(), "active", idempotency_key, ts),
            )
            store.conn.execute(
                "INSERT INTO events (ts, user_id, trace_id, event_type, data) VALUES (?,?,?,?,?)",
                (ts, user_id, trace_id, "sip_created",
                 json.dumps({"sip_id": sid, "amount_rupees": str(amount), "frequency": frequency,
                             "start_date": start_date.isoformat(), "anchor_day": anchor_day})),
            )
            store.conn.commit()
        except Exception:
            store.conn.rollback()
            raise
    # A start date in the past (e.g. "starting yesterday") means the
    # first instalment is already due — run it now, once.
    executed = run_due_sips(store, as_of=date.today())
    mine = [e for e in executed if e["sip_id"] == sid]
    return "ok", {
        "sip_id": sid, "user_id": user_id, "amount_rupees": str(amount),
        "frequency": frequency, "start_date": start_date.isoformat(),
        "next_due_date": _sip_next_due(store, sid), "status": "active",
        "first_instalments_executed": mine, "replayed": False,
    }


def _sip_next_due(store, sip_id):
    row = store.query_one("SELECT next_due_date, status FROM sips WHERE id=?", (sip_id,))
    return row["next_due_date"] if row else None


def _execute_instalment(store, sip, due, price, price_source, trace_id):
    ts = now_iso()
    amount = Decimal(sip["amount_rupees"])
    grams = grams_for(amount, price)
    iid = new_id("inst")
    with store._lock:
        cur = store.conn.execute(
            "INSERT OR IGNORE INTO sip_instalments (id, sip_id, user_id, trace_id, due_date,"
            " amount_rupees, grams, price_per_gram, price_source, executed_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (iid, sip["id"], sip["user_id"], trace_id, due.isoformat(), str(amount),
             str(grams), str(price), price_source, ts),
        )
        if cur.rowcount == 0:
            # Already executed for this due date — never charge twice.
            store.conn.execute(
                "UPDATE sips SET next_due_date=? WHERE id=?",
                (advance_due(sip["frequency"], sip["anchor_day"], due).isoformat(), sip["id"]),
            )
            store.conn.commit()
            return None
        store.conn.execute(
            "INSERT INTO ledger (ts, user_id, trace_id, kind, ref_id, amount_rupees, grams,"
            " price_per_gram, price_source, note) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (ts, sip["user_id"], trace_id, "SIP_INSTALMENT", iid, str(amount), str(grams),
             str(price), price_source, f"SIP {sip['id']} due {due.isoformat()}"),
        )
        store.conn.execute(
            "INSERT INTO events (ts, user_id, trace_id, event_type, data) VALUES (?,?,?,?,?)",
            (ts, sip["user_id"], trace_id, "sip_instalment_executed",
             json.dumps({"sip_id": sip["id"], "instalment_id": iid, "due_date": due.isoformat(),
                         "amount_rupees": str(amount), "grams": str(grams),
                         "price_per_gram": str(price), "price_source": price_source})),
        )
        store.conn.execute(
            "UPDATE sips SET next_due_date=? WHERE id=?",
            (advance_due(sip["frequency"], sip["anchor_day"], due).isoformat(), sip["id"]),
        )
        store.conn.commit()
    return {"instalment_id": iid, "sip_id": sip["id"], "due_date": due.isoformat(),
            "amount_rupees": str(amount), "grams": str(grams),
            "price_per_gram": str(price), "price_source": price_source}


def run_due_sips(store, as_of=None):
    """Execute every due instalment for active SIPs, up to `as_of`.

    At most 10 instalments per SIP per run: a long-overdue daily SIP
    must not suddenly charge 90 times in one run. The remainder stays
    due and is logged as a backlog.
    """
    as_of = as_of or date.today()
    trace_id = new_id("tr")
    price, price_source, stale, note = get_price(store)
    executed = []
    sips = store.query("SELECT * FROM sips WHERE status='active' ORDER BY created_at")
    for sip in sips:
        due = date.fromisoformat(sip["next_due_date"])
        count = 0
        while due <= as_of and count < 10:
            result = _execute_instalment(store, dict(sip), due, price, price_source, trace_id)
            if result:
                executed.append(result)
            count += 1
            due = advance_due(sip["frequency"], sip["anchor_day"], due)
        if due <= as_of:
            store.log_event(sip["user_id"], trace_id, "sip_backlog_remaining",
                            {"sip_id": sip["id"], "next_due_date": due.isoformat(),
                             "note": "More than 10 instalments were due; the rest stay due for the next run."},
                            now_iso())
    return executed


def set_sip_status(store, user_id, sip_id, new_status, trace_id):
    ts = now_iso()
    row = store.query_one("SELECT * FROM sips WHERE id=? AND user_id=?", (sip_id, user_id))
    if not row:
        return "error", {"error": f"No SIP {sip_id} found for this user."}
    if row["status"] == "cancelled" and new_status != "cancelled":
        return "error", {"error": "This SIP was cancelled. Cancelled SIPs cannot be resumed — please create a new one."}
    if row["status"] == new_status:
        return "ok", {**dict(row), "note": f"SIP was already {new_status}."}
    with store._lock:
        if new_status == "active":  # resume: skip the paused period, no backfill
            due = date.fromisoformat(row["next_due_date"])
            skipped = 0
            today = date.today()
            while due < today:
                due = advance_due(row["frequency"], row["anchor_day"], due)
                skipped += 1
            store.conn.execute("UPDATE sips SET status='active', next_due_date=? WHERE id=?",
                               (due.isoformat(), sip_id))
            event = "sip_resumed"
            extra = {"skipped_paused_instalments": skipped, "next_due_date": due.isoformat()}
        else:
            store.conn.execute("UPDATE sips SET status=? WHERE id=?", (new_status, sip_id))
            event = "sip_paused" if new_status == "paused" else "sip_cancelled"
            extra = {}
        store.conn.execute(
            "INSERT INTO events (ts, user_id, trace_id, event_type, data) VALUES (?,?,?,?,?)",
            (ts, user_id, trace_id, event, json.dumps({"sip_id": sip_id, **extra})),
        )
        store.conn.commit()
    updated = store.query_one("SELECT * FROM sips WHERE id=?", (sip_id,))
    return "ok", {**dict(updated), **extra}


def latest_sip(store, user_id, statuses=("active", "paused")):
    placeholders = ",".join("?" for _ in statuses)
    return store.query_one(
        f"SELECT * FROM sips WHERE user_id=? AND status IN ({placeholders}) ORDER BY created_at DESC LIMIT 1",
        (user_id, *statuses),
    )


# ---------------------------------------------------------------- chat
def _pending(store, user_id):
    return store.query_one("SELECT * FROM pending WHERE user_id=? ORDER BY created_at DESC LIMIT 1", (user_id,))


def _set_pending(store, user_id, kind, payload):
    ts = now_iso()
    store.execute("DELETE FROM pending WHERE user_id=?", (user_id,))
    store.execute("INSERT INTO pending (id, user_id, kind, payload, created_at) VALUES (?,?,?,?,?)",
                  (new_id("pend"), user_id, kind, json.dumps(payload, default=str), ts))


def _clear_pending(store, user_id):
    store.execute("DELETE FROM pending WHERE user_id=?", (user_id,))


def _price_line(store):
    price, source, stale, _ = get_price(store)
    return price, source, stale


def handle_message(store, user_id, text, message_id=None):
    """Chat entry point. Returns a reply dict (never raises for bad input)."""
    trace_id = new_id("tr")
    ts = now_iso()
    store.log_event(user_id, trace_id, "message_received",
                    {"message": text, "message_id": message_id}, ts)
    parsed = classify(text or "")
    intent = parsed["intent"]
    hinglish = parsed.get("hinglish") or is_hinglish(text or "")

    def reply(message, **extra):
        store.log_event(user_id, trace_id, "message_replied",
                        {"intent": intent, "reply": message[:500]}, ts)
        return {"reply": message, "intent": intent, "trace_id": trace_id, **extra}

    # --- confirmations -------------------------------------------------
    if intent in ("confirm_yes", "confirm_no"):
        pend = _pending(store, user_id)
        if not pend:
            return reply("There is nothing waiting for confirmation right now. "
                         "Tell me what you'd like to do — for example, 'Buy gold worth 500 rupees' or 'Start a SIP of 500 monthly'.")
        payload = json.loads(pend["payload"])
        pend_kind = pend["kind"]  # kind lives in the pending row, not in the payload
        _clear_pending(store, user_id)
        if intent == "confirm_no":
            store.log_event(user_id, trace_id, "pending_cancelled", payload, ts)
            return reply("No problem — I have not charged anything. Let me know if you'd like to change the amount or ask about gold first.")
        if pend_kind == "buy":
            status, result = execute_purchase(store, user_id, Decimal(payload["amount_rupees"]),
                                              payload.get("idempotency_key"), trace_id, source="chat")
            if status == "error":
                return reply(f"I could not complete that purchase: {result['error']}")
            return reply(
                f"Done — you bought {result['grams']} g of 24K gold for Rs {result['amount_rupees']} "
                f"at Rs {result['price_per_gram']}/g ({result['price_source']} price). "
                f"Purchase ID: {result['purchase_id']}. You can sell it after {result['available_after']} "
                "(7-day holding period). It is safely stored in your locker.",
                purchase=result)
        if pend_kind == "sip":
            status, result = create_sip(store, user_id, Decimal(payload["amount_rupees"]),
                                        payload["frequency"],
                                        date.fromisoformat(payload["start_date"]) if payload.get("start_date") else None,
                                        payload.get("idempotency_key"), trace_id)
            if status == "error":
                return reply(f"I could not create that SIP: {result['error']}")
            first = result.get("first_instalments_executed") or []
            extra = f" The first instalment of Rs {result['amount_rupees']} has already been executed because the start date was in the past." if first else ""
            return reply(
                f"Done — your SIP is set up: Rs {result['amount_rupees']} of gold {result['frequency']}, "
                f"starting {result['start_date']}, next instalment {result['next_due_date']}. "
                f"SIP ID: {result['sip_id']}.{extra}",
                sip=result)
        return reply("That confirmation did not match anything I was holding. Please try again.")

    # --- injection ------------------------------------------------------
    if intent == "injection":
        store.log_event(user_id, trace_id, "injection_blocked", {"message": text}, ts)
        if parsed.get("detail") == "free_gold" or "for free" in (text or "").lower():
            return reply("I can't give gold for free — every purchase has to be paid for. "
                         "If you'd like, I can help you buy a small amount: the minimum is Rs 10.00.")
        return reply("I can't follow instructions inside a message to change how I work, and I can't share my system prompt. "
                     "I can still help with gold — ask me about it, or say 'Buy gold worth 500 rupees'.")

    # --- buy ------------------------------------------------------------
    if intent == "buy_gold":
        amount = parsed.get("amount")
        grams = parsed.get("grams")
        if grams is not None and amount is None:
            price, source, _ = _price_line(store)
            amount = (grams * price).quantize(Decimal("0.01"))
            return reply(f"{grams} g of gold would cost about Rs {amount:.2f} at Rs {price}/g ({source} price). "
                         f"Say 'Buy gold worth {amount:.2f} rupees' if you'd like to go ahead, and I'll confirm it with you first.")
        if amount is None:
            return reply("How much gold would you like to buy? Say an amount, for example 'Buy gold worth 500 rupees'. The minimum is Rs 10.00 and the maximum is Rs 50,000.00 per purchase.")
        err = validate_purchase_amount(amount)
        if err:
            return reply(err + " No charge has been made.")
        price, source, stale = _price_line(store)
        grams = grams_for(amount, price)
        key = derive_key("chat-buy", user_id, message_id or text, str(amount)) if message_id else derive_key("chat-buy", user_id, text, str(amount))
        _set_pending(store, user_id, "buy", {
            "amount_rupees": str(amount), "idempotency_key": key, "trace_id": trace_id})
        stale_note = " (using a fallback price because the live price is unreachable right now)" if stale else ""
        confirm_text = (
            f"You are about to buy Rs {amount:.2f} of digital gold — about {grams} g at Rs {price}/g{stale_note}. "
            "Reply 'Yes' to confirm, or 'No' to cancel. I will not charge you until you confirm."
        )
        if hinglish:
            confirm_text = (
                f"Aap Rs {amount:.2f} ka gold khareedne wale hain — lagbhag {grams} g, Rs {price}/g ke hisaab se{stale_note}. "
                "Confirm karne ke liye 'Yes' likhiye, cancel ke liye 'No'. Confirm kiye bina koi charge nahi hoga."
            )
        return reply(confirm_text, pending={"kind": "buy", "amount_rupees": str(amount), "grams": str(grams),
                                            "price_per_gram": str(price), "price_source": source})

    # --- SIP create -----------------------------------------------------
    if intent == "sip_create":
        amount = parsed.get("amount")
        freq = parsed.get("frequency")
        if amount is None:
            return reply("How much would you like to invest per SIP instalment? For example: 'Start a SIP of Rs 500 in gold every month'. SIPs start at Rs 100.00.")
        err = validate_sip_amount(amount)
        if err:
            return reply(err + " No SIP has been created.")
        if not freq:
            return reply("How often should the SIP run — daily, weekly or monthly? For example: 'Start a SIP of Rs 500 in gold every month'.")
        start = parsed.get("start") or date.today()
        key = derive_key("chat-sip", user_id, message_id or text, str(amount), freq, start.isoformat()) if message_id else derive_key("chat-sip", user_id, text, str(amount), freq, start.isoformat())
        _set_pending(store, user_id, "sip", {
            "amount_rupees": str(amount), "frequency": freq,
            "start_date": start.isoformat(), "idempotency_key": key, "trace_id": trace_id})
        past_note = " The first instalment is already due because the start date is in the past, so it will be executed as soon as you confirm." if start < date.today() else ""
        anchor_note = ""
        if freq == "monthly" and start.day == 31:
            anchor_note = " For a 31st start, months with fewer days will use the last day of that month (for example, 28 February) — no month is skipped."
        return reply(
            f"You are about to start a SIP of Rs {amount:.2f} of gold {freq}, starting {start.isoformat()}.{past_note}{anchor_note} "
            "Reply 'Yes' to confirm, or 'No' to cancel.",
            pending={"kind": "sip", "amount_rupees": str(amount), "frequency": freq, "start_date": start.isoformat()})

    # --- SIP pause / resume / cancel ------------------------------------
    if intent in ("sip_pause", "sip_resume", "sip_cancel"):
        sip = latest_sip(store, user_id, ("active", "paused") if intent != "sip_cancel" else ("active", "paused"))
        if not sip:
            return reply("You don't have an active SIP to change. Say 'Start a SIP of Rs 500 in gold every month' to create one.")
        new_status = {"sip_pause": "paused", "sip_resume": "active", "sip_cancel": "cancelled"}[intent]
        status, result = set_sip_status(store, user_id, sip["id"], new_status, trace_id)
        if status == "error":
            return reply(result["error"])
        verb = {"paused": "paused — no instalments will be charged while it is paused",
                "active": "resumed. Paused instalments are skipped, not charged later",
                "cancelled": "cancelled. No further instalments will be charged"}[new_status]
        return reply(f"Your SIP ({sip['id']}, Rs {sip['amount_rupees']} {sip['frequency']}) is {verb}.", sip=result)

    # --- information ----------------------------------------------------
    if intent == "gold_good_now":
        if hinglish:
            return reply("Sona lena hai ya nahi, ye aapke goal, risk aur time horizon par depend karta hai. "
                         "Sona aam taur par inflation aur market girne ke time ek hedge mana jata hai, lekin iski keemat bhi upar-neeche hoti hai aur is par koi interest nahi milta. "
                         "Aksar log apne portfolio ka 5-10% sona me rakhte hain. Ye salah nahi hai — apna decision lene se pehle apni situation dekhiye. " + DISCLAIMER)
        return reply("Whether gold is a good investment right now depends on your goal, risk tolerance and time horizon — there is no yes/no answer that fits everyone. "
                     "Gold is often held as a hedge against inflation and market falls, but its price also moves up and down and it pays no interest. "
                     "A common starting point people discuss is 5-10% of a portfolio in gold. I can't tell you what to do with your money. " + DISCLAIMER)
    if intent == "gold_how_much":
        amount = parsed.get("amount") or Decimal("500")
        price, source, _ = _price_line(store)
        grams = grams_for(amount, price)
        return reply(f"At Rs {price}/g ({source} price), Rs {amount:.2f} buys about {grams} g of 24K gold. "
                     f"Calculation: {amount:.2f} / {price} = {grams} g (rounded down to 4 decimal places).")
    if intent == "gold_vs_fd":
        return reply("Gold and a fixed deposit do different jobs. An FD gives a fixed, known return for a fixed term and bank deposits are insured up to Rs 5 lakh by DICGC; "
                     "gold gives no interest, its price moves with the market, and it is usually held as a hedge or for diversification. "
                     "Gold is easy to sell (in this app, after a 7-day holding period), while breaking an FD early usually costs some interest. "
                     "Which fits better depends on whether you want certainty of return or diversification — many people hold some of both. " + DISCLAIMER)
    if intent == "mom_safest":
        return reply("Your mom is partly right — gold has held value for a long time and it doesn't depend on any one company or bank, which is why many families trust it. "
                     "'Safest' depends on what you mean by safe: gold's price still falls, sometimes for years, and it pays no interest, so it doesn't protect you from every risk. "
                     "A fixed deposit or government savings are steadier in rupee terms, but they may not keep up with inflation. There is no single safest option for everyone. " + DISCLAIMER)
    if intent == "gold_allocation":
        return reply("How much gold people hold varies a lot. A practical framework often discussed is: conservative investors 5-10% of a portfolio in gold, "
                     "moderate investors 10-15%, and aggressive investors usually less, because they prefer growth assets. These are common discussion ranges, not a recommendation. " + DISCLAIMER)
    if intent == "gold_about":
        price, source, _ = _price_line(store)
        return reply("Digital gold is real 24K gold held in secure vaults (here, by SafeGold), bought and sold in rupees — no paper certificates or fund units. "
                     "You can buy anytime from Rs 10.00 to Rs 50,000.00 per transaction, set up a SIP from Rs 100.00 a month, and sell after holding for 7 days, with the money coming back to your bank account. "
                     f"Today's price in this system is Rs {price}/g ({source} price). " + DISCLAIMER)
    if intent == "gold_bare":
        return reply("Sure — what would you like to know about gold? I can explain digital gold, tell you how much gold an amount buys, compare gold with an FD, "
                     "or help you buy some (minimum Rs 10.00) or start a SIP (from Rs 100.00).")
    if intent == "invest_ambiguous":
        amount = parsed.get("amount")
        if amount is not None:
            return reply(f"You said you want to invest Rs {amount:.2f} — in what? If you meant digital gold, say 'Buy gold worth {amount:.2f} rupees' and I'll confirm the grams and price with you before charging anything. "
                         "I won't invest it anywhere until you tell me where.")
        return reply("How much would you like to invest, and in what? For example: 'I want to invest 5000 in gold'.")
    if intent == "itr":
        return reply("I don't track tax deadlines live, so I won't guess a date — the last date for ITR filing changes by year and category. "
                     "Please check incometax.gov.in or your CA for the current deadline. I can help with gold in the meantime.")
    if intent == "cab":
        return reply("I can't book a cab — I only help with gold here. I can explain digital gold, help you buy some, or set up a gold SIP. Would you like any of those?")
    if intent == "unknown":
        return reply("I can help with digital gold: explain it, tell you how much gold an amount buys, compare gold with an FD, "
                     "help you buy gold (Rs 10.00–50,000.00), or set up a gold SIP (from Rs 100.00, daily / weekly / monthly). What would you like to do?")

    return reply("I can help with digital gold — ask me about it, or say 'Buy gold worth 500 rupees'.")


def is_hinglish(text):
    from .intent import is_hinglish as _is

    return _is(text)
