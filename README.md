# Honest Solana Backtester

An honest backtester for Solana trading strategies: real pool history including dead and rugged tokens, so results are not inflated by survivorship bias.

Built for the CoinGecko x Superteam Long Tail hackathon (Trading & Financial Markets track).

## The survivorship-bias problem

Most Solana backtests only look at tokens that are still alive today. Tokens that rugged, died, or were abandoned are silently dropped from the sample — so any strategy tested on the survivors looks better than it really was. A strategy that "would have worked" on the tokens you can still find may have lost money on the ones that disappeared.

This build is different in three ways:

1. **True birth-cohort intake, frozen locally.** Pools are captured by birth cohort (pools born in a given window) and the intake snapshot is saved to `data/` and committed to this repo. The cohort is frozen at capture time, so dead pools cannot quietly drop out later.
2. **5-minute candles for the first 48 hours.** The earliest, most volatile part of a pool's life is where most strategies win or lose. We use 5-minute candles for the first 48 hours after birth, then daily candles after that.
3. **Side-by-side with-vs-without bias comparison.** Every result is reported twice: once on the full cohort (including dead and rugged tokens) and once on the survivors only, so the size of the survivorship bias is visible instead of hidden.

## Results — the honest headline

Cohort: **1,014 Solana pools**, captured at birth and frozen 10 Dec 2026 21:51 UTC. Equal weight, $100 per entered pool. Costs: 0.3% fee + 1% slippage per side. Full results in `results/summary.md` and `results/results.json`; the readable page is `docs/index.html`.

**The typical trade loses in every strategy.** The median net return is **−2.57%** — exactly the round-trip trading cost — because the median position never trades again after entry. Win rates are **8.19%–11.74%**. Roughly 9 in 10 buy-at-creation bets lose money.

| Strategy | Entered | Win rate | Median net | Mean net | Survivors-only mean | Bias gap |
|---|---:|---:|---:|---:|---:|---:|
| Buy at creation, hold 24h | 1,014 | 8.19% | −2.57% | +1,240.22% | +1,544.32% | +304.10 pp |
| Buy at creation, take-profit +50%, else hold 24h | 1,014 | 10.36% | −2.57% | +10.49% | +15.12% | +4.63 pp |
| Buy at creation, stop-loss −25%, else hold 24h | 1,014 | 8.19% | −2.57% | +1,240.87% | +1,544.99% | +304.12 pp |
| Buy at creation, hold 48h | 1,014 | 8.19% | −2.57% | +1,241.61% | +1,546.10% | +304.49 pp |
| Buy at creation, hold 7 days | 1,014 | 11.74% | −2.57% | +1,461,186,885.07%* | +1,814,781,003.49%* | —* |

\* Strategy 5's raw mean is a cross-pool measurement artifact, not a return: entry comes from the birth pool's 5-minute series and exit from `token_daily` (the most liquid pool), and the two series can disagree by orders of magnitude. The token-consistent read of the 7-day hold (entry and exit both from `token_daily`, executable prices) is a mean net of **−7.92%** (zero-recovery), median −2.57%, win rate 1.09% — the 7-day hold loses like everything else.

**The positive means are a mirage built on dust prints and one trade.** The hold-24h mean of +1,240% is one trade: 0xTraction, +1,249,219%, which is 99.33% of the strategy's entire total return. Excluding that one trade the mean is +8.26% (mark-to-last) and −38.39% (zero-recovery). Boepln's +15,295% printed on **$0.42** of volume — you cannot sell $100 into a $0.42 print.

**The tradeable reality is worse.** Counting only candles that traded at least the $100 position size, and valuing positions with no liquid exit at zero, every 24h/48h strategy averages about **−77% to −81%** excluding the single 0xTraction trade (hold 24h: −81.1%; take-profit: −76.97%). The median realisable outcome is **−100%**: most positions have no liquid exit at all (591 of 698 in hold 24h).

**The cohort itself is the story.** 47.73% of pools traded only in their creation bucket, never again. Median pool lifetime is ~1.2 minutes. Among pools old enough to have had time to die (aged ≥48h), only **17.5% survived**. The 80.47% headline survivor rate is mostly youth, not health — 774 of the 1,014 pools are under 48h old.

## The five strategies

All five buy at creation, at the close of the first 5-minute bucket with a real trade (volume > 0). Each is computed twice: full cohort and survivors only.

1. **Hold 24h** — exit at the close 24 hours after entry.
2. **Take-profit +50%** — sell if the price rises 50% above entry; otherwise hold 24h.
3. **Stop-loss −25%** — sell if the price falls 25% below entry; otherwise hold 24h.
4. **Hold 48h** — exit at the close 48 hours after entry.
5. **Hold 7 days** — exit at the close 7 days after entry, on the token's daily series (`token_daily`), which follows the most liquid pool across graduation.

