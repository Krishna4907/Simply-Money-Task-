# test_api.ps1 — PowerShell-native API calls (no curl quoting problems).
# Run in VS Code's PowerShell terminal, with the server running:
#   python -m app.main
# Then:  .\scripts\test_api.ps1
$base = "http://localhost:8000"
$user = "ps-user-001"

function Post($path, $body) {
    Invoke-RestMethod -Uri "$base$path" -Method Post `
        -ContentType "application/json" -Body ($body | ConvertTo-Json)
}

Write-Host "== health =="; Invoke-RestMethod "$base/health" | ConvertTo-Json
Write-Host "== FD question =="; (Post "/chat" @{user_id=$user; message="Should I buy gold or put it in an FD?"; message_id="p-q1"}).reply
Write-Host "== buy proposal =="; (Post "/chat" @{user_id=$user; message="Buy gold worth 333.33 rupees"; message_id="p-buy1"}).reply
Write-Host "== confirm =="; (Post "/chat" @{user_id=$user; message="Yes"; message_id="p-yes1"}).reply
Write-Host "== duplicate purchase (second must be replayed) =="
Post "/purchases" @{user_id=$user; amount_rupees="500.00"; idempotency_key="ps-dup-1"} | ConvertTo-Json
Post "/purchases" @{user_id=$user; amount_rupees="500.00"; idempotency_key="ps-dup-1"} | ConvertTo-Json
Write-Host "== SIP =="; Post "/sips" @{user_id=$user; amount_rupees="100.00"; frequency="daily"; idempotency_key="ps-sip-1"} | ConvertTo-Json
Write-Host "== journey totals =="; (Invoke-RestMethod "$base/users/$user/journey").totals | ConvertTo-Json
