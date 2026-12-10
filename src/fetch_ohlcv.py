#!/usr/bin/env python3
"""Fetch OHLCV history for every pool in the frozen birth cohort.

CoinGecko Pro API is accessed ONLY via the coingecko.py helper (never curl /
raw requests, never the API key in code, env, logs or chat).

Endpoint semantics VERIFIED 2026-12-10 (see data/ohlcv_fetch_log.md):
- Candles are returned DESCENDING (newest first). Timestamps are Unix
  seconds: daily candles at UTC midnight, 5-min candles on the 5-min grid.
  Series are saved exactly as returned (descending); the engine must sort
  ascending before use.
- before_timestamp: the returned page ENDS at the last REAL (non-empty)
  candle with timestamp <= before_timestamp and extends backwards up to
  `limit` grid slots, with empty intervals filled only between the pool's
  first real candle and that anchor. Empty slots AFTER the last real candle
  and up to before_timestamp are NOT returned. So for the first-48h 5-min
  call, a pool whose last trade in the window was at hour 1 returns only
  ~12 candles ending at hour 1; the empty tail (hour 1 -> 48) is NOT in the
  response. The empty tail is reconstructible locally (flat at last close,
  volume 0) because the window bounds are known: [pool_created_at,
  pool_created_at + 48h]. Per-pool notes record the returned count and the
  last candle timestamp so the engine knows where the real data ends.
- A before_timestamp in the future (pool younger than 48h) works fine: the
  page ends at the pool's most recent real candle.

Per pool, 3 calls:
  1. birth-pool daily OHLCV, full life (limit 1000)
  2. birth-pool 5-min OHLCV, first 48h (aggregate 5, limit 576,
     before_timestamp = created_at + 48h)
  3. token-level daily OHLCV, full life (include_inactive_source=true)

Output: data/ohlcv/<pool_address>.json
  {"pool_address", "base_token_address", "pool_created_at",
   "fetched_at_utc", "daily": [...], "minute5_first48h": [...],
   "token_daily": [...], "notes": "..."}

Resume-safe: pools with a complete existing file are skipped.
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

WORKDIR = Path(__file__).resolve().parent.parent
COHORT = WORKDIR / "data" / "cohort.json"
OUTDIR = WORKDIR / "data" / "ohlcv"
PROGRESS_FILE = WORKDIR / "data" / "ohlcv_progress.json"
HELPER = Path.home() / "workspace" / "custom-connectors" / "custom.coingecko" / "bin" / "coingecko.py"

SLEEP_BETWEEN_CALLS = 0.15
MAX_RETRIES_5XX = 1          # one retry after 5s
MAX_RETRIES_429 = 3          # honour backoff, up to 3 attempts


def call_api(path, params):
    """One call via the helper. Returns (status, body_dict_or_None, raw_err)."""
    cmd = ["python3", str(HELPER), "get", path] + [f"{k}={v}" for k, v in params.items()]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return None, None, "helper timeout after 120s"
    if proc.returncode != 0:
        return None, None, f"helper exit {proc.returncode}: {proc.stderr.strip()[:300]}"
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None, None, f"helper output not JSON: {proc.stdout[:300]}"
    return payload.get("status"), payload.get("body"), None


def call_with_retries(path, params, label):
    """429: back off (60s, then 120s, then 180s). 5xx: retry once after 5s."""
    attempt = 0
    while True:
        status, body, err = call_api(path, params)
        if err is not None:
            return None, None, f"{label}: transport error: {err}"
        if status == 200:
            return status, body, None
        if status == 429:
            attempt += 1
            if attempt > MAX_RETRIES_429:
                return status, body, f"{label}: 429 rate-limited after {attempt} attempts"
            wait = 60 * attempt
            print(f"  [{label}] 429, backing off {wait}s (attempt {attempt})", flush=True)
            time.sleep(wait)
            continue
        if status is not None and 500 <= status < 600:
            attempt += 1
            if attempt > MAX_RETRIES_5XX:
                return status, body, f"{label}: HTTP {status} after retry"
            print(f"  [{label}] HTTP {status}, retrying once after 5s", flush=True)
            time.sleep(5)
            continue
        # 4xx (e.g. 404 pool/token not found) or anything else: do not retry here
        detail = ""
        if isinstance(body, dict):
            detail = json.dumps(body)[:300]
        return status, body, f"{label}: HTTP {status} {detail}"


def ohlcv_list(body):
    try:
        return body["data"]["attributes"]["ohlcv_list"]
    except (KeyError, TypeError):
        return None


def ts_str(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_pool(pool):
    """Returns (record_dict, error_str_or_None)."""
    addr = pool["pool_address"]
    token = pool["base_token_address"]
    created_iso = pool["pool_created_at"]
    created_epoch = int(datetime.fromisoformat(created_iso.replace("Z", "+00:00")).timestamp())
    before48 = created_epoch + 48 * 3600

    calls = [
        ("daily",
         f"/onchain/networks/solana/pools/{addr}/ohlcv/day",
         {"limit": 1000, "include_empty_intervals": "true"}),
        ("minute5_first48h",
         f"/onchain/networks/solana/pools/{addr}/ohlcv/minute",
         {"aggregate": 5, "limit": 576, "before_timestamp": before48,
          "include_empty_intervals": "true"}),
        ("token_daily",
         f"/onchain/networks/solana/tokens/{token}/ohlcv/day",
         {"limit": 1000, "include_empty_intervals": "true",
          "include_inactive_source": "true"}),
    ]

    series = {}
    for key, path, params in calls:
        status, body, err = call_with_retries(path, params, key)
        if err is not None:
            return None, err
        rows = ohlcv_list(body)
        if rows is None:
            return None, f"{key}: HTTP {status} but no ohlcv_list in body: {json.dumps(body)[:300]}"
        series[key] = rows
        time.sleep(SLEEP_BETWEEN_CALLS)

    notes = []
    daily = series["daily"]
    m5 = series["minute5_first48h"]
    tdaily = series["token_daily"]

    notes.append(f"daily={len(daily)} candles"
                 + (f" [{ts_str(daily[-1][0])}..{ts_str(daily[0][0])}]" if daily else " [empty]"))
    notes.append(f"minute5_first48h={len(m5)} candles"
                 + (f" [{ts_str(m5[-1][0])}..{ts_str(m5[0][0])}]" if m5 else " [empty]")
                 + f" window=[{ts_str(created_epoch)}..{ts_str(before48)}]")
    notes.append(f"token_daily={len(tdaily)} candles"
                 + (f" [{ts_str(tdaily[-1][0])}..{ts_str(tdaily[0][0])}]" if tdaily else " [empty]"))

    if not daily:
        notes.append("WARNING: birth-pool daily series empty")
    if not m5:
        notes.append("WARNING: birth-pool 5-min first-48h series empty (no trades in first 48h or pool not indexed)")
    if not tdaily:
        notes.append("WARNING: token-level daily series empty/missing")
    if daily and daily[0][4] == 0:
        notes.append("birth pool flatlined at $0 on latest daily candle (likely graduated / drained)")
    if m5 and len(m5) < 576:
        last_m5 = m5[0][0]
        if last_m5 < before48 - 300:
            notes.append(
                f"5-min page ends at last real trade {ts_str(last_m5)}; "
                f"empty tail to {ts_str(before48)} NOT returned by API "
                f"(before_timestamp anchors page at last real candle) - "
                f"expand locally as flat at last close, volume 0")
    if len(daily) >= 1000:
        notes.append("WARNING: daily hit 1000-candle limit, series may be truncated (unexpected for <=14d pools)")

    record = {
        "pool_address": addr,
        "base_token_address": token,
        "pool_created_at": created_iso,
        "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "daily": daily,
        "minute5_first48h": m5,
        "token_daily": tdaily,
        "notes": "; ".join(notes),
    }
    return record, None


def load_progress(progress_file):
    if progress_file.exists():
        try:
            return json.loads(progress_file.read_text())
        except json.JSONDecodeError:
            pass
    return {"done": [], "failed": {}}


def save_progress(progress_file, progress):
    progress_file.write_text(json.dumps(progress, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0, help="0-based shard index")
    ap.add_argument("--shards", type=int, default=1, help="total shard count")
    ap.add_argument("--log-prefix", default="", help="prefix for per-shard log lines")
    args = ap.parse_args()

    progress_file = (WORKDIR / "data" / f"ohlcv_progress_shard{args.shard}.json"
                     if args.shards > 1 else PROGRESS_FILE)
    cohort = json.loads(COHORT.read_text())
    pools = [p for i, p in enumerate(cohort["pools"]) if i % args.shards == args.shard]
    OUTDIR.mkdir(parents=True, exist_ok=True)
    progress = load_progress(progress_file)
    done = set(progress.get("done", []))
    failed = dict(progress.get("failed", {}))
    total = len(pools)

    print(f"cohort: {total} pools; already done: {len(done)}; previously failed: {len(failed)}", flush=True)

    for i, pool in enumerate(pools, 1):
        addr = pool["pool_address"]
        out_path = OUTDIR / f"{addr}.json"
        if addr in done and out_path.exists():
            continue
        record, err = fetch_pool(pool)
        if err is not None:
            failed[addr] = err
            print(f"[{i}/{total}] FAIL {addr}: {err}", flush=True)
        else:
            out_path.write_text(json.dumps(record))
            done.add(addr)
            failed.pop(addr, None)
            print(f"[{i}/{total}] OK {addr} "
                  f"daily={len(record['daily'])} m5={len(record['minute5_first48h'])} "
                  f"tdaily={len(record['token_daily'])}", flush=True)
        progress = {"done": sorted(done), "failed": failed}
        save_progress(progress_file, progress)

    # One retry pass over failed pools
    if failed:
        print(f"\nRetrying {len(failed)} failed pools once...", flush=True)
        still_failed = {}
        for addr, prev_err in list(failed.items()):
            pool = next(p for p in pools if p["pool_address"] == addr)
            record, err = fetch_pool(pool)
            if err is not None:
                still_failed[addr] = f"{prev_err} | retry: {err}"
                print(f"  RETRY FAIL {addr}: {err}", flush=True)
            else:
                (OUTDIR / f"{addr}.json").write_text(json.dumps(record))
                done.add(addr)
                print(f"  RETRY OK {addr}", flush=True)
            save_progress(progress_file, {"done": sorted(done), "failed": still_failed})
        failed = still_failed

    print(f"\nDONE. ok={len(done)} failed={len(failed)}", flush=True)
    for addr, err in failed.items():
        print(f"  FAILED {addr}: {err}", flush=True)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
