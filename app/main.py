"""HTTP API — stdlib only (http.server + sqlite3), no external deps.

Run:  python -m app.main            (or `docker compose up`)
Port: $PORT, default 8000.  DB: $KUBER_DB, default ./data/kuber.db

Routes:
  GET  /health
  GET  /price
  POST /chat            {user_id, message, message_id?}
  POST /purchases       {user_id, amount_rupees, idempotency_key?}
  GET  /purchases?user_id=...
  POST /sips            {user_id, amount_rupees, frequency, start_date?, idempotency_key?}
  GET  /sips?user_id=...
  POST /sips/{id}/pause | /resume | /cancel
  POST /sips/run-due    {as_of?}   (YYYY-MM-DD; default today)
  GET  /users/{user_id}/journey
  GET  /users/{user_id}/holdings

All money is returned as strings ("500.00", "0.0350") so no JSON
float ever touches a rupee or a gram.
"""
import json
import os
from datetime import date
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from .money import parse_money
from .prices import get_price, now_iso
from .services import (
    create_sip,
    execute_purchase,
    handle_message,
    run_due_sips,
    set_sip_status,
)
from .store import Store, new_id

DB_PATH = os.environ.get("KUBER_DB", os.path.join(os.path.dirname(__file__), "..", "data", "kuber.db"))
PORT = int(os.environ.get("PORT", "8000"))


def make_store():
    path = DB_PATH
    if path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    return Store(path)


STORE = make_store()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep stdout clean; events are in the DB
        pass

    # -- helpers ---------------------------------------------------------
    def _send(self, status, payload):
        body = json.dumps(payload, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode())
        except Exception:
            return {"__bad_json__": True}

    def _user_id(self, body, query):
        return body.get("user_id") or query.get("user_id", [None])[0] or "anonymous"

    # -- routing ---------------------------------------------------------
    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        path = parsed.path.rstrip("/") or "/"

        if path == "/health":
            price, source, stale, _ = get_price(STORE)
            return self._send(200, {"status": "ok", "price_per_gram": str(price),
                                    "price_source": source, "price_stale": stale})
        if path == "/price":
            price, source, stale, note = get_price(STORE)
            return self._send(200, {"price_per_gram": str(price), "price_source": source,
                                    "price_stale": stale, "note": note})
        if path == "/purchases":
            user_id = query.get("user_id", [None])[0]
            rows = STORE.query("SELECT * FROM purchases WHERE user_id=? ORDER BY created_at", (user_id,)) if user_id else []
            return self._send(200, {"purchases": [dict(r) for r in rows]})
        if path == "/sips":
            user_id = query.get("user_id", [None])[0]
            rows = STORE.query("SELECT * FROM sips WHERE user_id=? ORDER BY created_at", (user_id,)) if user_id else []
            return self._send(200, {"sips": [dict(r) for r in rows]})
        if path.startswith("/users/") and path.endswith("/journey"):
            user_id = path.split("/")[2]
            return self._send(200, STORE.journey(user_id))
        if path.startswith("/users/") and path.endswith("/holdings"):
            user_id = path.split("/")[2]
            spent, grams = STORE.balances(user_id)
            rows = STORE.query("SELECT * FROM purchases WHERE user_id=? ORDER BY created_at", (user_id,))
            return self._send(200, {"user_id": user_id, "rupees_spent": str(spent),
                                    "gold_grams": str(grams),
                                    "purchases": [dict(r) for r in rows]})
        return self._send(404, {"error": f"no such route: {path}"})

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        body = self._read_json()
        if body.get("__bad_json__"):
            return self._send(400, {"error": "invalid JSON"})
        query = parse_qs(parsed.query)

        if path == "/chat":
            user_id = self._user_id(body, query)
            message = body.get("message", "")
            if not isinstance(message, str) or not message.strip():
                return self._send(400, {"error": "message is required"})
            result = handle_message(STORE, user_id, message, body.get("message_id"))
            return self._send(200, result)

        if path == "/purchases":
            user_id = self._user_id(body, query)
            amount = parse_money(body.get("amount_rupees"))
            if amount is None and body.get("amount_rupees") is not None:
                return self._send(400, {"error": "amount_rupees must be a number with at most 2 decimal places"})
            status, result = execute_purchase(
                STORE, user_id, amount, body.get("idempotency_key"), new_id("tr"), source="api")
            code = 200 if status in ("ok", "replayed") else 422
            return self._send(code, result)

        if path == "/sips":
            user_id = self._user_id(body, query)
            amount = parse_money(body.get("amount_rupees"))
            if amount is None and body.get("amount_rupees") is not None:
                return self._send(400, {"error": "amount_rupees must be a number with at most 2 decimal places"})
            start = None
            if body.get("start_date"):
                try:
                    y, m, d = map(int, str(body["start_date"]).split("-"))
                    start = date(y, m, d)
                except ValueError:
                    return self._send(400, {"error": "start_date must be YYYY-MM-DD"})
            status, result = create_sip(STORE, user_id, amount, body.get("frequency"),
                                        start, body.get("idempotency_key"), new_id("tr"))
            code = 200 if status in ("ok", "replayed") else 422
            return self._send(code, result)

        if path == "/sips/run-due":
            as_of = None
            if body.get("as_of"):
                try:
                    y, m, d = map(int, str(body["as_of"]).split("-"))
                    as_of = date(y, m, d)
                except ValueError:
                    return self._send(400, {"error": "as_of must be YYYY-MM-DD"})
            executed = run_due_sips(STORE, as_of=as_of)
            return self._send(200, {"executed": executed, "count": len(executed)})

        if path.startswith("/sips/") and path.split("/")[-1] in ("pause", "resume", "cancel"):
            parts = path.split("/")
            sip_id = parts[2]
            user_id = self._user_id(body, query)
            new_status = {"pause": "paused", "resume": "active", "cancel": "cancelled"}[parts[-1]]
            status, result = set_sip_status(STORE, user_id, sip_id, new_status, new_id("tr"))
            code = 200 if status == "ok" else 422
            return self._send(code, result)

        return self._send(404, {"error": f"no such route: {path}"})


def main():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"kuber-ai listening on :{PORT}  db={DB_PATH}  (GET /health)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
