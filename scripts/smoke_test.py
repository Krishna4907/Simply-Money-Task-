"""Smoke test — no curl, no shell quoting. Just run it.

Windows (PowerShell):  python scripts/smoke_test.py
Mac / Linux:            python3 scripts/smoke_test.py

Needs the server running first:  python -m app.main
(or `docker compose up`). Uses only the standard library.
"""
import json
import urllib.request

BASE = "http://localhost:8000"
USER = "smoke-user-001"


def call(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def main():
    print("1. health:", call("GET", "/health"))
    print("2. FD question:", call("POST", "/chat", {
        "user_id": USER, "message": "Should I buy gold or put it in an FD?", "message_id": "s-q1"})[1].get("reply", "")[:120])
    print("3. buy proposal:", call("POST", "/chat", {
        "user_id": USER, "message": "Buy gold worth 333.33 rupees", "message_id": "s-buy1"})[1].get("reply", ""))
    print("4. confirm:", call("POST", "/chat", {
        "user_id": USER, "message": "Yes", "message_id": "s-yes1"})[1].get("reply", ""))
    print("5. duplicate purchase (must be replayed):", call("POST", "/purchases", {
        "user_id": USER, "amount_rupees": "500.00", "idempotency_key": "smoke-dup-1"}))
    print("   again:", call("POST", "/purchases", {
        "user_id": USER, "amount_rupees": "500.00", "idempotency_key": "smoke-dup-1"})[1].get("replayed"))
    print("6. SIP daily 100:", call("POST", "/sips", {
        "user_id": USER, "amount_rupees": "100.00", "frequency": "daily", "idempotency_key": "smoke-sip-1"})[1])
    print("7. journey totals:", call("GET", f"/users/{USER}/journey")[1].get("totals"))
    print("SMOKE TEST DONE")


if __name__ == "__main__":
    main()
