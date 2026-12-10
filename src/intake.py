#!/usr/bin/env python3
"""Intake worker for the CoinGecko x Superteam Long Tail hackathon backtester.

Captures a BIRTH COHORT of Solana pools via the CoinGecko Pro megafilter
endpoint and freezes it to data/cohort.json BEFORE the discovery index sheds
the dead pools.

Design (do not "improve" without thinking about survivorship bias):
- Age windows, freshest first. Within each window, sort=pool_created_at_desc
  and take pools in the order the API returns them.
- NEVER filter intake by reserve, volume, FDV or any current-state field.
  That would reintroduce the survivorship bias this product exists to remove.
- Per-window page caps spread the ~1,000-pool target across ages instead of
  letting the flood of newest pools eat the whole sample.
- Deduplicate by pool address across windows (ages can straddle a boundary).
- A window stops early when a page comes back short (<20) or empty: that is
  the last page the discovery index has for that age band.

API access goes ONLY through the coingecko.py helper (it handles auth via the
stored credential). The key never appears in code, env vars or logs.
"""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HELPER = [
    "python3",
    str(Path.home() / "workspace/custom-connectors/custom.coingecko/bin/coingecko.py"),
    "get",
    "/onchain/pools/megafilter",
]

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"

# (min_h, max_h, max_pages) — freshest first; fresh windows get more pages.
WINDOWS = [
    (0, 1, 6),
    (1, 2, 6),
    (2, 4, 6),
    (4, 8, 5),
    (8, 12, 4),
    (12, 24, 5),
    (24, 36, 4),
    (36, 48, 4),
    (48, 72, 4),
    (72, 96, 2),
    (96, 120, 2),
    (120, 168, 2),
    (168, 240, 1),
    (240, 336, 1),
]

