#!/usr/bin/env python3
"""
Long-tail backtester engine — CoinGecko x Superteam Long Tail hackathon.

Pure functions over the frozen local data in data/cohort.json and
data/ohlcv/<pool_address>.json. No network calls, no API calls.
Re-running this file reproduces results/results.json and results/summary.md.

DEFINITIONS (stated exactly; also repeated in the outputs)
-----------------------------------------------------------
* Observation end: 10 Dec 2026 22:51 WAT = 10 Dec 2026 21:51 UTC (fetch time).
* SURVIVOR: a pool whose token_daily series has a candle dated 2026-12-09
  or 2026-12-10 with volume > 0. Everything else is DEAD.
* Entry price: close of the first 5-minute bucket with a real trade, where
  the bucket grid is the 576 five-minute buckets starting at pool_created_at
  (aligned to the 5-minute grid, i.e. first bucket starts at
  floor(pool_created_at / 300) * 300). A "real trade" is a 5-min candle with
  volume > 0. The API returns zero-volume flat candles (open=high=low=close
  = previous close) as filler for empty buckets inside the returned page;
  those are NOT trades. The bucket containing pool creation counts: a pool
  did not exist before its creation time, so every trade inside that bucket
  happened after creation, and the bucket's close is realised after
  creation. If a pool has NO 5-min trade at all it is "unenterable" and is
  excluded from strategy returns (count reported).
* Exit valuation: exit at the last traded close at or before the exit time.
  Two variants, reported for every strategy:
    (a) mark-to-last-trade: a position with no trade after entry is valued
        at its entry price (the last traded close is the entry trade).
    (b) conservative zero-recovery: a position with no trade after entry is
        valued at 0 (total loss).
  "No exit trade" means no real (volume > 0) trade strictly after the entry
  bucket and at or before the exit time.
* Costs (assumptions, applied identically to both cohort views): 0.3% fee
  per side + 1% slippage per side. Buy factor 1.013, sell factor 0.987.
  Gross return = exit/entry - 1. Net return =
  (exit*0.987)/(entry*1.013) - 1. A zero-recovery position returns -100%.
* Position sizing: equal weight, $100 notional per entered pool.
* Hold windows run from pool_created_at (buy at creation), not from the
  entry candle. If the exit time falls after the observation end, the hold
  is right-censored: the exit is the last traded close observed before the
  observation end (reported as "censored"). Strategy 5 pools younger than
  7 days exit at the observation end.
* Strategy 5 uses the token_daily series (last daily candle at or before
  the exit time). Daily candles are timestamped at day start (00:00 UTC);
  their close therefore embeds trading up to end-of-day, i.e. up to ~24h
  after a nominal mid-day exit moment. A no-lookahead sensitivity (last
  daily candle strictly before the exit day) is reported alongside.

EXECUTABLE-PRICE SCREEN (sensitivity, not part of the specified primary)
------------------------------------------------------------------------
Quoted prices in nearly-empty pools are not executable for a $100 order:
a $0.42 trade can print a price 128x away from the last liquid trade
(Boepln), and a dust entry of $0.005 can print an entry price 10 orders
of magnitude below the token's traded price (several pools). The screen
therefore requires a candle's USD volume to be at least the $100 notional
for its price to count as executable:
* entry = first candle with volume >= $100 (creation bucket onward);
  a pool with no such candle is "uninvestable at entry" and excluded;
* exit variant (a) still marks to the last traded close (any volume);
* exit variant (b) uses the last traded close ONLY if that exit candle
  traded >= $100, else 0 — no liquid exit means the position is worthless;
* take-profit / stop-loss triggers only fire on candles with volume >= $100.
The screen is reported as a sensitivity alongside the primary results,
which follow the task specification exactly (any volume > 0 counts).

5-MIN GRID EXPANSION
---------------------
The API page for the first 48h ends at the last real candle; empty buckets
after the last real trade are NOT returned, and zero-volume flat filler
buckets ARE returned inside the page. This engine expands every pool to
the full 48h grid of 576 five-minute buckets starting at pool_created_at
(aligned to the 5-min grid), filling every missing bucket with the previous
real close and volume 0. This reconstructs known-empty intervals (window
bounds are known, last real candle is known) — it is not invented data.
Because the filled buckets carry the last real close, scanning the real
(volume > 0) candles gives identical entry / take-profit / stop-loss /
exit prices to scanning the expanded grid; the expansion is built and
verified explicitly and the counts are recorded in the results.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"

# ---------------------------------------------------------------- constants
OBS_END_UTC = datetime(2026, 12, 10, 21, 51, tzinfo=timezone.utc)  # 22:51 WAT
OBS_END_EPOCH = int(OBS_END_UTC.timestamp())
DAY9 = int(datetime(2026, 12, 9, tzinfo=timezone.utc).timestamp())
DAY10 = int(datetime(2026, 12, 10, tzinfo=timezone.utc).timestamp())
FEE_PER_SIDE = 0.003
SLIPPAGE_PER_SIDE = 0.01
BUY_FACTOR = 1.0 + FEE_PER_SIDE + SLIPPAGE_PER_SIDE   # 1.013
SELL_FACTOR = 1.0 - FEE_PER_SIDE - SLIPPAGE_PER_SIDE  # 0.987
NOTIONAL_USD = 100.0
BUCKET_SECONDS = 300
N_BUCKETS = 576  # 48h of 5-min buckets

STRATEGIES = [
    {"id": "s1_hold_24h", "name": "Buy at creation, hold 24h, exit at close (5-min)",
     "kind": "hold", "hold_hours": 24, "series": "m5"},
    {"id": "s2_take_profit_50", "name": "Buy at creation, take-profit +50%, else hold 24h (5-min)",
     "kind": "take_profit", "hold_hours": 24, "tp_mult": 1.5, "series": "m5"},
    {"id": "s3_stop_loss_25", "name": "Buy at creation, stop-loss -25%, else hold 24h (5-min)",
     "kind": "stop_loss", "hold_hours": 24, "sl_mult": 0.75, "series": "m5"},
    {"id": "s4_hold_48h", "name": "Buy at creation, hold 48h, exit at close (5-min)",
     "kind": "hold", "hold_hours": 48, "series": "m5"},
    {"id": "s5_hold_7d", "name": "Buy at creation, hold 7 days, exit at close (token daily)",
     "kind": "hold_7d", "hold_hours": 24 * 7, "series": "token_daily"},
]


# ---------------------------------------------------------------- loading
def parse_iso(s: str) -> int:
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


def load_pool(pool_meta: dict) -> dict:
    """Load one pool's OHLCV file; sort every series ascending (files store
    candles newest-first)."""
    addr = pool_meta["pool_address"]
    raw = json.loads((DATA_DIR / "ohlcv" / f"{addr}.json").read_text())
    created = parse_iso(raw["pool_created_at"])

    def asc(key):
        return sorted(raw.get(key, []), key=lambda r: r[0])

    m5_all = asc("minute5_first48h")
    m5_real = [r for r in m5_all if r[5] > 0]  # volume > 0 == a real trade
    return {
        "pool_address": addr,
        "symbol": pool_meta.get("base_token_symbol"),
        "age_window_hours": pool_meta.get("age_window_hours"),
        "created": created,
        "m5_all": m5_all,
        "m5_real": m5_real,
        "daily": asc("daily"),
        "token_daily": asc("token_daily"),
    }


def expand_5min_grid(pool: dict) -> dict:
    """Expand the 5-min series to the full 48h grid of 576 buckets starting
    at pool creation (aligned to the 5-min grid). Missing buckets are filled
    with the previous real close and volume 0. Buckets before the first real
    trade have no price (None). Returns the grid plus expansion counts."""
    created = pool["created"]
    t0 = (created // BUCKET_SECONDS) * BUCKET_SECONDS
    real_by_ts = {r[0]: r for r in pool["m5_real"]}
    grid = []
    last_close = None
    n_filled = 0
    n_real_in_grid = 0
    for i in range(N_BUCKETS):
        ts = t0 + i * BUCKET_SECONDS
        row = real_by_ts.get(ts)
        if row is not None:
            last_close = row[4]
            n_real_in_grid += 1
            grid.append({"ts": ts, "close": row[4], "volume": row[5], "real": True})
        else:
            n_filled += 1
            grid.append({"ts": ts, "close": last_close, "volume": 0.0, "real": False})
    n_real_beyond_grid = sum(1 for r in pool["m5_real"] if r[0] >= t0 + N_BUCKETS * BUCKET_SECONDS)
    return {
        "t0": t0,
        "grid": grid,
        "n_real_in_grid": n_real_in_grid,
        "n_filled": n_filled,
        "n_real_beyond_grid": n_real_beyond_grid,
        "needed_expansion": n_filled > 0,
    }


def is_survivor(pool: dict) -> bool:
    """token_daily candle dated 2026-12-09 or 2026-12-10 with volume > 0."""
    return any(r[0] in (DAY9, DAY10) and r[5] > 0 for r in pool["token_daily"])


def last_trade_ts(pool: dict) -> int | None:
    """Timestamp of the last observed real trade across all series (candle
    timestamps; daily candles are day-start, so this is a lower bound for
    pools whose last activity is only visible in daily data)."""
    cands = [r[0] for r in pool["m5_real"]]
    cands += [r[0] for r in pool["token_daily"] if r[5] > 0]
    cands += [r[0] for r in pool["daily"] if r[5] > 0]
    return max(cands) if cands else None


# ---------------------------------------------------------------- entry
def find_entry(pool: dict, rule: str = "creation_bucket",
               min_volume: float = 0.0) -> dict | None:
    """First 5-min bucket with a real trade.

    rule='creation_bucket' (primary): the grid starts at the bucket
    containing pool creation, so the creation bucket itself counts — a pool
    did not exist before creation, so every trade in that bucket happened
    after creation and its close is realised after creation.
    rule='strict': first real candle with timestamp >= pool_created_at
    (reported as a sensitivity; it excludes the creation bucket).
    min_volume: only candles with USD volume >= min_volume count (the
    executable-price screen uses min_volume = $100, the position size).
    """
    created = pool["created"]
    t0 = (created // BUCKET_SECONDS) * BUCKET_SECONDS
    if rule == "creation_bucket":
        cands = [r for r in pool["m5_real"] if r[0] >= t0 and r[5] >= min_volume]
    elif rule == "strict":
        cands = [r for r in pool["m5_real"] if r[0] >= created and r[5] >= min_volume]
    else:
        raise ValueError(f"unknown entry rule {rule}")
    if not cands:
        return None
    r = cands[0]
    return {"bucket_ts": r[0], "price": r[4], "volume": r[5]}


# ---------------------------------------------------------------- exits
def last_real_at_or_before(real: list, t: int):
    """Last real (volume > 0) 5-min candle with timestamp <= t, or None."""
    out = None
    for r in real:
        if r[0] <= t:
            out = r
        else:
            break
    return out


def simulate_m5(pool: dict, entry: dict, exit_time: int,
                tp_mult: float | None = None, sl_mult: float | None = None,
                min_volume: float = 0.0) -> dict:
    """Hold / take-profit / stop-loss exit on the 5-min series.

    Returns both the last traded close (any volume) and the executable exit
    close: the last traded close ONLY if that exit candle itself traded >=
    min_volume, else None (no liquid exit at the exit time — a stale liquid
    print from hours earlier is not an exit you could execute). Take-profit
    / stop-loss triggers only fire on executable candles. With min_volume=0
    the two exits coincide (the specified primary)."""
    real = pool["m5_real"]
    entry_ts = entry["bucket_ts"]
    entry_price = entry["price"]
    execs = [r for r in real if r[5] >= min_volume]
    for r in execs:
        if r[0] <= entry_ts:
            continue
        if r[0] > exit_time:
            break
        if tp_mult is not None and r[4] >= tp_mult * entry_price:
            return {"exit_last": r[4], "exit_exec": r[4], "exit_ts": r[0],
                    "reason": "take_profit", "no_exit_trade": False}
        if sl_mult is not None and r[4] <= sl_mult * entry_price:
            return {"exit_last": r[4], "exit_exec": r[4], "exit_ts": r[0],
                    "reason": "stop_loss", "no_exit_trade": False}
    post = [r for r in real if entry_ts < r[0] <= exit_time]
    if post:
        last = post[-1]
        return {"exit_last": last[4],
                "exit_exec": last[4] if last[5] >= min_volume else None,
                "exit_ts": last[0], "reason": "hold_to_exit",
                "no_exit_trade": False}
    return {"exit_last": None, "exit_exec": None, "exit_ts": None,
            "reason": "no_trade_after_entry", "no_exit_trade": True}


def simulate_7d(pool: dict, exit_time: int, lookahead: bool = True,
                min_volume: float = 0.0) -> dict:
    """Hold-7-days exit on the token_daily series.

    lookahead=True (primary, literal rule): last daily candle with timestamp
    <= exit_time. Its close embeds trading up to end-of-day, i.e. up to ~24h
    after a nominal mid-day exit moment (see module docstring).
    lookahead=False (sensitivity): last daily candle strictly before the
    calendar day containing the exit time.
    Only candles dated on/after the creation day count as post-entry
    observations (a token cannot trade before it exists). Returns both the
    last daily close and the executable exit close: the last daily close
    ONLY if that exit candle itself traded >= min_volume, else None."""
    td = pool["token_daily"]
    day0 = (pool["created"] // 86400) * 86400
    if lookahead:
        elig = [r for r in td if day0 <= r[0] <= exit_time]
    else:
        day_exit = (exit_time // 86400) * 86400
        elig = [r for r in td if day0 <= r[0] < day_exit]
    if not elig:
        return {"exit_last": None, "exit_exec": None, "exit_ts": None,
                "reason": "no_trade_after_entry", "no_exit_trade": True}
    last = elig[-1]
    return {"exit_last": last[4],
            "exit_exec": last[4] if last[5] >= min_volume else None,
            "exit_ts": last[0], "reason": "hold_to_exit",
            "no_exit_trade": False}


def apply_variants(entry_price: float, sim: dict) -> dict:
    """Both exit-valuation variants.

    (a) mark-to-last-trade: the last traded close (any volume); a position
        with no trade after entry is valued at its entry price.
    (b) conservative zero-recovery: the last traded close ONLY if that exit
        candle traded at least the executable minimum (with min_volume=0
        this is any post-entry trade); otherwise the position is valued at
        0 — no liquid exit means it is worthless. With min_volume=0 this is
        exactly the specified rule (0 iff no trade after entry)."""
    exit_last = sim["exit_last"]
    exit_exec = sim["exit_exec"]
    if sim["no_exit_trade"]:
        exit_a = entry_price
        exit_b = 0.0
    else:
        exit_a = exit_last
        exit_b = exit_exec if exit_exec is not None else 0.0
    out = {}
    for variant, exit_price in (("a", exit_a), ("b", exit_b)):
        if exit_price == 0.0:
            gross = net = -1.0
        else:
            gross = exit_price / entry_price - 1.0
            net = (exit_price * SELL_FACTOR) / (entry_price * BUY_FACTOR) - 1.0
        out[f"gross_{variant}"] = gross
        out[f"net_{variant}"] = net
    return out


# ---------------------------------------------------------------- aggregation
def pct(x: float) -> float:
    return round(100.0 * x, 2)


def aggregate(trades: list, variant: str, n_unenterable: int) -> dict:
    """Stats for one (strategy, cohort view, exit variant). `trades` are the
    entered positions only; unenterable pools are counted separately."""
    n = len(trades)
    if n == 0:
        return {"pools_entered": 0, "unenterable": n_unenterable, "no_exit_count": 0,
                "no_exit_share_pct": None, "no_exec_exit_count": 0,
                "no_exec_exit_share_pct": None, "censored_count": 0,
                "censored_share_pct": None,
                "win_rate_pct": None, "median_gross_pct": None, "mean_gross_pct": None,
                "mean_gross_pct_ex_best": None, "median_net_pct": None,
                "mean_net_pct": None, "mean_net_pct_ex_best": None,
                "best_trade_share_of_total_net_pct": None, "total_net_usd": 0.0,
                "total_net_pct_of_capital": None, "pct_lost_over_99_pct": None,
                "best_net_pct": None, "worst_net_pct": None,
                "best_trade": None, "worst_trade": None}
    gross = [t[f"gross_{variant}"] for t in trades]
    net = [t[f"net_{variant}"] for t in trades]
    no_exit = sum(1 for t in trades if t["no_exit_trade"])
    no_exec_exit = sum(1 for t in trades if t["no_exec_exit"])
    censored = sum(1 for t in trades if t["censored"])
    best = max(trades, key=lambda t: t[f"net_{variant}"])
    worst = min(trades, key=lambda t: t[f"net_{variant}"])
    best_gross = max(trades, key=lambda t: t[f"gross_{variant}"])
    total_net = sum(net)
    # mean excluding the single best trade: how much of the mean is one trade?
    if n > 1:
        mean_net_ex_best = (total_net - best[f"net_{variant}"]) / (n - 1)
        mean_gross_ex_best = ((sum(gross) - best_gross[f"gross_{variant}"])
                              / (n - 1))
    else:
        mean_net_ex_best = None
        mean_gross_ex_best = None
    best_share = (pct(best[f"net_{variant}"] / total_net)
                  if total_net != 0 else None)
    return {
        "pools_entered": n,
        "unenterable": n_unenterable,
        "no_exit_count": no_exit,
        "no_exit_share_pct": pct(no_exit / n),
        "no_exec_exit_count": no_exec_exit,
        "no_exec_exit_share_pct": pct(no_exec_exit / n),
        "censored_count": censored,
        "censored_share_pct": pct(censored / n),
        "win_rate_pct": pct(sum(1 for r in net if r > 0) / n),
        "median_gross_pct": pct(statistics.median(gross)),
        "mean_gross_pct": pct(statistics.fmean(gross)),
        "mean_gross_pct_ex_best": pct(mean_gross_ex_best) if mean_gross_ex_best is not None else None,
        "median_net_pct": pct(statistics.median(net)),
        "mean_net_pct": pct(statistics.fmean(net)),
        "mean_net_pct_ex_best": pct(mean_net_ex_best) if mean_net_ex_best is not None else None,
        "best_trade_share_of_total_net_pct": best_share,
        "total_net_usd": round(sum(r * NOTIONAL_USD for r in net), 2),
        "total_net_pct_of_capital": pct(sum(net) / n),
        "pct_lost_over_99_pct": pct(sum(1 for r in net if r <= -0.99) / n),
        "best_net_pct": pct(best[f"net_{variant}"]),
        "worst_net_pct": pct(worst[f"net_{variant}"]),
        "best_trade": {"pool": best["pool_address"], "symbol": best["symbol"],
                       "net_pct": pct(best[f"net_{variant}"]),
                       "gross_pct": pct(best[f"gross_{variant}"])},
        "worst_trade": {"pool": worst["pool_address"], "symbol": worst["symbol"],
                        "net_pct": pct(worst[f"net_{variant}"]),
                        "gross_pct": pct(worst[f"gross_{variant}"])},
    }


# ---------------------------------------------------------------- strategy runner
def run_strategy(pools: list, cfg: dict, entry_rule: str = "creation_bucket",
                 lookahead_7d: bool = True, min_volume: float = 0.0) -> dict:
    """Run one strategy over the cohort. Returns per-view trade records and
    aggregates for both exit variants, plus the bias gap.
    min_volume: executable-price screen — only candles with USD volume >=
    min_volume count as executable prices (entry, exit variant (b), TP/SL
    triggers). With min_volume=0 this is the specified primary."""
    hold_seconds = cfg["hold_hours"] * 3600
    views = {"full": [], "survivors_only": []}
    unenterable = {"full": 0, "survivors_only": 0}
    for pool in pools:
        entry = find_entry(pool, entry_rule, min_volume=min_volume)
        if entry is None:
            unenterable["full"] += 1
            if pool["survivor"]:
                unenterable["survivors_only"] += 1
            continue
        exit_time = pool["created"] + hold_seconds
        censored = exit_time > OBS_END_EPOCH
        if cfg["series"] == "token_daily" and censored:
            exit_time = OBS_END_EPOCH
        if cfg["kind"] == "hold_7d":
            sim = simulate_7d(pool, exit_time, lookahead=lookahead_7d,
                              min_volume=min_volume)
        elif cfg["kind"] == "take_profit":
            sim = simulate_m5(pool, entry, exit_time, tp_mult=cfg["tp_mult"],
                              min_volume=min_volume)
        elif cfg["kind"] == "stop_loss":
            sim = simulate_m5(pool, entry, exit_time, sl_mult=cfg["sl_mult"],
                              min_volume=min_volume)
        else:
            sim = simulate_m5(pool, entry, exit_time, min_volume=min_volume)
        rec = {
            "pool_address": pool["pool_address"],
            "symbol": pool["symbol"],
            "survivor": pool["survivor"],
            "entry_price": entry["price"],
            "entry_bucket_ts": entry["bucket_ts"],
            "exit_reason": sim["reason"],
            "no_exit_trade": sim["no_exit_trade"],
            # no executable exit: no post-entry candle with volume >= min_volume
            # (with min_volume=0 this equals no_exit_trade)
            "no_exec_exit": sim["exit_exec"] is None,
            "censored": censored,
            "exit_time": exit_time,
        }
        rec.update(apply_variants(entry["price"], sim))
        views["full"].append(rec)
        if pool["survivor"]:
            views["survivors_only"].append(rec)

    out = {}
    for view in ("full", "survivors_only"):
        for variant in ("a", "b"):
            key = "mark_to_last_trade" if variant == "a" else "zero_recovery"
            out.setdefault(view, {})[key] = aggregate(
                views[view], variant, unenterable[view])
    # bias gap: survivors-only mean return minus full-cohort mean return (pp)
    gap = {}
    for variant, key in (("a", "mark_to_last_trade"), ("b", "zero_recovery")):
        f = out["full"][key]["mean_net_pct"]
        s = out["survivors_only"][key]["mean_net_pct"]
        fg = out["full"][key]["mean_gross_pct"]
        sg = out["survivors_only"][key]["mean_gross_pct"]
        gap[key] = {
            "mean_net_pp": round(s - f, 2) if f is not None and s is not None else None,
            "mean_gross_pp": round(sg - fg, 2) if fg is not None and sg is not None else None,
        }
    out["bias_gap_pp"] = gap
    out["_trades"] = views  # kept for the fully-observed cut; stripped on save
    return out


def run_s5_token_consistent(pools: list, min_volume: float = 0.0) -> dict:
    """Sensitivity: strategy 5 with a TOKEN-CONSISTENT price series — entry
    from the token_daily creation-day close as well as exit from token_daily.
    The specified S5 mixes series (entry from the birth pool's 5-min series,
    exit from token_daily = most liquid pool), and birth-pool and liquid-pool
    prices can disagree by orders of magnitude (e.g. pool '.' entered at
    $3.3e-09 in a birth pool that crashed 8,500x in its creation bucket,
    while token_daily held $2.8e-05). This variant removes that cross-pool
    gap: it buys at the end of the creation day and holds 7 days on the
    token-level series. Same exit rule, costs and variants as specified.
    min_volume applies the executable-price screen to the daily candles
    (entry day and exit day must each have traded >= min_volume)."""
    views = {"full": [], "survivors_only": []}
    unenterable = {"full": 0, "survivors_only": 0}
    for pool in pools:
        day0 = (pool["created"] // 86400) * 86400
        entry_candles = [r for r in pool["token_daily"]
                         if r[0] >= day0 and r[5] >= min_volume]
        if not entry_candles:
            unenterable["full"] += 1
            if pool["survivor"]:
                unenterable["survivors_only"] += 1
            continue
        entry_price = entry_candles[0][4]
        exit_time = pool["created"] + 7 * 86400
        censored = exit_time > OBS_END_EPOCH
        if censored:
            exit_time = OBS_END_EPOCH
        sim = simulate_7d(pool, exit_time, lookahead=True, min_volume=min_volume)
        rec = {
            "pool_address": pool["pool_address"],
            "symbol": pool["symbol"],
            "survivor": pool["survivor"],
            "entry_price": entry_price,
            "entry_bucket_ts": entry_candles[0][0],
            "exit_reason": sim["reason"],
            "no_exit_trade": sim["no_exit_trade"],
            "no_exec_exit": sim["exit_exec"] is None,
            "censored": censored,
            "exit_time": exit_time,
        }
        rec.update(apply_variants(entry_price, sim))
        views["full"].append(rec)
        if pool["survivor"]:
            views["survivors_only"].append(rec)
    out = {}
    for view in ("full", "survivors_only"):
        for variant in ("a", "b"):
            key = "mark_to_last_trade" if variant == "a" else "zero_recovery"
            out.setdefault(view, {})[key] = aggregate(
                views[view], variant, unenterable[view])
    gap = {}
    for variant, key in (("a", "mark_to_last_trade"), ("b", "zero_recovery")):
        f = out["full"][key]["mean_net_pct"]
        s = out["survivors_only"][key]["mean_net_pct"]
        gap[key] = {"mean_net_pp": round(s - f, 2) if f is not None and s is not None else None,
                    "mean_gross_pp": None}
    out["bias_gap_pp"] = gap
    return out


def fully_observed_stats(view_trades: list, variant: str) -> dict:
    """Same aggregates restricted to positions whose scheduled hold window
    ended at or before the observation end (fully observable holds)."""
    sub = [t for t in view_trades if not t["censored"]]
    agg = aggregate(sub, variant, 0)
    agg.pop("unenterable", None)
    return agg


# ---------------------------------------------------------------- main
def main() -> dict:
    cohort = json.loads((DATA_DIR / "cohort.json").read_text())
    pools = []
    expansion = {"pools_needing_expansion": 0, "total_filled_buckets": 0,
                 "total_real_candles_beyond_grid": 0, "pools_with_real_beyond_grid": 0}
    zero_vol_filler = 0
    total_m5_rows = 0
    for meta in cohort["pools"]:
        pool = load_pool(meta)
        pool["survivor"] = is_survivor(pool)
        grid = expand_5min_grid(pool)
        pool["grid"] = grid
        if grid["needed_expansion"]:
            expansion["pools_needing_expansion"] += 1
        expansion["total_filled_buckets"] += grid["n_filled"]
        expansion["total_real_candles_beyond_grid"] += grid["n_real_beyond_grid"]
        if grid["n_real_beyond_grid"] > 0:
            expansion["pools_with_real_beyond_grid"] += 1
        zero_vol_filler += sum(1 for r in pool["m5_all"] if r[5] == 0)
        total_m5_rows += len(pool["m5_all"])
        pool["last_trade_ts"] = last_trade_ts(pool)
        pools.append(pool)

    n = len(pools)
    survivors = [p for p in pools if p["survivor"]]
    dead = [p for p in pools if not p["survivor"]]

    # --- cohort facts -------------------------------------------------
    entry_creation = [find_entry(p, "creation_bucket") for p in pools]
    entry_strict = [find_entry(p, "strict") for p in pools]
    n_unenterable = sum(1 for e in entry_creation if e is None)
    n_unenterable_strict = sum(1 for e in entry_strict if e is None)
    n_entry_creation_bucket = sum(
        1 for p, e in zip(pools, entry_creation)
        if e is not None and e["bucket_ts"] == (p["created"] // 300) * 300)
    n_entry_later_bucket = sum(
        1 for p, e in zip(pools, entry_creation)
        if e is not None and e["bucket_ts"] != (p["created"] // 300) * 300)
    # pools whose only real trade is the creation bucket
    n_only_creation_bucket = 0
    for p in pools:
        t0 = (p["created"] // 300) * 300
        if p["m5_real"] and all(r[0] == t0 for r in p["m5_real"]):
            n_only_creation_bucket += 1
    n_traded_after_creation_bucket = sum(
        1 for p in pools
        if any(r[0] > (p["created"] // 300) * 300 for r in p["m5_real"]))

    lifetimes = [(p["last_trade_ts"] - p["created"]) / 3600.0
                 for p in pools if p["last_trade_ts"] is not None]
    lifetime_buckets = {
        "last_trade_in_creation_bucket_only (lifetime <= 0h)": sum(1 for x in lifetimes if x <= 0),
        "0-1h": sum(1 for x in lifetimes if 0 < x <= 1),
        "1-24h": sum(1 for x in lifetimes if 1 < x <= 24),
        "24-48h": sum(1 for x in lifetimes if 24 < x <= 48),
        ">48h": sum(1 for x in lifetimes if x > 48),
    }
    # survivor rate by age band (the overall split is dominated by young pools)
    by_age = {}
    for p in pools:
        band = p["age_window_hours"]
        s, tot = by_age.get(band, (0, 0))
        by_age[band] = (s + (1 if p["survivor"] else 0), tot + 1)
    older = [p for p in pools if p["created"] <= OBS_END_EPOCH - 48 * 3600]
    older_surv = sum(1 for p in older if p["survivor"])

    cohort_facts = {
        "n_pools": n,
        "survivors": len(survivors),
        "dead": len(dead),
        "pct_dead": pct(len(dead) / n),
        "pct_survivors": pct(len(survivors) / n),
        "survivor_by_age_band": {
            band: {"survivors": s, "total": tot, "survivor_pct": pct(s / tot)}
            for band, (s, tot) in sorted(
                by_age.items(),
                key=lambda kv: int(kv[0].split("-")[0]) if kv[0].split("-")[0].isdigit() else 999)},
        "pools_aged_ge_48h": len(older),
        "survivors_among_ge_48h": older_surv,
        "pct_dead_among_ge_48h": pct((len(older) - older_surv) / len(older)) if older else None,
        "pct_ever_traded_after_creation": pct(
            sum(1 for p in pools if p["m5_real"]) / n),
        "pct_traded_after_creation_bucket": pct(n_traded_after_creation_bucket / n),
        "pct_only_creation_bucket_trade": pct(n_only_creation_bucket / n),
        "median_lifetime_hours": round(statistics.median(lifetimes), 4),
        "lifetime_distribution_counts": lifetime_buckets,
        "unenterable_creation_bucket_rule": n_unenterable,
        "unenterable_strict_rule": n_unenterable_strict,
        "entry_from_creation_bucket": n_entry_creation_bucket,
        "entry_from_later_bucket": n_entry_later_bucket,
        "median_real_5min_candles_per_pool": statistics.median(
            [len(p["m5_real"]) for p in pools]),
        "zero_volume_filler_5min_candles": zero_vol_filler,
        "total_5min_rows": total_m5_rows,
    }

    # --- strategies (primary entry rule) ------------------------------
    strategies = {}
    trades_by_strategy = {}
    for cfg in STRATEGIES:
        res = run_strategy(pools, cfg, entry_rule="creation_bucket", lookahead_7d=True)
        trades_by_strategy[cfg["id"]] = res.pop("_trades")
        strategies[cfg["id"]] = {
            "name": cfg["name"],
            "full": res["full"],
            "survivors_only": res["survivors_only"],
            "bias_gap_pp": res["bias_gap_pp"],
        }

    # --- fully-observed subset (holds ending at/before observation end) --
    fully_observed = {}
    for cfg in STRATEGIES:
        fully_observed[cfg["id"]] = {
            "full": {
                "mark_to_last_trade": fully_observed_stats(
                    trades_by_strategy[cfg["id"]]["full"], "a"),
                "zero_recovery": fully_observed_stats(
                    trades_by_strategy[cfg["id"]]["full"], "b"),
            }
        }

    # --- sensitivities --------------------------------------------------
    strict = {}
    for cfg in STRATEGIES:
        res = run_strategy(pools, cfg, entry_rule="strict", lookahead_7d=True)
        strict[cfg["id"]] = {
            "full": {k: v for k, v in res["full"].items()},
            "survivors_only": {k: v for k, v in res["survivors_only"].items()},
            "bias_gap_pp": res["bias_gap_pp"],
        }
    s5_nolook = run_strategy(pools, STRATEGIES[4], entry_rule="creation_bucket",
                             lookahead_7d=False)
    s5_nolook.pop("_trades", None)
    s5_token_consistent = run_s5_token_consistent(pools, min_volume=NOTIONAL_USD)

    # executable-price screen: only candles trading >= $100 (the notional)
    # count as executable prices
    executable = {}
    executable_trades = {}
    executable_fully_observed = {}
    for cfg in STRATEGIES:
        res = run_strategy(pools, cfg, entry_rule="creation_bucket",
                           lookahead_7d=True, min_volume=NOTIONAL_USD)
        executable_trades[cfg["id"]] = res.pop("_trades")
        executable[cfg["id"]] = {
            "name": cfg["name"],
            "full": res["full"],
            "survivors_only": res["survivors_only"],
            "bias_gap_pp": res["bias_gap_pp"],
        }
        executable_fully_observed[cfg["id"]] = {
            "full": {
                "mark_to_last_trade": fully_observed_stats(
                    executable_trades[cfg["id"]]["full"], "a"),
                "zero_recovery": fully_observed_stats(
                    executable_trades[cfg["id"]]["full"], "b"),
            }
        }

    results = {
        "meta": {
            "generated_by": "src/engine.py — pure functions over local frozen data; no API calls",
            "observation_end_wat": "2026-12-10 22:51 WAT",
            "observation_end_utc": "2026-12-10T21:51:00Z",
            "cohort_file": "data/cohort.json",
            "ohlcv_dir": "data/ohlcv/",
            "n_pools": n,
            "definitions": {
                "survivor": "token_daily has a candle dated 2026-12-09 or 2026-12-10 with volume > 0; everything else is DEAD.",
                "entry_price": "Close of the first 5-minute bucket with a real trade (volume > 0), on the 576-bucket grid starting at pool_created_at aligned to the 5-min grid; the bucket containing pool creation counts. A pool with no 5-min trade at all is unenterable.",
                "exit_valuation": "Exit at the last traded close at or before the exit time. Variant (a) mark-to-last-trade values a position with no trade after entry at its entry price; variant (b) zero-recovery values it at 0.",
                "costs": "0.3% fee per side + 1% slippage per side (buy x1.013, sell x0.987), applied identically to both cohort views. Gross and net returns reported.",
                "position_sizing": "Equal weight, $100 notional per entered pool.",
                "no_exit_trade": "No real (volume > 0) trade strictly after the entry bucket and at or before the exit time.",
                "no_exec_exit": "No post-entry trade whose candle traded >= $100 (the executable-price screen); the position has no liquid exit.",
                "mean_net_pct_ex_best": "Mean net return excluding the single best trade — shows how much of the mean is one trade.",
                "best_trade_share_of_total_net_pct": "Share of the total net P&L contributed by the single best trade.",
                "censored": "Scheduled exit time falls after the observation end; the position is exited at the last traded close observed before the observation end. Strategy 5 pools younger than 7 days exit at the observation end.",
                "win_rate": "Share of entered positions with net return > 0.",
                "bias_gap_pp": "Survivors-only mean return minus full-cohort mean return, in percentage points.",
            },
            "five_min_expansion": {
                "grid": "576 five-minute buckets starting at pool_created_at (aligned to the 5-min grid); missing buckets filled with the previous real close, volume 0.",
                "pools_needing_expansion": expansion["pools_needing_expansion"],
                "total_filled_buckets": expansion["total_filled_buckets"],
                "total_buckets": n * N_BUCKETS,
                "pools_with_real_candles_beyond_grid": expansion["pools_with_real_beyond_grid"],
                "total_real_candles_beyond_grid": expansion["total_real_candles_beyond_grid"],
                "note": "Zero-volume flat candles returned by the API inside the page are filler, not trades; real trade = volume > 0. Filled buckets carry the last real close, so scanning real candles gives identical entry/TP/SL/exit prices to scanning the expanded grid.",
            },
            "data_quirks": [
                "24,215 of 28,763 returned 5-min rows are zero-volume flat filler candles (open=high=low=close=previous close); only volume>0 rows are trades.",
                "1,007 of 1,014 pools had their first real trade inside the 5-minute bucket containing pool creation; 7 pools first traded in a later bucket (median delay 0.07h, max 22.34h).",
                "2 pools have a token_daily series starting the day before creation; their first eligible exit candle is still on/after the creation day.",
                "2 pools have base token SOL (entry prices $57 and $72) — SOL-priced pools, not memecoins; kept in the cohort as sampled.",
                "token_daily follows the most liquid pool; for a few tokens it ends earlier than the birth-pool daily series (e.g. RENT: token_daily stops 30 Nov, birth daily runs to 7 Dec). Strategy 5 uses token_daily as specified.",
                "961 distinct base tokens across 1,014 pools: 31 tokens appear in 2-3 pools each (84 pools). Strategy 5 exit prices are per-token, so sibling pools of one token share an exit series while having different entries.",
                "Dust prints set exit prices: Boepln's last trade printed $2.04 on $0.42 of volume (entry $0.0129, +15,295% net on paper); 0xTraction's last trade printed $2.29 on $5,353 of volume after trading at $0.0002-$0.0004, a 7,000x single-bucket jump that contradicts the token's own FDV at intake ($251,663, implying ~$0.00025). Single-trade means are dominated by these prints — see mean_net_pct_ex_best and best_trade_share_of_total_net_pct.",
                "Several pools have dust entries: entry-bucket volume under $0.01 for 22 pools (e.g. DAO entry $2.58e-11 on $0.005 of volume, while its token_daily exit is $0.000207). The executable-price screen removes these.",
            ],
        },
        "cohort": cohort_facts,
        "strategies": strategies,
        "fully_observed_subset": fully_observed,
        "sensitivities": {
            "executable_prices_min_candle_volume_usd_100": {
                "note": "Only candles with USD volume >= $100 (the position size) count as executable prices. Entry = first such candle (creation bucket onward); a pool with none is 'uninvestable at entry' (counted in 'unenterable'). Exit variant (a) still marks to the last traded close (any volume); variant (b) uses the last traded close only if that exit candle traded >= $100, else 0. TP/SL triggers only on >= $100 candles. This is the tradeable version of the strategies; the primary table follows the task specification exactly (any volume > 0 counts).",
                "strategies": executable,
                "fully_observed_subset": executable_fully_observed,
            },
            "strict_entry_rule_first_candle_with_ts_ge_created_at": {
                "note": "Under the strict reading (entry = first real candle with timestamp >= pool_created_at, excluding the creation bucket), 483 pools are unenterable because their only trade sits in the creation bucket. Primary results use the creation-bucket rule (see definitions).",
                "strategies": strict,
            },
            "strategy5_no_lookahead": {
                "note": "Strategy 5 primary uses the literal rule (last daily candle with timestamp <= exit time); its close embeds up to ~24h of trading after a mid-day exit moment. This sensitivity uses the last daily candle strictly before the exit day instead.",
                "s5_hold_7d": {
                    "full": s5_nolook["full"],
                    "survivors_only": s5_nolook["survivors_only"],
                    "bias_gap_pp": s5_nolook["bias_gap_pp"],
                },
            },
            "strategy5_token_consistent": {
                "note": "Strategy 5 as specified mixes price series: entry from the birth pool's 5-min series, exit from token_daily (most liquid pool). Birth-pool and liquid-pool prices can disagree by orders of magnitude (pool '.' entered at $3.3e-09 in a birth pool that crashed 8,500x inside its creation bucket, while token_daily held $2.8e-05 — a +855,399% paper return that no trader could realise, since the birth pool never recovered). This sensitivity uses token_daily for BOTH entry (creation-day close) and exit, removing the cross-pool gap, AND applies the executable-price screen (entry day and exit day must each have traded >= $100). It buys at the end of the creation day, not at creation. Even token-consistent, the mark-to-last mean is still dust-driven: the top trade (Gold) exits on a day that traded $0.06 — see variant (b) and the ex-best mean.",
                "s5_hold_7d_token_daily_entry": {
                    "full": s5_token_consistent["full"],
                    "survivors_only": s5_token_consistent["survivors_only"],
                    "bias_gap_pp": s5_token_consistent["bias_gap_pp"],
                },
            },
        },
    }

    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "results.json").write_text(json.dumps(results, indent=2))
    (RESULTS_DIR / "summary.md").write_text(build_summary(results))
    return results


# ---------------------------------------------------------------- summary
def _row(s: dict, variant: str) -> str:
    a = s["full"][variant]
    b = s["survivors_only"][variant]
    gap = s["bias_gap_pp"][variant]["mean_net_pp"]
    return (f"| {a['pools_entered']} | {a['no_exit_count']} ({a['no_exit_share_pct']}%) | "
            f"{a['win_rate_pct']}% | {a['median_net_pct']}% | {a['mean_net_pct']}% | "
            f"${a['total_net_usd']:,.0f} ({a['total_net_pct_of_capital']}%) | {a['pct_lost_over_99_pct']}% | "
            f"{b['mean_net_pct']}% | {gap:+.2f} pp |")


def build_summary(r: dict) -> str:
    c = r["cohort"]
    s = r["strategies"]
    lines = []
    lines.append("# Long-tail backtest — results")
    lines.append("")
    lines.append("Buy-at-creation strategies on 1,014 Solana pools, frozen at the "
                 "observation end **10 Dec 2026 22:51 WAT**. Equal weight, $100 per "
                 "entered pool. Costs: 0.3% fee + 1% slippage per side, applied "
                 "identically to both cohort views.")
    lines.append("")
    lines.append("## Definitions (exactly as computed)")
    lines.append("")
    for k, v in r["meta"]["definitions"].items():
        lines.append(f"- **{k}**: {v}")
    lines.append("")
    lines.append("## Cohort facts")
    lines.append("")
    lines.append(f"- Pools: **{c['n_pools']}**. Survivors: **{c['survivors']}** "
                 f"({c['pct_survivors']}%). Dead: **{c['dead']}** ({c['pct_dead']}%).")
    under48 = c["n_pools"] - c["pools_aged_ge_48h"]
    surv_ge48_pct = round(100.0 * c["survivors_among_ge_48h"] / c["pools_aged_ge_48h"], 1)
    lines.append("- **Read the split with the age skew in mind.** Every pool created "
                 "on 9–10 Dec is a 'survivor' by definition (it traded on its "
                 "creation day), and "
                 f"{under48} of the {c['n_pools']} pools are under 48h old. "
                 f"Among pools aged **≥48h, only {surv_ge48_pct}% survived** "
                 f"({c['survivors_among_ge_48h']} of {c['pools_aged_ge_48h']}, "
                 f"{c['pct_dead_among_ge_48h']}% dead). Survivor rate by age band:")
    for band, v in c["survivor_by_age_band"].items():
        lines.append(f"  - {band}: {v['survivors']}/{v['total']} survivors ({v['survivor_pct']}%)")
    lines.append(f"- Every pool traded after creation ({c['pct_ever_traded_after_creation']}% "
                 "have at least one real 5-min trade), but "
                 f"{c['pct_only_creation_bucket_trade']}% traded **only** in the "
                 "5-minute bucket containing their creation and never again in "
                 "the first 48h; only "
                 f"{c['pct_traded_after_creation_bucket']}% ever traded in a later "
                 "5-min bucket.")
    lines.append(f"- Median lifetime (last observed trade minus creation): "
                 f"**{c['median_lifetime_hours']}h** — half the cohort's last trade "
                 "is within minutes of creation. Lifetime distribution: "
                 + ", ".join(f"{k}: {v}" for k, v in c["lifetime_distribution_counts"].items())
                 + ". (Candle timestamps are bucket/day starts, so creation-bucket-only "
                   "pools show a lifetime of ~0 to −0.08h.)")
    lines.append(f"- Entry: {c['entry_from_creation_bucket']} pools entered at the "
                 f"creation bucket's close, {c['entry_from_later_bucket']} at a later "
                 f"bucket, **{c['unenterable_creation_bucket_rule']} unenterable** "
                 "(every pool had at least one real 5-min trade).")
    lines.append(f"- 5-min expansion: {r['meta']['five_min_expansion']['pools_needing_expansion']} "
                 f"of {c['n_pools']} pools needed grid expansion "
                 f"({r['meta']['five_min_expansion']['total_filled_buckets']:,} filled "
                 f"buckets out of {r['meta']['five_min_expansion']['total_buckets']:,}); "
                 f"median real 5-min candles per pool: {c['median_real_5min_candles_per_pool']}. "
                 f"{c['zero_volume_filler_5min_candles']:,} of {c['total_5min_rows']:,} "
                 "returned 5-min rows are zero-volume flat filler, not trades.")
    lines.append("")
    lines.append("## Headline: full cohort vs survivors only")
    lines.append("")
    lines.append("Each strategy is computed twice — once on the full birth cohort "
                 "(the honest number) and once on survivors only (what a chart that "
                 "only shows tokens still trading would suggest). The bias gap is "
                 "survivors-only mean net return minus full-cohort mean net return.")
    lines.append("")
    for variant, label in (("mark_to_last_trade", "(a) mark-to-last-trade"),
                           ("zero_recovery", "(b) conservative zero-recovery")):
        lines.append(f"### Exit variant {label}")
        lines.append("")
        lines.append("| Strategy | Entered | No-exit trade | Win rate | Median net | Mean net | "
                     "Total net ($100/pool) | Lost >99% | Survivors-only mean net | Bias gap |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for cfg in STRATEGIES:
            lines.append(f"| {cfg['name']} {_row(s[cfg['id']], variant)}")
        lines.append("")
    ex = r["sensitivities"]["executable_prices_min_candle_volume_usd_100"]["strategies"]
    s1a = s["s1_hold_24h"]["full"]["mark_to_last_trade"]
    s1b = s["s1_hold_24h"]["full"]["zero_recovery"]
    s5a = s["s5_hold_7d"]["full"]["mark_to_last_trade"]
    ex_s1b = ex["s1_hold_24h"]["full"]["zero_recovery"]
    ex_s2b = ex["s2_take_profit_50"]["full"]["zero_recovery"]
    ex_s5b = ex["s5_hold_7d"]["full"]["zero_recovery"]
    tc = r["sensitivities"]["strategy5_token_consistent"]["s5_hold_7d_token_daily_entry"]
    tc_full_a = tc["full"]["mark_to_last_trade"]
    tc_full_b = tc["full"]["zero_recovery"]
    lines.append("## What the numbers say — read this before the means")
    lines.append("")
    lines.append("**The typical trade loses.** In every strategy, the median net "
                 "return is −2.57% — exactly the round-trip cost — because the "
                 "median position never trades again after entry (or never moves).")
    wins = [s[cfg["id"]]["full"]["mark_to_last_trade"]["win_rate_pct"] for cfg in STRATEGIES]
    lines.append(f"Win rates are {min(wins)}%–{max(wins)}% "
                 "across strategies. Roughly 9 in 10 buy-at-creation bets lose money.")
    lines.append("")
    lines.append("**The positive means are a mirage built on dust prints and one "
                 "trade.** Strategy 1's mean net return is "
                 f"+{s1a['mean_net_pct']:,.0f}%, but the single best trade — "
                 "0xTraction, +1,249,219% — is "
                 f"{s1a['best_trade_share_of_total_net_pct']}% of its entire total "
                 "net return. Excluding that one trade the mean is "
                 f"+{s1a['mean_net_pct_ex_best']}% (mark-to-last) and "
                 f"{s1b['mean_net_pct_ex_best']}% (zero-recovery). The 0xTraction "
                 "exit printed $2.29 on $5,353 of volume after the token traded at "
                 "$0.0002–$0.0004 — a 7,000x single-bucket jump that contradicts "
                 "the token's own FDV at intake ($251,663, implying ~$0.00025). "
                 "Boepln's +15,295% is worse: its last trade printed $2.04 on "
                 "**$0.42** of volume. You cannot sell $100 into a $0.42 print.")
    lines.append("")
    lines.append(f"**Strategy 5's raw mean (+{s5a['mean_net_pct']:,.0f}%) is a "
                 "cross-pool artifact, not a return.** It mixes series: entry from "
                 "the birth pool's 5-min series, exit from token_daily (the most "
                 "liquid pool). Birth-pool and liquid-pool prices can disagree by "
                 "orders of magnitude — pool '.' entered at $3.3e-09 in a birth "
                 "pool that crashed 8,500x inside its creation bucket, while "
                 "token_daily held $2.8e-05, a +855,399% paper return no trader "
                 "could realise (the birth pool never recovered). The "
                 "token-consistent sensitivity below (token_daily for entry AND "
                 "exit, executable prices) gives strategy 5 a realisable mean net "
                 f"of {tc_full_b['mean_net_pct']}% (zero-recovery, ex-best "
                 f"{tc_full_b['mean_net_pct_ex_best']}%), median "
                 f"{tc_full_b['median_net_pct']}%, win rate "
                 f"{tc_full_b['win_rate_pct']}% on the same zero-recovery basis — "
                 "the 7-day hold loses like everything else. Its mark-to-last mean "
                 f"({tc_full_a['mean_net_pct']}%) is still one dust print: Gold "
                 "exits on a day that traded $0.06; excluding it the mark-to-last "
                 f"mean is {tc_full_a['mean_net_pct_ex_best']}%.)")
    lines.append("")
    lines.append("**The tradeable version of the strategies is the "
                 "executable-price table below**: only candles that traded at "
                 "least the $100 position size count as prices you could buy or "
                 "sell at. 316 pools have no executable entry at all and are "
                 "excluded there. Under zero-recovery (variant b) — the value you "
                 "could actually realise — excluding the single 0xTraction trade, "
                 "every 24h/48h hold strategy averages about −77% to −81% "
                 f"(strategy 1: {ex_s1b['mean_net_pct_ex_best']}%; take-profit: "
                 f"{ex_s2b['mean_net_pct_ex_best']}%). The median realisable "
                 "outcome is −100%: most positions have no liquid exit at all "
                 f"({ex_s1b['no_exec_exit_count']} of {ex_s1b['pools_entered']} in "
                 "strategy 1).")
    lines.append("")
    lines.append("### Executable prices only (candle volume >= $100)")
    lines.append("")
    lines.append("| Strategy | Entered | Uninvestable | No liquid exit | Win rate (b) | "
                 "Median net (b) | Mean net (b) | Mean net (b) ex-best | Total net (b) | Survivors-only mean net (b) | Bias gap (b) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in STRATEGIES:
        f = ex[cfg["id"]]["full"]["zero_recovery"]
        sv = ex[cfg["id"]]["survivors_only"]["zero_recovery"]
        gap = ex[cfg["id"]]["bias_gap_pp"]["zero_recovery"]["mean_net_pp"]
        lines.append(f"| {cfg['name']} | {f['pools_entered']} | {f['unenterable']} | "
                     f"{f['no_exec_exit_count']} ({f['no_exec_exit_share_pct']}%) | "
                     f"{f['win_rate_pct']}% | {f['median_net_pct']}% | {f['mean_net_pct']}% | "
                     f"{f['mean_net_pct_ex_best']}% | "
                     f"${f['total_net_usd']:,.0f} | {sv['mean_net_pct']}% | {gap:+.2f} pp |")
    lines.append("")
    lines.append("And under mark-to-last-trade (variant a) on executable prices — "
                 "note variant (a) still books dust prints, so Boepln's $0.42 "
                 "print still props up these means:")
    lines.append("")
    lines.append("| Strategy | Mean net (a) | Mean net (a) ex-best | Median net (a) | Win rate (a) |")
    lines.append("|---|---:|---:|---:|---:|")
    for cfg in STRATEGIES:
        f = ex[cfg["id"]]["full"]["mark_to_last_trade"]
        lines.append(f"| {cfg['name']} | {f['mean_net_pct']}% | {f['mean_net_pct_ex_best']}% | "
                     f"{f['median_net_pct']}% | {f['win_rate_pct']}% |")
    lines.append("")
    lines.append("### Strategy 5, token-consistent (entry and exit both from token_daily)")
    lines.append("")
    lines.append("| View | Entered | Unenterable | Mean net (a) | Median net (a) | "
                 "Mean net (b) | Median net (b) | Win rate (a) | Bias gap (a) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for view, label in (("full", "Full cohort"), ("survivors_only", "Survivors only")):
        a = tc[view]["mark_to_last_trade"]
        b = tc[view]["zero_recovery"]
        gap = tc["bias_gap_pp"]["mark_to_last_trade"]["mean_net_pp"]
        lines.append(f"| {label} | {a['pools_entered']} | {a['unenterable']} | "
                     f"{a['mean_net_pct']}% | {a['median_net_pct']}% | {b['mean_net_pct']}% | "
                     f"{b['median_net_pct']}% | {a['win_rate_pct']}% | {gap:+.2f} pp |" if view == "full" else
                     f"| {label} | {a['pools_entered']} | {a['unenterable']} | "
                     f"{a['mean_net_pct']}% | {a['median_net_pct']}% | {b['mean_net_pct']}% | "
                     f"{b['median_net_pct']}% | {a['win_rate_pct']}% | — |")
    lines.append("")
    lines.append("Two facts drive the losses:")
    lines.append("")
    lines.append("1. **Most pools never trade again.** "
                 f"{c['pct_only_creation_bucket_trade']}% of pools have their only "
                 "trade in the creation bucket. Under zero-recovery those positions "
                 "are −100%; under mark-to-last-trade they sit at roughly −2.6% "
                 "(round-trip costs on an unmoved price). The no-exit share column "
                 "above is the size of that block in each strategy.")
    lines.append("2. **Survivorship bias is enormous — except where it flips.** The "
                 "bias-gap column shows how much better the same strategy looks "
                 "when dead pools are dropped. For the 24h/48h holds the gap is "
                 "hundreds of percentage points of mean return on the raw table. "
                 "For strategy 5 the gap is NEGATIVE on executable prices "
                 f"({ex_s5b['mean_net_pct']}% full vs "
                 f"{ex['s5_hold_7d']['survivors_only']['zero_recovery']['mean_net_pct']}% "
                 "survivors-only): the biggest 7-day pumps had already died by "
                 "9–10 Dec, so restricting to survivors understates the 7-day "
                 "return. Either way, the survivors-only view is not the strategy's "
                 "return.")
    lines.append("")
    lines.append("Take-profit (+50%) is the only variant that changes the shape: "
                 "it caps the upside at +50% per trade, which kills the dust-print "
                 "jackpots but also the only source of positive mean return — its "
                 "executable zero-recovery mean is the only negative raw (b) mean "
                 f"of the five ({ex_s2b['mean_net_pct']}%), and ex-best it is "
                 "unremarkable next to the holds. "
                 "Stop-loss (−25%) barely differs from plain holding, because most "
                 "losers never trade again at all: there is no price action to stop "
                 "out of.")
    lines.append("")
    lines.append("Censoring matters too: most pools are so young that their 24h/48h/7d "
                 "hold window runs past the observation end, so their exit is the last "
                 "observed trade, not a true end-of-hold price (see 'censored' counts "
                 "in results.json). The fully-observed subset below — pools whose hold "
                 "window actually ended before the observation end — is the cleaner "
                 "read on the hold strategies, at the cost of a smaller, older sample.")
    lines.append("")
    lines.append("### Fully-observed holds only (hold window ended before observation end)")
    lines.append("")
    lines.append("| Strategy | Entered | Mean net (a) | Median net (a) | Win rate (a) | "
                 "Mean net (b) | Median net (b) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    fo = r["fully_observed_subset"]
    for cfg in STRATEGIES:
        a = fo[cfg["id"]]["full"]["mark_to_last_trade"]
        b = fo[cfg["id"]]["full"]["zero_recovery"]
        lines.append(f"| {cfg['name']} | {a['pools_entered']} | {a['mean_net_pct']}% | "
                     f"{a['median_net_pct']}% | {a['win_rate_pct']}% | {b['mean_net_pct']}% | "
                     f"{b['median_net_pct']}% |")
    lines.append("")
    lines.append("### Fully-observed holds, executable prices only")
    lines.append("")
    lines.append("| Strategy | Entered | Mean net (a) | Median net (a) | Mean net (b) | Median net (b) |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    fo_ex = r["sensitivities"]["executable_prices_min_candle_volume_usd_100"]["fully_observed_subset"]
    for cfg in STRATEGIES:
        a = fo_ex[cfg["id"]]["full"]["mark_to_last_trade"]
        b = fo_ex[cfg["id"]]["full"]["zero_recovery"]
        lines.append(f"| {cfg['name']} | {a['pools_entered']} | {a['mean_net_pct']}% | "
                     f"{a['median_net_pct']}% | {b['mean_net_pct']}% | {b['median_net_pct']}% |")
    lines.append("")
    lines.append("Strategy 5's fully-observed means above are still the cross-pool "
                 "artifact (pool '.'); the token-consistent table is the honest "
                 "7-day read.")
    lines.append("")
    lines.append("### Sensitivities")
    lines.append("")
    lines.append("- **Strict entry rule** (first real candle with timestamp ≥ "
                 "pool_created_at, excluding the creation bucket): "
                 f"{c['unenterable_strict_rule']} pools become unenterable — their only "
                 "trade sits in the creation bucket. Full results per strategy are in "
                 "results.json under sensitivities.")
    lines.append("- **Strategy 5, no-lookahead exit** (last daily candle strictly "
                 "before the exit day, instead of the exit-day close): full-cohort "
                 f"mean net (a) {r['sensitivities']['strategy5_no_lookahead']['s5_hold_7d']['full']['mark_to_last_trade']['mean_net_pct']}%, "
                 f"(b) {r['sensitivities']['strategy5_no_lookahead']['s5_hold_7d']['full']['zero_recovery']['mean_net_pct']}%; "
                 f"survivors-only mean net (a) {r['sensitivities']['strategy5_no_lookahead']['s5_hold_7d']['survivors_only']['mark_to_last_trade']['mean_net_pct']}%. "
                 "Only 40 pools are old enough for a full 7-day hold; 974 of 1,014 "
                 "are censored at the observation end in strategy 5.")
    lines.append("")
    lines.append("## Limitations")
    lines.append("")
    lines.append("- Stated sample, not a census: 1,014 pools from newest-first "
                 "intake windows; oldest windows under-represent deaths because "
                 "discovery sheds dead pools as they age (cohort.json meta).")
    lines.append("- 5-min candles are bucket-start timestamped; a bucket's close is "
                 "realised up to 5 minutes after its timestamp. Exits use the last "
                 "candle at or before the exit time, so up to 5 minutes of "
                 "lookahead is embedded in 5-min exits (negligible).")
    lines.append("- Strategy 5 daily exits embed up to ~24h of lookahead (exit-day "
                 "close); the no-lookahead sensitivity above bounds it.")
    lines.append("- Entry at the creation bucket's close assumes you can buy at that "
                 "close ~5 minutes after creation; real-world fills on a minutes-old "
                 "pool would face wider spreads and failed transactions than the "
                 "assumed 1% slippage.")
    lines.append("- Lifetimes use candle timestamps (bucket/day starts): a lower bound "
                 "for pools whose last activity is only visible in daily candles.")
    lines.append("- Costs are assumptions (0.3% fee + 1% slippage per side), not "
                 "measured fills.")
    lines.append("")
    lines.append("## Reproducibility")
    lines.append("")
    lines.append("Every number in results.json is recomputable from the local data by "
                 "running `python3 src/engine.py` from the project root. No API calls "
                 "are made.")
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
    print("wrote results/results.json and results/summary.md")
