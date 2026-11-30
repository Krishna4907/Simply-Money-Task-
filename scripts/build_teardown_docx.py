"""Build docs/Task1_Teardown_KuberAI.docx from TASK1_TEARDOWN.md content.

Run: python3 scripts/build_teardown_docx.py
Keeps the teardown to ~2 pages: narrow margins, 10.5pt, compact tables,
and only the 3 proof screenshots embedded (all 7 are in docs/screenshots/).
"""
import os
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

BASE = os.path.join(os.path.dirname(__file__), "..")
SHOT = os.path.join(BASE, "docs", "screenshots")

doc = Document()
for section in doc.sections:
    section.top_margin = Inches(0.6)
    section.bottom_margin = Inches(0.6)
    section.left_margin = Inches(0.7)
    section.right_margin = Inches(0.7)
style = doc.styles["Normal"]
style.font.name = "Calibri"
style.font.size = Pt(10)
style.paragraph_format.space_after = Pt(4)


def h(text, size=13):
    p = doc.add_heading(text, level=1)
    for r in p.runs:
        r.font.size = Pt(size)
        r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    return p


def para(text, bold_prefix=None, italic=False):
    p = doc.add_paragraph()
    if bold_prefix:
        r = p.add_run(bold_prefix)
        r.bold = True
    r = p.add_run(text)
    r.italic = italic
    return p


def bullet(text, bold_prefix=None):
    p = doc.add_paragraph(style="List Bullet")
    if bold_prefix:
        r = p.add_run(bold_prefix)
        r.bold = True
    p.add_run(text)
    p.paragraph_format.space_after = Pt(2)
    return p


title = doc.add_heading("Task 1 — Teardown: Kuber.AI to a Rs 10 digital gold purchase", level=0)
for r in title.runs:
    r.font.size = Pt(16)
para("Simplify Money · Kuber.AI · 30 Nov 2026, 10:17–10:24 PM IST · Krishna Pandey", italic=True)

h("Proof of the transaction", 12)
proof = [
    ("Amount", "Rs 10.00 — 0.0007 g of 24K gold (SafeGold)"),
    ("Payment", "30 Nov 2026, 10:21 PM — TURVAS TECHNOLOGY, Rs 10.00, via Zaakpay (UPI)"),
    ("Payment ID", "order_3MppabE23DztwpEASznR80x8N45"),
    ("Simplify Money Order ID", "2090975380"),
    ("Implied price", "Rs 10.00 / 0.0007 g = Rs 14,285.71/g (no separate rate/fee was visible in the screenshots)"),
]
t = doc.add_table(rows=0, cols=2)
t.style = "Light Grid Accent 1"
for k, v in proof:
    cells = t.add_row().cells
    cells[0].text = k
    cells[1].text = v
    for c in cells:
        for p in c.paragraphs:
            p.paragraph_format.space_after = Pt(1)
            for r in p.runs:
                r.font.size = Pt(9)

h("The journey, step by step", 12)
steps = [
    ("1 · 10:17 PM", "Asked “Tell me about gold”.",
     "“Digital gold on SimplifyMoney is a smart way to invest in gold without the hassle of storing physical bars or jewellery. Here’s what you need to know:”"),
    ("2 · 10:17–10:24 PM", "Read “What is Digital Gold?”; asked “How much gold do people usually hold in a portfolio?”",
     "“It’s gold held in secure vaults, bought and sold in rupees. You own real gold — no paper certificates or fund units.” “Buy anytime: Invest Rs 10 to Rs 50,000 per transaction. Perfect for SIPs starting at Rs 100.” “Sell anytime: After holding for 7 days, redeem your gold back to your bank account.” Allocation: “Conservative investors: 5-10% of portfolio in gold” (rest cut off)."),
    ("3 · 10:24 PM", "Kuber.AI steered me to the Rs 10 purchase.",
     "“Perfect! To buy Rs 10 of digital gold, tap the Buy Gold button below. This opens the purchase screen where you’ll confirm the amount and complete your first gold investment.” Quick Facts: “You’ll own real gold stored securely by SafeGold. • Can sell after 7 days from purchase. • See live gold rates on the checkout screen.”"),
    ("4 · 10:18 PM", "Replied “Yes ready”.",
     "“Great! Tap the Buy Gold button below to complete your Rs 10 digital gold purchase. The app will show you the exact gold weight, fees, and final amount on the checkout screen. Once purchased, your gold is securely stored and you can sell it anytime after 7 days.”"),
    ("5 · 10:21 PM", "Paid Rs 10 by UPI (Zaakpay: “Net Payable Rs 10”).",
     "“Payment Successful — You will be redirected in 1 seconds. TURVAS TECHNOLOGY Rs 10.00, 30 Nov 2026, 10:21 pm, ID: order_3MppabE23DztwpEASznR80x8N45.”"),
    ("6 · 10:21 PM", "Confirmation screen.",
     "“Gold bought — Rs 10.00 — 0.0007 g of 24K gold — SafeGold. WHAT HAPPENS NEXT: Safely kept in your locker — Now. Redeem at any partner store — Anytime. Order ID 2090975380.” Upsell below: “Start a Gold SIP — Buy a little every month, from Rs 100.”"),
]
t = doc.add_table(rows=1, cols=3)
t.style = "Light Grid Accent 1"
for i, txt in enumerate(["Step", "What I did", "What Kuber.AI said (exact wording)"]):
    t.rows[0].cells[i].text = txt
