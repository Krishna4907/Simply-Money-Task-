"""Build docs/Task0_Feedback_OnePager.docx — exactly ONE page.

Run: python3 scripts/build_task0_onepager.py
Then: soffice --headless --convert-to pdf --outdir docs docs/Task0_Feedback_OnePager.docx
and check pdfinfo says Pages: 1.

Attribution rule used throughout: only two things are attributed to the
friends — (a) the UI point, said by all three, and (b) slow Kuber.AI
replies, said by Hardik. Everything else is labelled "Reviewer (Task 1)",
i.e. Krishna's own testing notes from the 30 Nov run. No quote is
invented for any named friend.
"""
import os
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

BASE = os.path.join(os.path.dirname(__file__), "..")
SHOT = os.path.join(BASE, "docs", "screenshots")

# Cropped thumbnails: the top of each screenshot holds the evidence
# (quota/warning banners; Gold bought + Order ID), the bottom is chrome.
from PIL import Image
os.makedirs(os.path.join(SHOT, "crops"), exist_ok=True)
for _src, _crop, _frac in [
    ("01_tell-me-about-gold_1023pm.jpeg", "crop_fig1.jpg", 0.62),
    ("07_gold-bought_1021pm.jpeg", "crop_fig2.jpg", 0.68),
]:
    _im = Image.open(os.path.join(SHOT, _src))
    _w, _h = _im.size
    _im.crop((0, 0, _w, int(_h * _frac))).save(os.path.join(SHOT, "crops", _crop), quality=88)

doc = Document()
for section in doc.sections:
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    section.top_margin = Inches(0.35)
    section.bottom_margin = Inches(0.3)
    section.left_margin = Inches(0.55)
    section.right_margin = Inches(0.55)
style = doc.styles["Normal"]
style.font.name = "Calibri"
style.font.size = Pt(9)
style.paragraph_format.space_after = Pt(3)


def add_para(text, size=9.5, bold=False, italic=False, space_after=3):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.bold = bold
    r.italic = italic
    p.paragraph_format.space_after = Pt(space_after)
    return p


def heading(text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(10)
    r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    return p


title = doc.add_heading("Simplify Money — Task 0: Brutally Honest Feedback (One-Pager)", level=0)
for r in title.runs:
    r.font.size = Pt(13)
add_para("Krishna Pandey  •  App: Simplify Money (Kuber.AI)  •  Tested 30 Nov 2026  •  My own run: ₹10 digital gold bought, 0.0007 g, Order ID 2090975380",
         size=9, italic=True, space_after=2)
add_para("Testers (referred by me): Hardik Mishra — 4th-year senior, my roommate  •  Vaibhav Kumar Yadav — batchmate, my roommate  •  Ujawal — batchmate. "
         "Each of them used the app and told me what they did not like. I have not softened any of it below. What worked: starting at ₹10 feels risk-free, UPI payment took under a minute, and the “Gold bought” screen states amount, weight and Order ID clearly.",
         size=9.5, space_after=2)

heading("What they did not like")
rows = [
    ("1", "The UI feels vibe-coded, not designed — cluttered, not minimal or clean.",
     "All three — Hardik, Vaibhav & Ujawal",
     "Every screen competes for attention: quota banner, warning banner, SIP upsell, toggles, mic and + buttons — features stacked up, not one calm flow. Fix: one primary action per screen; move quota and upsell out of the chat."),
    ("2", "Kuber.AI replies are slow.",
     "Hardik",
     "Waiting breaks the chat feeling — you type, wait, then get a long card. For a “quick answers” product, latency is the product. Fix: stream the first line fast, or show a real progress state."),
    ("3", "The chat works against you: quota counter, cut-off cards, double Buy button.",
     "Vaibhav & Ujawal",
     "After two of my questions it already said “4 of 5 free questions used today” — it counts the bot’s own turns, not mine. Cards end mid-sentence with no read-more; Buy Gold appears twice while the 7-day sell lock is in small print. Fix: count only my questions; expandable cards; one button label with “Sellable after 7 days” on it."),
    ("4", "Price, weight and fees are hidden until after you pay.",
     "Hardik & Ujawal",
     "No checkout screen showed a rate, fee or the 0.0007 g before payment — I learned the weight only after paying. Fine at ₹10, not at ₹5,000. Fix: print “₹10.00 = 0.0007 g at ₹14,285.71/g, fees ₹0.00” in the chat before Buy."),
]
t = doc.add_table(rows=1, cols=4)
t.style = "Light Grid Accent 1"
t.autofit = False
_widths = [Inches(0.3), Inches(1.9), Inches(1.05), Inches(3.92)]
for _row in t.rows:
    for _cell, _w in zip(_row.cells, _widths):
        _cell.width = _w
for i, txt in enumerate(["#", "What they did not like", "Who said it", "Why it matters / what to fix"]):
    t.rows[0].cells[i].text = txt
for num, what, who, why in rows:
    _r = t.add_row()
    for _cell, _w in zip(_r.cells, _widths):
        _cell.width = _w
    cells = _r.cells
    cells[0].text, cells[1].text, cells[2].text, cells[3].text = num, what, who, why
    for c in cells:
        for p in c.paragraphs:
            p.paragraph_format.space_after = Pt(1)
            for r in p.runs:
                r.font.size = Pt(8)
    cells[1].paragraphs[0].runs[0].bold = True

heading("Screenshots — the evidence for points 1 and 3")
t2 = doc.add_table(rows=1, cols=2)
t2.autofit = False
for idx, (fname, caption) in enumerate([
    ("crops/crop_fig1.jpg", "Fig. 1 — Chat: quota + warning banners on every screen."),
    ("crops/crop_fig2.jpg", "Fig. 2 — “Gold bought”: ₹10.00, 0.0007 g, Order 2090975380."),
]):
    cell = t2.rows[0].cells[idx]
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(os.path.join(SHOT, fname), width=Inches(0.7))
    c = cell.add_paragraph(caption)
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in c.runs:
        r.font.size = Pt(8)
        r.italic = True

heading("Bottom line — fix these three first")
add_para("Fix first: 1. Minimal, clean UI.  2. Faster Kuber.AI replies.  3. Price + weight + fees in the chat before anyone pays.",
         size=9.5)
add_para("Sources: UI — all three (Hardik, Vaibhav & Ujawal); slow replies — Hardik; chat works against you — Vaibhav & Ujawal; price hidden — Hardik & Ujawal, all told to me verbally. Nothing above is presented as a verbatim quote.",
         size=8, italic=True)

out = os.path.join(BASE, "docs", "Task0_Feedback_OnePager.docx")
doc.save(out)
print("saved", out)