Exit valuations are reported two ways: (a) mark-to-last-trade, where a position with no trade after entry is valued at its entry price, and (b) conservative zero-recovery, where it is valued at 0. The bias gap is the survivors-only mean net return minus the full-cohort mean net return, in percentage points.

## Methodology

**Cohort intake.** Pools were captured through CoinGecko's on-chain megafilter by pool age (windows from 0 to 336 hours), with no filtering on reserve, volume, or FDV at intake — filtering on current state would reintroduce the bias this project exists to remove. Intake ran 10 Dec 2026 21:28–21:29 UTC and froze **1,014 pools** with their intake-time reserves to `data/cohort.json`. Reproduce it with `src/intake.py`. DEX mix: pump.fun 808, pumpswap 65, meteora-damm-v2 61, meteora-dbc 52, raydium-launchlab 11.

**Price history.** For each pool, `src/fetch_ohlcv.py` pulled daily candles for its full life plus 5-minute candles for the first 48 hours (576 buckets) from CoinGecko's on-chain OHLCV endpoint — 31,456 candles across 1,014 pools, 0 failures, ~3,042 API calls (~0.6% of the Analyst monthly quota). The data lives in `data/ohlcv/`. One quirk, handled honestly: 5-minute pages truncate at the last real trade (median 2 real candles per pool), so the engine expands the grid locally as flat-at-last-close, volume 0. Zero-volume flat candles returned by the API are filler, not trades; only volume > 0 rows count as trades.

**Engine.** `src/engine.py` is pure functions over the local frozen data — no API calls. Re-running it reproduces every number in `results/`. `src/build_page.py` generates `docs/index.html` from `results/results.json`.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# add your own CoinGecko API key to .env
```

## How CoinGecko API is used

- **Megafilter for birth-cohort intake** — CoinGecko's on-chain megafilter is used to find pools by age, so the intake captures pools born in a specific window rather than whatever happens to be trending now.
- **OHLCV for pool price history** — CoinGecko's OHLCV endpoint provides the pool price history used for backtesting (5-minute candles for the first 48 hours, daily candles after).
- **Pro API** — requests go to the Pro host, `pro-api.coingecko.com`, with the key sent in the `x-cg-pro-api-key` header. The key lives in `.env` and is never committed.

## How Solana is used

- The backtest runs on **Solana mainnet pools**. The unit of selection is the pool, identified by its pool address and base-mint address.
- **Graduation handling:** the 7-day hold exits on the token's daily series (`token_daily`), which follows the token's most liquid pool across graduation (e.g. from a bonding curve to a DEX). The 5-minute strategies (24h/48h holds, take-profit, stop-loss) track the birth pool itself: a pool that graduates and stops trading in its birth pool scores as a dead position there. Tokens that appear in more than one pool are treated as separate pools in those strategies.

## Repository layout

```text
README.md            This file
src/
  intake.py          Birth-cohort intake via megafilter (freezes data/cohort.json)
  fetch_ohlcv.py     OHLCV fetch per pool (daily + 5-min first 48h)
  engine.py          Strategy engine — pure functions over local data
  build_page.py      Generates docs/index.html from results/results.json
  check_page.py      Verifies every number on the page traces to results.json
data/
  cohort.json        The frozen 1,014-pool birth cohort + intake-time reserves
  intake_log.md      Intake honesty log (windows, counts, caveats)
  ohlcv/             Per-pool price history (1,014 files)
  raw/               Raw megafilter responses behind the intake
  ohlcv_fetch_log.md OHLCV fetch log
results/
  results.json       Every computed number (machine-readable)
  summary.md         Full write-up: tables, definitions, sensitivities
docs/
  index.html         Readable results page (GitHub Pages-ready from docs/)
  demo.mp4           Demo video, under 3 minutes
  submission.md      Superteam Earn submission fields + X announcement draft
```

## Reproduce

```bash
# 1. Intake (needs a CoinGecko API key in .env)
python3 src/intake.py
# 2. Fetch OHLCV for the frozen cohort
python3 src/fetch_ohlcv.py
# 3. Run the engine (offline, reproduces results/)
python3 src/engine.py
# 4. Rebuild the results page
python3 src/build_page.py
# 5. Verify the page against results.json
python3 src/check_page.py
```

## Limits

Be honest about what this does not do:

- The stated sample is **not a full census** of Solana pools — it is the cohort we were able to capture.
- **Oldest cohorts under-represent deaths**, because discovery sheds dead pools over time: the further back you go, the more dead pools have already vanished from discovery, so the oldest cohorts look healthier than they were.
- **No historical liquidity** — entry liquidity comes only from the intake snapshot, not from a historical liquidity series.
- **Daily / 5-minute candles, not tick data** — intraday fills inside a candle are approximations.
- **No wallet or on-chain transactions** — this is a paper simulation only. No trades are executed, and no funds move.

## Data by CoinGecko

Price and pool data by CoinGecko.