POLITE_SLEEP = 0.2          # seconds between calls (Analyst: 500 req/min)
MAX_429_RETRIES = 3
RETRY_429_SLEEP = 60        # helper does not surface Retry-After; back off hard
RETRY_500_SLEEP = 5


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_page(min_h: int, max_h: int, page: int):
    """One megafilter page via the helper. Returns (status, body_dict_or_None)."""
    cmd = HELPER + [
        "networks=solana",
        "sort=pool_created_at_desc",
        f"pool_created_hour_min={min_h}",
        f"pool_created_hour_max={max_h}",
        f"page={page}",
        "include=base_token,dex",
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    try:
        parsed = json.loads(out.stdout)
    except json.JSONDecodeError:
        return None, {"error": "helper output not JSON", "stdout": out.stdout[:500], "stderr": out.stderr[:500]}
    return parsed.get("status"), parsed.get("body")


def fetch_page_with_retries(min_h, max_h, page, log_lines):
    """429 -> back off and retry; 500 -> retry once after 5s, then gap."""
    attempts_429 = 0
    tried_500 = False
    while True:
        status, body = fetch_page(min_h, max_h, page)
        if status == 200 and isinstance(body, dict) and "data" in body:
            return body, None
        if status == 429:
            attempts_429 += 1
            if attempts_429 > MAX_429_RETRIES:
                return None, f"429 rate-limited after {MAX_429_RETRIES} retries"
            log_lines.append(
                f"  ! 429 on {min_h}-{max_h}h p{page}, backing off {RETRY_429_SLEEP}s "
                f"(attempt {attempts_429}/{MAX_429_RETRIES})"
            )
            time.sleep(RETRY_429_SLEEP)
            continue
        if status == 500 and not tried_500:
            tried_500 = True
            log_lines.append(f"  ! 500 on {min_h}-{max_h}h p{page}, retrying once after {RETRY_500_SLEEP}s")
            time.sleep(RETRY_500_SLEEP)
            continue
        return None, f"HTTP {status}: {str(body)[:300]}"


def bare(addr_id: str) -> str:
    """'solana_<address>' -> '<address>'."""
    return addr_id.split("_", 1)[1] if "_" in addr_id else addr_id


def extract_pool(pool: dict, included: dict, window_label: str, intake_ts: str) -> dict:
    attrs = pool.get("attributes", {})
    rels = pool.get("relationships", {})
    base_ref = rels.get("base_token", {}).get("data") or {}
    quote_ref = rels.get("quote_token", {}).get("data") or {}
    dex_ref = rels.get("dex", {}).get("data") or {}
    base = included.get(("token", base_ref.get("id", "")), {})
    base_attrs = base.get("attributes", {}) if isinstance(base, dict) else {}
    quote = included.get(("token", quote_ref.get("id", "")), {})
    quote_attrs = quote.get("attributes", {}) if isinstance(quote, dict) else {}

    def fnum(v):
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    return {
        "pool_id": pool.get("id"),
        "pool_address": attrs.get("address") or bare(pool.get("id", "")),
        "pool_name": attrs.get("name"),
        "base_token_address": base_attrs.get("address") or bare(base_ref.get("id", "")),
        "base_token_symbol": base_attrs.get("symbol"),
        "base_token_name": base_attrs.get("name"),
        "quote_token_address": quote_attrs.get("address") or bare(quote_ref.get("id", "")),
        "quote_token_symbol": quote_attrs.get("symbol"),
        "dex_id": dex_ref.get("id"),
        "pool_created_at": attrs.get("pool_created_at"),
        "reserve_in_usd_at_intake": fnum(attrs.get("reserve_in_usd")),
        "fdv_usd_at_intake": fnum(attrs.get("fdv_usd")),
        "age_window_hours": window_label,
        "intake_timestamp_utc": intake_ts,
    }


def main() -> int:
    started = utcnow()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    log_lines = [f"# Intake log — {started} UTC", ""]

    seen: set[str] = set()
    pools: list[dict] = []
    windows_meta = []
    gaps: list[str] = []
    total_returned = 0

    for min_h, max_h, max_pages in WINDOWS:
        label = f"{min_h}-{max_h}h"
        pages_done = 0
        returned = 0
        kept = 0
        log_lines.append(f"## Window {label} (max {max_pages} pages)")
        for page in range(1, max_pages + 1):
            body, err = fetch_page_with_retries(min_h, max_h, page, log_lines)
            if err:
                gaps.append(f"{label} p{page}: {err}")
                log_lines.append(f"  GAP {label} p{page}: {err} — moving on")
                break
            # Cache the raw page for audit/reproducibility.
            raw_path = RAW_DIR / f"megafilter_{min_h}_{max_h}_p{page}.json"
            raw_path.write_text(json.dumps(body))
            data = body.get("data", [])
            included = {
                (item.get("type"), item.get("id")): item
                for item in body.get("included", [])
            }
            pages_done += 1
            returned += len(data)
            intake_ts = utcnow()
            for pool in data:
                pid = pool.get("id")
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                pools.append(extract_pool(pool, included, label, intake_ts))
                kept += 1
            log_lines.append(f"  p{page}: {len(data)} returned, {kept} kept so far in window")
            time.sleep(POLITE_SLEEP)
            if len(data) < 20:
                log_lines.append(f"  short page ({len(data)} < 20) — last page for this window")
                break
        total_returned += returned
        windows_meta.append({
            "min_h": min_h, "max_h": max_h, "pages": pages_done,
            "pools_returned": returned, "pools_kept": kept,
        })
        log_lines.append(f"  window total: {returned} returned, {kept} kept\n")

    finished = utcnow()
    cohort = {
        "meta": {
            "intake_started_utc": started,
            "intake_finished_utc": finished,
            "windows": windows_meta,
            "total_pools": len(pools),
            "deduped": total_returned - len(pools),
            "gaps": gaps,
            "notes": (
                "Stated sample, not a full census; newest-first within each age "
                "window; oldest windows under-represent deaths because discovery "
                "sheds dead pools as they age."
            ),
        },
        "pools": pools,
    }
    (DATA_DIR / "cohort.json").write_text(json.dumps(cohort, indent=1))

    log_lines.append("## Summary")
    log_lines.append(f"- Started: {started} UTC, finished: {finished} UTC")
    log_lines.append(f"- Total pools captured: {len(pools)}")
    log_lines.append(f"- Total returned across windows: {total_returned}")
    log_lines.append(f"- Duplicates removed: {total_returned - len(pools)}")
    log_lines.append(f"- Gaps/errors: {len(gaps)}")
    for g in gaps:
        log_lines.append(f"  - {g}")
    log_lines.append("")
    log_lines.append("## Honesty caveats")
    log_lines.append("- This is a stated sample, not a full census: per-window page caps mean each")
    log_lines.append("  window contributes only its newest pools (sort=pool_created_at_desc).")
    log_lines.append("- Oldest windows under-represent deaths: CoinGecko's discovery index sheds")
    log_lines.append("  dead pools as they age, so the 7–14d bands are biased toward survivors.")
    log_lines.append("- No intake filtering was applied on reserve, volume, FDV or any other")
    log_lines.append("  current-state field; pools were taken in API return order.")
    log_lines.append("- reserve_in_usd / fdv_usd are snapshots at intake time, context only.")
    (DATA_DIR / "intake_log.md").write_text("\n".join(log_lines) + "\n")

    print(f"Done: {len(pools)} pools, {total_returned} returned, "
          f"{total_returned - len(pools)} dupes, {len(gaps)} gaps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
