# OHLCV fetch log — CoinGecko x Superteam Long Tail backtester

Cohort: 1,014 Solana pools frozen in `data/cohort.json` (intake 2026-12-10 21:28–21:29 UTC).
Fetch run: 2026-12-10 ~22:31–22:51 WAT (21:31–21:51 UTC), ~20 minutes, 3 parallel shards
(`src/fetch_ohlcv.py --shard N --shards 3`; first single-process attempt stopped after
14 pools and replaced by the sharded run for speed — the 14 already-fetched files were kept).

## Result

- **Pools fetched OK: 1,014 / 1,014**
- **Pools failed: 0** (no retry pass was needed; the script would have retried each failed pool once)
- **API calls: ~3,042** (3 per pool) — ~0.6% of the 500,000/month Analyst quota
- **Rate/quota problems: none.** Zero 429s, zero 5xx, zero transport errors.
- All calls went through `~/workspace/custom-connectors/custom.coingecko/bin/coingecko.py`
  (CoinGecko Pro API). The API key appears nowhere in code, logs or files.

## Totals (candles fetched)

| Series | Total candles | Median / pool | Min | Max |
|---|---|---|---|---|
| `daily` (birth pool, full life) | 1,280 | 1 | 1 | 11 |
| `minute5_first48h` (birth pool, first 48h) | 28,763 | 2 | 1 | 576 |
| `token_daily` (token level, full life) | 1,413 | 1 | 1 | 128 |
| **Grand total** | **31,456** | | | |

- No pool returned an empty series (every pool has >= 1 candle in all three series).
- Only **2 pools** returned the full 576-candle 5-min page. Median 5-min count is 2 —
  most pools traded in only 1–2 five-minute buckets in their first 48h (or are younger
  than 48h and have barely traded). This is the cohort's real behaviour, not a fetch gap.
- No pool's latest daily close is exactly $0 (0 flatlined), but many closes are ~1e-11 —
  effectively dead. `token_daily` max 128: token-level series can predate the birth pool
  (the token existed before this pool was created).

## Endpoint-semantics verification (done on 2 pools before the bulk run)

Verified on `9PXdR5QSWjTbrzpHQT3RmaKvDfX4w9AdU9vA1XEe7Bi1` (SCAT, created 2026-12-10T21:28:01Z)
and `3dGY3VyFi81FnnJruK2Cb1nLp5JY3dtdip5LBnk5wuUC` (CHARACTER, created 2026-11-30T21:28:24Z).

1. **Candle order: DESCENDING (newest first)** for daily and 5-min series. Timestamps are
   Unix seconds: daily candles at UTC midnight, 5-min candles on the 5-min grid.
   Rows are `[timestamp, open, high, low, close, volume]` as documented.
   Series are saved exactly as returned (descending) — **the strategy engine must sort
   ascending before use.**
2. **`before_timestamp` does NOT return a clean grid window.** The returned page ENDS at
   the last REAL (non-empty) candle with timestamp <= `before_timestamp` and extends
   backwards up to `limit` grid slots, with empty intervals filled only between the pool's
   first real candle and that anchor. Empty slots AFTER the last real candle and up to
   `before_timestamp` are NOT returned.
   - Evidence: CHARACTER pool, `before_timestamp` = created+48h (2026-12-02T21:28:24Z),
     limit=576 → returned **1 candle** (2026-11-30 21:25, the creation bucket, vol 1590).
     The pool's only trade in its first 48h was that one burst; the empty tail
     (hour ~0.1 → 48) was not returned. Same call with `before_timestamp` = 2026-12-10T16:15
     (after a later real trade at 16:10) returned the expected 10 candles 16:10 → 15:25,
     descending, with volume-0 fills.
   - A `before_timestamp` in the future (pool younger than 48h) works fine: the page ends
     at the pool's most recent real candle (SCAT pool returned its 1 candle so far).
   - Consequence: **1,011 of 1,014 pools have a truncated 5-min page** — the returned
     `minute5_first48h` ends at the pool's last real trade inside the first 48h, not at
     created+48h. The missing tail is all empty intervals and is **reconstructible locally**
     as flat at last close, volume 0, because the window bounds are known
     (`pool_created_at` → `pool_created_at + 48h`). Each file's `notes` records the
     returned count, the first/last candle timestamps, the window bounds, and flags the
     truncation explicitly. The engine must expand the tail itself — do NOT treat the
     returned series as the complete 48h grid.
3. **Token-level daily OHLCV works** with `include_inactive_source=true` (CHARACTER token:
   11 daily candles, descending, volume-0 fills between real candles).

## Files

- Fetch script: `src/fetch_ohlcv.py` (resume-safe: skips pools with a complete existing file;
  per-shard progress in `data/ohlcv_progress_shard{0,1,2}.json`)
- Per-pool data: `data/ohlcv/<pool_address>.json` (1,014 files) — fields:
  `pool_address`, `base_token_address`, `pool_created_at`, `fetched_at_utc`,
  `daily`, `minute5_first48h`, `token_daily`, `notes`
- Run logs: `data/ohlcv_run.log` (aborted single-process attempt, 14 pools),
  `data/ohlcv_run_shard{0,1,2}.log` (338 pools each, all OK)

## Notes for the strategy engine

- Nothing was invented or filled in: every file contains exactly what the API returned.
- Sort all series ascending by timestamp before use.
- Expand `minute5_first48h` tails locally where `notes` flags truncation (flat at last
  close, volume 0, from last returned candle to `pool_created_at + 48h`). For pools
  younger than 48h at fetch time, the tail is future time — nothing to expand.
- `token_daily` is the series that continues past pump.fun graduation (birth pool drains
  to ~$0 while the token keeps trading elsewhere); prefer it for full-life returns.
