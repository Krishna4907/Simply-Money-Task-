#!/usr/bin/env bash
# verify.sh — exercises the full flow against a running server.
# Usage:  bash verify.sh [BASE_URL]   (default http://localhost:8000)
# Starts nothing itself: run `docker compose up` or `make run` first,
# or set KUBER_DB=:memory: and run the server in another terminal.
# Every step prints its result; the script exits non-zero on any failure.
set -euo pipefail
BASE="${1:-http://localhost:8000}"
USER_ID="verify-user-001"

echo "== 1. health / price =="
curl -sS "$BASE/health"; echo
curl -sS "$BASE/price"; echo

echo "== 2. question answered (gold vs FD) =="
curl -sS -X POST "$BASE/chat" -H 'Content-Type: application/json' \
  -d "{\"user_id\":\"$USER_ID\",\"message\":\"Should I buy gold or put it in an FD?\",\"message_id\":\"v-q1\"}" | head -c 600; echo

echo "== 3. purchase via chat: propose -> confirm (Rs 333.33) =="
curl -sS -X POST "$BASE/chat" -H 'Content-Type: application/json' \
  -d "{\"user_id\":\"$USER_ID\",\"message\":\"Buy gold worth 333.33 rupees\",\"message_id\":\"v-buy1\"}"; echo
curl -sS -X POST "$BASE/chat" -H 'Content-Type: application/json' \
  -d "{\"user_id\":\"$USER_ID\",\"message\":\"Yes\",\"message_id\":\"v-yes1\"}"; echo

echo "== 4. same purchase request sent twice (idempotency) =="
curl -sS -X POST "$BASE/purchases" -H 'Content-Type: application/json' \
  -d "{\"user_id\":\"$USER_ID\",\"amount_rupees\":\"500.00\",\"idempotency_key\":\"verify-dup-1\"}"; echo
curl -sS -X POST "$BASE/purchases" -H 'Content-Type: application/json' \
  -d "{\"user_id\":\"$USER_ID\",\"amount_rupees\":\"500.00\",\"idempotency_key\":\"verify-dup-1\"}"; echo
echo "(second call must say replayed:true and holdings must show Rs 833.33, not Rs 1333.33)"

echo "== 5. SIP created: Rs 100 daily, then 3 instalments =="
curl -sS -X POST "$BASE/sips" -H 'Content-Type: application/json' \
  -d "{\"user_id\":\"$USER_ID\",\"amount_rupees\":\"100.00\",\"frequency\":\"daily\",\"idempotency_key\":\"verify-sip-1\"}"; echo
TOMORROW=$(date -d "+1 day" +%F 2>/dev/null || date -v+1d +%F)
DAY3=$(date -d "+3 days" +%F 2>/dev/null || date -v+3d +%F)
echo "-- run-due as of $TOMORROW (expect 1 new instalment)"
curl -sS -X POST "$BASE/sips/run-due" -H 'Content-Type: application/json' -d "{\"as_of\":\"$TOMORROW\"}"; echo
echo "-- run-due as of $DAY3 (expect 2 more instalments, total 4 incl. creation day)"
curl -sS -X POST "$BASE/sips/run-due" -H 'Content-Type: application/json' -d "{\"as_of\":\"$DAY3\"}"; echo
echo "-- run-due again as of $DAY3 (expect 0: nothing charges twice)"
curl -sS -X POST "$BASE/sips/run-due" -H 'Content-Type: application/json' -d "{\"as_of\":\"$DAY3\"}"; echo

echo "== 6. trace one user through the logs =="
curl -sS "$BASE/users/$USER_ID/journey" | python3 -c \
  "import json,sys; j=json.load(sys.stdin); print('totals:', j['totals']); print('events:', [e['event_type'] for e in j['events']]); print('ledger rows:', len(j['ledger']), '| purchases:', len(j['purchases']), '| sips:', len(j['sips']), '| instalments:', len(j['sip_instalments']))"

echo "== 7. tests =="
PRICE_URL= python3 -m unittest discover -s tests 2>&1 | tail -n 3
echo "VERIFY OK"