for step, did, said in steps:
    cells = t.add_row().cells
    cells[0].text, cells[1].text, cells[2].text = step, did, said
    for c in cells:
        for p in c.paragraphs:
            p.paragraph_format.space_after = Pt(1)
            for r in p.runs:
                r.font.size = Pt(9)

h("Where it felt smooth", 12)
bullet("One question (“Tell me about gold”) was enough to get a plain-English explainer, and the next message already had a concrete next step — no menu, no form, no jargon.", "Zero learning curve. ")
bullet("Every nudge repeated the same tiny amount (Rs 10), so the purchase never felt like a commitment. The “Quick Facts” (real gold, SafeGold, sell after 7 days) answered the three doubts a first-time buyer has, in three lines.", "The Rs 10 anchor did the work. ")
bullet("UPI sheet → “Payment Successful” → “Gold bought” in the same minute (10:21 PM), with both IDs on screen.", "Payment and confirmation were instant. ")

h("Where I hesitated", 12)
bullet("Every chat screenshot shows “4 of 5 free questions used today” and “Heads up — 1 of 5 questions left today… At 0 you can upgrade your plan or wait for the midnight reset.” I had only asked about gold, yet I was already at 4/5 — the counter counts the bot’s own opening turns, not just my questions. It made me rush instead of asking the follow-up I wanted (fees).", "The quota banner never stopped shouting. ")
bullet("Kuber.AI promised “See live gold rates on the checkout screen” and “The app will show you the exact gold weight, fees, and final amount on the checkout screen” — but no checkout screenshot shows a rate, a fee, or the 0.0007 g figure before payment. The only pre-payment number visible is “Net Payable Rs 10”. I learned the weight only after paying. For Rs 10 that is harmless; for Rs 5,000 it would not be.", "I never saw the price or the fees before paying. ")
bullet("The “What is Digital Gold?” card, the allocation ranges (“Moderate investors: 10-15% of…”), and the “Pro Tip” are all truncated at the bottom of their screenshots — a long card in a short viewport with no clear “read more”.", "The answers were cut off mid-card. ")

h("Three things I would change, and why", 12)
bullet("Print one line in Kuber.AI’s own message: “Rs 10.00 = 0.0007 g at Rs 14,285.71/g, fees Rs 0.00, total Rs 10.00.” The purchase decision is made in the chat, not on checkout; if the number only appears after the user commits to paying, trust is borrowed from the brand instead of earned by the number. My rebuild (Task 2) makes this change first.", "1. Show price, weight and fees in the chat before the Buy Gold button. ")
bullet("“4 of 5 used” after two user messages feels like a dark pattern, even if it is just counting bot turns. A fair counter — “2 of your 5 questions used” — keeps the same monetisation without the pressure at the exact moment the user is deciding whether to trust the product with money.", "2. Count only the user’s questions against the free quota, and say so. ")
bullet("The button appears twice with slightly different promises, and the 7-day sell lock is only in the small print. Put “Sellable after 7 days” on the button row itself — it is the one term that changes what the user owns after paying.", "3. Label the lock-in next to the Buy Gold button. ")

h("Screenshots (proof)", 12)
para("Full-resolution screenshots 01–07 are in docs/screenshots/. The three below are the proof of the conversation, the payment, and the purchase.")
for fname, caption in [
    ("01_tell-me-about-gold_1023pm.jpeg", "Fig. 1 — “Tell me about gold”, 10:23 PM."),
    ("06_payment-successful_1021pm.jpeg", "Fig. 2 — Payment Successful, TURVAS TECHNOLOGY, Rs 10.00, 10:21 PM."),
    ("07_gold-bought_1021pm.jpeg", "Fig. 3 — Gold bought, Rs 10.00, 0.0007 g, Order ID 2090975380."),
]:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(os.path.join(SHOT, fname), width=Inches(2.0))
    c = doc.add_paragraph(caption)
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in c.runs:
        r.font.size = Pt(9)
        r.italic = True

out = os.path.join(BASE, "docs", "Task1_Teardown_KuberAI.docx")
doc.save(out)
print("saved", out)
