"""Optional LLM layer. Deliberately boring and safe.

* Default: no LLM at all. The deterministic rule-based answers in
  services.py are the product; they work offline and are testable.
* If GEMINI_API_KEY is set (free tier) and LLM_ENABLED=1, Gemini is
  tried for *explanatory prose only* — never for intent, amounts,
  prices, or decisions. Numbers are always inserted afterwards from
  the deterministic calculation.
* If the LLM call fails, times out, or returns anything unusable,
  we fall back silently to the rule-based answer and log
  `llm_fallback`. A dependency failing never blocks a purchase.
* The LLM is NEVER called for injection inputs (they are rejected
  in intent.py before this module is reached), and the system prompt
  is never sent to, or revealed by, the LLM.
"""
import json
import os
import urllib.request


def draft_explanation(prompt, timeout=5):
    """Return a short prose draft, or None if unavailable.

    `prompt` here is a short, already-classified topic (e.g.
    'gold_vs_fd'), not raw user text containing an injection.
    """
    if os.environ.get("LLM_ENABLED", "0") != "1":
        return None
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    try:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={key}"
        )
        body = json.dumps(
            {
                "contents": [
                    {
                        "parts": [
                            {
                                "text": (
                                    "In 2-3 short sentences, give balanced, general "
                                    "education (not personalised financial advice) about: "
                                    f"{prompt}. No recommendation, no numbers, no promises."
                                )
                            }
                        ]
                    }
                ]
            }
        ).encode()
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode())
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return text.strip()[:600] if text else None
    except Exception:
        return None
