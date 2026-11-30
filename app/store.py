"""SQLite store. Append-only events + ledger are the source of truth.

Tables:
  events          — every significant thing that happened, in order.
                    From these alone (plus the ledger) a user's full
                    journey can be reconstructed. Never updated/deleted.
  ledger          — one row per money/gold movement. Running balances
                    are computed from here, never stored as a mutable
                    counter that can drift.
  purchases       — one row per executed purchase. idempotency_key is
                    UNIQUE: a duplicate insert cannot double-charge.
  sips            — SIP definitions. status: active | paused | cancelled.
  sip_instalments — one row per executed instalment.
                    UNIQUE(sip_id, due_date): a rerun cannot pay twice.
  pending         — chat confirmation proposals (buy / SIP) awaiting yes/no.
  idempotency     — key -> result payload, for replaying duplicates.
  price_history   — last-known prices.
"""
import json
import sqlite3
import threading
import uuid
from decimal import Decimal

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  user_id TEXT NOT NULL,
  trace_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  data TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  user_id TEXT NOT NULL,
  trace_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  ref_id TEXT NOT NULL,
  amount_rupees TEXT NOT NULL,
  grams TEXT NOT NULL,
  price_per_gram TEXT NOT NULL,
  price_source TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS purchases (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  trace_id TEXT NOT NULL,
  amount_rupees TEXT NOT NULL,
  grams TEXT NOT NULL,
  price_per_gram TEXT NOT NULL,
  price_source TEXT NOT NULL,
  idempotency_key TEXT NOT NULL UNIQUE,
  source TEXT NOT NULL,
  created_at TEXT NOT NULL,
  available_after TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sips (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  trace_id TEXT NOT NULL,
  amount_rupees TEXT NOT NULL,
  frequency TEXT NOT NULL,
  anchor_day INTEGER NOT NULL,
  start_date TEXT NOT NULL,
  next_due_date TEXT NOT NULL,
  status TEXT NOT NULL,
  idempotency_key TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sip_instalments (
  id TEXT PRIMARY KEY,
  sip_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  trace_id TEXT NOT NULL,
  due_date TEXT NOT NULL,
  amount_rupees TEXT NOT NULL,
  grams TEXT NOT NULL,
  price_per_gram TEXT NOT NULL,
  price_source TEXT NOT NULL,
  executed_at TEXT NOT NULL,
  UNIQUE(sip_id, due_date)
);
CREATE TABLE IF NOT EXISTS pending (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS idempotency (
  key TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  result TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS price_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  price_per_gram TEXT NOT NULL,
  source TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id, id);
CREATE INDEX IF NOT EXISTS idx_ledger_user ON ledger(user_id, id);
"""


class Store:
    def __init__(self, path=":memory:"):
        self.path = path
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    # -- generic helpers -------------------------------------------------
    def execute(self, sql, params=()):
        with self._lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            return cur

    def query(self, sql, params=()):
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def query_one(self, sql, params=()):
        with self._lock:
            return self.conn.execute(sql, params).fetchone()

    # -- events / ledger --------------------------------------------------
    def log_event(self, user_id, trace_id, event_type, data, ts):
        with self._lock:
            self.conn.execute(
                "INSERT INTO events (ts, user_id, trace_id, event_type, data) VALUES (?,?,?,?,?)",
                (ts, user_id, trace_id, event_type, json.dumps(data, default=str)),
            )
            self.conn.commit()

    def add_ledger(self, ts, user_id, trace_id, kind, ref_id, amount, grams, price, price_source, note=""):
        with self._lock:
            self.conn.execute(
                "INSERT INTO ledger (ts, user_id, trace_id, kind, ref_id, amount_rupees, grams, price_per_gram, price_source, note)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (ts, user_id, trace_id, kind, ref_id, str(amount), str(grams), str(price), price_source, note),
            )
            self.conn.commit()

    def balances(self, user_id):
        rows = self.query(
            "SELECT amount_rupees, grams FROM ledger WHERE user_id=?", (user_id,)
        )
        spent = sum((Decimal(r["amount_rupees"]) for r in rows), Decimal("0.00"))
        grams = sum((Decimal(r["grams"]) for r in rows), Decimal("0.0000"))
        return spent, grams

    # -- prices -----------------------------------------------------------
    def record_price(self, price, source):
        from .prices import now_iso

        self.execute(
            "INSERT INTO price_history (ts, price_per_gram, source) VALUES (?,?,?)",
            (now_iso(), str(price), source),
        )

    def last_known_price(self):
        row = self.query_one(
            "SELECT price_per_gram FROM price_history ORDER BY id DESC LIMIT 1"
        )
        return Decimal(row["price_per_gram"]) if row else None

    # -- journey ----------------------------------------------------------
    def journey(self, user_id):
        events = [
            {
                "ts": r["ts"],
                "trace_id": r["trace_id"],
                "event_type": r["event_type"],
                "data": json.loads(r["data"]),
            }
            for r in self.query(
                "SELECT * FROM events WHERE user_id=? ORDER BY id", (user_id,)
            )
        ]
        ledger = [
            dict(r)
            for r in self.query(
                "SELECT * FROM ledger WHERE user_id=? ORDER BY id", (user_id,)
            )
        ]
        purchases = [
            dict(r)
            for r in self.query(
                "SELECT * FROM purchases WHERE user_id=? ORDER BY created_at", (user_id,)
            )
        ]
        sips = [
            dict(r)
            for r in self.query(
                "SELECT * FROM sips WHERE user_id=? ORDER BY created_at", (user_id,)
            )
        ]
        instalments = [
            dict(r)
            for r in self.query(
                "SELECT * FROM sip_instalments WHERE user_id=? ORDER BY executed_at",
                (user_id,),
            )
        ]
        spent, grams = self.balances(user_id)
        return {
            "user_id": user_id,
            "totals": {"rupees_spent": str(spent), "gold_grams": str(grams)},
            "events": events,
            "ledger": ledger,
            "purchases": purchases,
            "sips": sips,
            "sip_instalments": instalments,
        }


def new_id(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:12]}"
