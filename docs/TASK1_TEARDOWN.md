# Task 1 — Teardown: Kuber.AI → ₹10 digital gold purchase

**Simplify Money · Kuber.AI · 30 Nov 2026, 10:17–10:24 PM IST · Krishna Pandey**

## Proof of the transaction

| | |
|---|---|
| **Amount** | **₹10.00 — 0.0007 g of 24K gold (SafeGold)** |
| **Payment** | **30 Nov 2026, 10:21 PM — TURVAS TECHNOLOGY, ₹10.00, via Zaakpay (UPI)** |
| **Payment ID** | `order_3MppabE23DztwpEASznR80x8N45` |
| **Simplify Money Order ID** | `2090975380` |
| **Implied price** | ₹10.00 ÷ 0.0007 g = **₹14,285.71/g** (no separate rate/fee was visible in the screenshots — see Hesitation 2) |

Screenshots 01–07 in `docs/screenshots/` are the evidence. They are separate captures, not one continuous scroll, so the order below follows their timestamps and the chat's own logic.

## The journey, step by step

| Step | Time | What I did | What Kuber.AI said (exact wording) |
|---|---|---|---|
| 1 | 10:17 PM | Opened Kuber.AI ("Understanding Gold Investments"). It asked: "How can I help you with your finances today?" I typed **"Tell me about gold"**. | "Digital gold on SimplifyMoney is a smart way to invest in gold without the hassle of storing physical bars or jewellery. Here's what you need to know:" |
| 2 | 10:17–10:24 PM | Read the "What is Digital Gold?" card and asked **"How much gold do people usually hold in a portfolio?"** | "What is Digital Gold? It's gold held in secure vaults, bought and sold in rupees. You own real gold — no paper certificates or fund units." Key features: "Buy anytime: Invest ₹10 to ₹50,000 per transaction. Perfect for SIPs (monthly gold investments) starting at ₹100." / "Sell anytime: After holding for 7 days, redeem your gold back to your bank account." / "Gift gold: Send gold to friends or family directly through the app." On allocation: "Gold allocation in a portfolio depends on your goals, risk tolerance, and time horizon. Here's a practical framework: Typical Allocation Ranges: • Conservative investors: 5-10% of portfolio in gold" (the rest is cut off in the screenshot). |
| 3 | 10:24 PM | Kuber.AI steered me to the ₹10 purchase. | "Perfect! To buy ₹10 of digital gold, tap the **Buy Gold** button below. This opens the purchase screen where you'll confirm the amount and complete your first gold investment." Quick Facts: "• You'll own real gold stored securely by SafeGold. • Can sell after 7 days from purchase. • See live gold rates on the checkout screen." Then: "Pro Tip: After this purchase, consider…" (cut off in the screenshot). |
| 4 | 10:18 PM | I replied **"Yes ready"**. | "Great! Tap the **Buy Gold** button below to complete your ₹10 digital gold purchase. The app will show you the exact gold weight, fees, and final amount on the checkout screen. Once purchased, your gold is securely stored and you can sell it anytime after 7 days." |
| 5 | 10:21 PM | Tapped Buy Gold, paid ₹10 by UPI (Zaakpay sheet: "Net Payable ₹10", "PAY BY ANY UPI APP"). | Payment screen: "Payment Successful — You will be redirected in 1 seconds. TURVAS TECHNOLOGY ₹10.00, 30 Nov 2026, 10:21 pm, ID: order_3MppabE23DztwpEASznR80x8N45." |
| 6 | 10:21 PM | Confirmation screen. | "Gold bought — ₹10.00 — 0.0007 g of 24K gold — SafeGold. WHAT HAPPENS NEXT: Safely kept in your locker — Now. Redeem at any partner store — Anytime. Order ID 2090975380." Below it, the upsell: "Start a Gold SIP — Buy a little every month, from ₹100." |

## Where it felt smooth

1. **Zero learning curve.** One question ("Tell me about gold") was enough to get a plain-English explainer, and the very next message already had a concrete next step — no menu, no form, no jargon.
2. **The ₹10 anchor did the work.** Every nudge repeated the same tiny amount (₹10), so the purchase never felt like a commitment. The "Quick Facts" (real gold, SafeGold, sell after 7 days) answered the three doubts a first-time buyer has, in three lines.
3. **Payment and confirmation were instant.** UPI sheet → "Payment Successful" → "Gold bought" in the same minute (10:21 PM), with both IDs on screen. Nothing to chase afterwards.

## Where I hesitated

1. **The quota banner never stopped shouting.** Every chat screenshot shows "✦ 4 of 5 free questions used today" at the top and "⚠ Heads up — 1 of 5 questions left today. You can keep going. At 0 you can upgrade your plan or wait for the midnight reset." I had only asked about gold, yet I was already at 4/5 — the counter counts the bot's own opening turns, not just my questions. It made me rush instead of asking the follow-up I actually wanted (fees, see below).
2. **I never saw the price or the fees before paying.** Kuber.AI promised "See live gold rates on the checkout screen" and "The app will show you the exact gold weight, fees, and final amount on the checkout screen" — but no checkout screenshot in this run shows a rate, a fee, or the 0.0007 g figure before payment. The only pre-payment number visible is "Net Payable ₹10" in the background of the Zaakpay sheet. I only learned the weight (0.0007 g) *after* paying. For ₹10 that is harmless; for ₹5,000 it would not be.
3. **The answers were cut off mid-card.** The "What is Digital Gold?" card, the allocation ranges ("Moderate investors: 10-15% of…"), and the "Pro Tip" are all truncated at the bottom of their screenshots — the chat shows a long card in a short viewport with no clear "read more". I had to guess what followed.

## Three things I would change, and why

1. **Show price, weight and fees in the chat before the Buy Gold button — not only on checkout.** Print one line in Kuber.AI's own message: "₹10.00 = 0.0007 g at ₹14,285.71/g, fees ₹0.00, total ₹10.00." *Why:* the purchase decision is made in the chat, not on the checkout screen. If the number only appears after the user commits to paying, trust is borrowed from the brand instead of earned by the number. This is the change my rebuild (Task 2) makes first: every buy proposal states amount, grams, price/g and source before any confirmation.
2. **Count only the user's questions against the free quota, and say so.** "4 of 5 used" after two user messages feels like a dark pattern, even if it is just counting bot turns. *Why:* the banner's job is to set expectations; as written it creates urgency ("1 left") at exactly the moment the user is deciding whether to trust the product with money. A fair counter — "2 of your 5 questions used" — would keep the same monetisation without the pressure.
3. **Make the Buy Gold button do one thing, and label the lock-in next to it.** The button appears twice with slightly different promises ("complete your first gold investment" / "complete your ₹10 digital gold purchase"), and the 7-day sell lock is only in the small print underneath. Put "Sellable after 7 days" on the button row itself. *Why:* the 7-day lock is the one term that changes what the user owns after paying. Hiding it in Quick Facts while the button shouts "Buy" is how a ₹10 test purchase becomes a support ticket at ₹5,000.

## What this teardown changed in my rebuild (Task 2)

- Buy proposals always quote amount + grams + price/g + price source **before** confirmation, and nothing charges on the first message (explicit "Yes" required).
- The fallback price in the rebuild is ₹14,285.71/g — the price implied by this exact transaction — so the system can still quote a price when the live source is down, and it says so.
- SIPs start at ₹100, purchases at ₹10–₹50,000, sell after 7 days: all three limits are taken from these screenshots, not invented.
