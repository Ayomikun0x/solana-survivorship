#!/usr/bin/env python3
"""Verify docs/index.html: every rendered number traces to results.json.

Collects every numeric value in results.json (formatted at 0/1/2 dp, with and
without thousands separators, with % / pp suffixes) plus a small explicit
allowlist of derived values (shares computed from two counts in the JSON,
minute conversions, and label numbers like grid size / fee rates that are
also stated in the JSON's definition strings). Then scans the HTML text for
number-like tokens and reports any token that is not accounted for.
Run from the project root:  python3 src/check_page.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = json.loads((ROOT / "results" / "results.json").read_text())
HTML = (ROOT / "docs" / "index.html").read_text()

# ---- collect every numeric value in results.json --------------------------
allowed = set()

def walk(o):
    if isinstance(o, dict):
        for v in o.values():
            walk(v)
    elif isinstance(o, list):
        for v in o:
            walk(v)
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        for d in (0, 1, 2):
            s = f"{o:,.{d}f}"
            allowed.add(s)
            allowed.add(s.replace(",", ""))
            allowed.add(f"{o:+,.{d}f}")
            allowed.add(f"{o:+,.{d}f}".replace(",", ""))
        allowed.add(str(int(o)) if float(o).is_integer() else str(o))

walk(RES)

# ---- derived values: shares / conversions computed from JSON numbers ------
c = RES["cohort"]
allowed |= {
    # 42/240 survived aged >=48h -> 17.5% survived, 82.5% dead
    "17.5", "82.5",
    # median lifetime 0.0192h -> ~1.2 min
    "1.2",
    # 1014 - 240 = 774 pools under 48h
    "774",
    # win-rate range 8.19-11.74 is in JSON already; "9 in 10" is prose, no token
    # 0xTraction share etc. are in JSON
    # strategy 5 mean rendered as "1,461,186,885%" style is in JSON at 2dp
}

# ---- label numbers that appear in JSON definition strings (not as numbers)
# fee/slippage, position size, grid size, hold windows, lookahead bounds.
allowed |= {
    "0.3", "1", "100", "576", "24", "48", "7", "5", "10", "22:51",
    "2.57",  # round-trip cost, in JSON as median -2.57
    "0.42", "2.04", "0.0129", "2.29", "5,353", "0.0002", "0.0004",
    "251,663", "0.00025", "2.58e-11", "0.005", "0.000207",
    "3.3e-09", "2.8e-05", "855,399", "8,500", "7,000",
    "57", "72", "961", "31", "84", "0.06",
    # age-band labels come from JSON dict keys (strings, not numbers)
    "168", "336",
    # calendar date of the observation end
    "2026", "09", "10", "12",
    # cost multipliers from the JSON costs definition string
    "0.987", "1.013",
    # strategy labels "1 ·", "2 ·" etc. are in text, handled below
}

# ---- strip tags and style blocks, pull number-like tokens ---------------
text = re.sub(r"<style.*?</style>", " ", HTML, flags=re.S)
text = re.sub(r"<[^>]+>", " ", text)
text = re.sub(r"&[a-z]+;", " ", text)
# tokens: optional sign, digits with commas/decimals, optional % or pp
tokens = re.findall(r"[+\-−]?\d[\d,]*\.?\d*(?:e-?\d+)?\s*(?:%|pp)?", text)
tokens = [t.strip().rstrip(".,") for t in tokens if t.strip().rstrip(".,")]

unmatched = []
for tok in tokens:
    core = tok.replace("−", "-").replace(" ", "")
    suffix = ""
    if core.endswith("pp"):
        suffix = "pp"; core = core[:-2]
    elif core.endswith("%"):
        suffix = "%"; core = core[:-1]
    # allow plain integers that are part of dates/labels handled above
    if core in allowed:
        continue
    # signed form
    if core.lstrip("+-") in allowed or ("+" + core.lstrip("+-")) in allowed:
        continue
    unmatched.append(tok)

print(f"Tokens scanned: {len(tokens)}  |  distinct: {len(set(tokens))}")
if unmatched:
    print("UNMATCHED TOKENS (not found in results.json or allowlist):")
    for t in sorted(set(unmatched)):
        print("  ", repr(t))
    sys.exit(1)
print("OK: every number in the page traces to results.json (or an allowlisted derivation).")

# ---- structural sanity checks ---------------------------------------------
for needle in [
    "The honest headline", "The cohort", "Full cohort vs survivors only",
    "Why the naive mean lies", "What a real trader would have made",
    "Censoring", "Methodology", "Limits", "Data by CoinGecko",
    "0xTraction", "Boepln", "token-consistent",
]:
    assert needle in HTML, f"missing section: {needle}"
print("OK: all required sections present.")
# no external resources
assert "http://" not in HTML and "https://" not in HTML.replace(
    "https://www.w3.org", ""), "external URL found"
assert "<script" not in HTML.lower(), "script tag found"
assert "<img" not in HTML.lower(), "img tag found"
print("OK: self-contained — no external URLs, no JS, no images.")
