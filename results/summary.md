# Long-tail backtest — results

Buy-at-creation strategies on 1,014 Solana pools, frozen at the observation end **10 Dec 2026 22:51 WAT**. Equal weight, $100 per entered pool. Costs: 0.3% fee + 1% slippage per side, applied identically to both cohort views.

## Definitions (exactly as computed)

- **survivor**: token_daily has a candle dated 2026-12-09 or 2026-12-10 with volume > 0; everything else is DEAD.
- **entry_price**: Close of the first 5-minute bucket with a real trade (volume > 0), on the 576-bucket grid starting at pool_created_at aligned to the 5-min grid; the bucket containing pool creation counts. A pool with no 5-min trade at all is unenterable.
- **exit_valuation**: Exit at the last traded close at or before the exit time. Variant (a) mark-to-last-trade values a position with no trade after entry at its entry price; variant (b) zero-recovery values it at 0.
- **costs**: 0.3% fee per side + 1% slippage per side (buy x1.013, sell x0.987), applied identically to both cohort views. Gross and net returns reported.
- **position_sizing**: Equal weight, $100 notional per entered pool.
- **no_exit_trade**: No real (volume > 0) trade strictly after the entry bucket and at or before the exit time.
- **no_exec_exit**: No post-entry trade whose candle traded >= $100 (the executable-price screen); the position has no liquid exit.
- **mean_net_pct_ex_best**: Mean net return excluding the single best trade — shows how much of the mean is one trade.
- **best_trade_share_of_total_net_pct**: Share of the total net P&L contributed by the single best trade.
- **censored**: Scheduled exit time falls after the observation end; the position is exited at the last traded close observed before the observation end. Strategy 5 pools younger than 7 days exit at the observation end.
- **win_rate**: Share of entered positions with net return > 0.
- **bias_gap_pp**: Survivors-only mean return minus full-cohort mean return, in percentage points.

## Cohort facts

- Pools: **1014**. Survivors: **816** (80.47%). Dead: **198** (19.53%).
- **Read the split with the age skew in mind.** Every pool created on 9–10 Dec is a 'survivor' by definition (it traded on its creation day), and 774 of the 1014 pools are under 48h old. Among pools aged **≥48h, only 17.5% survived** (42 of 240, 82.5% dead). Survivor rate by age band:
  - 0-1h: 116/116 survivors (100.0%)
  - 1-2h: 120/120 survivors (100.0%)
  - 2-4h: 119/119 survivors (100.0%)
  - 4-8h: 99/99 survivors (100.0%)
  - 8-12h: 80/80 survivors (100.0%)
  - 12-24h: 100/100 survivors (100.0%)
  - 24-36h: 60/60 survivors (100.0%)
  - 36-48h: 80/80 survivors (100.0%)
  - 48-72h: 24/80 survivors (30.0%)
  - 72-96h: 3/40 survivors (7.5%)
  - 96-120h: 5/40 survivors (12.5%)
  - 120-168h: 3/40 survivors (7.5%)
  - 168-240h: 1/20 survivors (5.0%)
  - 240-336h: 6/20 survivors (30.0%)
- Every pool traded after creation (100.0% have at least one real 5-min trade), but 47.73% traded **only** in the 5-minute bucket containing their creation and never again in the first 48h; only 52.27% ever traded in a later 5-min bucket.
- Median lifetime (last observed trade minus creation): **0.0192h** — half the cohort's last trade is within minutes of creation. Lifetime distribution: last_trade_in_creation_bucket_only (lifetime <= 0h): 473, 0-1h: 344, 1-24h: 136, 24-48h: 23, >48h: 38. (Candle timestamps are bucket/day starts, so creation-bucket-only pools show a lifetime of ~0 to −0.08h.)
- Entry: 1007 pools entered at the creation bucket's close, 7 at a later bucket, **0 unenterable** (every pool had at least one real 5-min trade).
- 5-min expansion: 1014 of 1014 pools needed grid expansion (579,519 filled buckets out of 584,064); median real 5-min candles per pool: 2.0. 24,215 of 28,763 returned 5-min rows are zero-volume flat filler, not trades.

## Headline: full cohort vs survivors only

Each strategy is computed twice — once on the full birth cohort (the honest number) and once on survivors only (what a chart that only shows tokens still trading would suggest). The bias gap is survivors-only mean net return minus full-cohort mean net return.

### Exit variant (a) mark-to-last-trade

| Strategy | Entered | No-exit trade | Win rate | Median net | Mean net | Total net ($100/pool) | Lost >99% | Survivors-only mean net | Bias gap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Buy at creation, hold 24h, exit at close (5-min) | 1014 | 485 (47.83%) | 8.19% | -2.57% | 1240.22% | $1,257,584 (1240.22%) | 2.76% | 1544.32% | +304.10 pp |
| Buy at creation, take-profit +50%, else hold 24h (5-min) | 1014 | 485 (47.83%) | 10.36% | -2.57% | 10.49% | $10,640 (10.49%) | 2.37% | 15.12% | +4.63 pp |
| Buy at creation, stop-loss -25%, else hold 24h (5-min) | 1014 | 485 (47.83%) | 8.19% | -2.57% | 1240.87% | $1,258,240 (1240.87%) | 2.47% | 1544.99% | +304.12 pp |
| Buy at creation, hold 48h, exit at close (5-min) | 1014 | 485 (47.83%) | 8.19% | -2.57% | 1241.61% | $1,258,989 (1241.61%) | 2.96% | 1546.1% | +304.49 pp |
| Buy at creation, hold 7 days, exit at close (token daily) | 1014 | 0 (0.0%) | 11.74% | -2.57% | 1461186885.07% | $1,481,643,501,464 (1461186885.07%) | 2.86% | 1814781003.49% | +353594118.42 pp |

### Exit variant (b) conservative zero-recovery

| Strategy | Entered | No-exit trade | Win rate | Median net | Mean net | Total net ($100/pool) | Lost >99% | Survivors-only mean net | Bias gap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Buy at creation, hold 24h, exit at close (5-min) | 1014 | 485 (47.83%) | 8.19% | -99.24% | 1193.62% | $1,210,329 (1193.62%) | 50.59% | 1496.44% | +302.82 pp |
| Buy at creation, take-profit +50%, else hold 24h (5-min) | 1014 | 485 (47.83%) | 10.36% | -99.07% | -36.11% | $-36,615 (-36.11%) | 50.2% | -32.76% | +3.35 pp |
| Buy at creation, stop-loss -25%, else hold 24h (5-min) | 1014 | 485 (47.83%) | 8.19% | -99.19% | 1194.27% | $1,210,985 (1194.27%) | 50.3% | 1497.11% | +302.84 pp |
| Buy at creation, hold 48h, exit at close (5-min) | 1014 | 485 (47.83%) | 8.19% | -99.34% | 1195.0% | $1,211,734 (1195.0%) | 50.79% | 1498.22% | +303.22 pp |
| Buy at creation, hold 7 days, exit at close (token daily) | 1014 | 0 (0.0%) | 11.74% | -2.57% | 1461186885.07% | $1,481,643,501,464 (1461186885.07%) | 2.86% | 1814781003.49% | +353594118.42 pp |

## What the numbers say — read this before the means

**The typical trade loses.** In every strategy, the median net return is −2.57% — exactly the round-trip cost — because the median position never trades again after entry (or never moves).
Win rates are 8.19%–11.74% across strategies. Roughly 9 in 10 buy-at-creation bets lose money.

**The positive means are a mirage built on dust prints and one trade.** Strategy 1's mean net return is +1,240%, but the single best trade — 0xTraction, +1,249,219% — is 99.33% of its entire total net return. Excluding that one trade the mean is +8.26% (mark-to-last) and -38.39% (zero-recovery). The 0xTraction exit printed $2.29 on $5,353 of volume after the token traded at $0.0002–$0.0004 — a 7,000x single-bucket jump that contradicts the token's own FDV at intake ($251,663, implying ~$0.00025). Boepln's +15,295% is worse: its last trade printed $2.04 on **$0.42** of volume. You cannot sell $100 into a $0.42 print.

**Strategy 5's raw mean (+1,461,186,885%) is a cross-pool artifact, not a return.** It mixes series: entry from the birth pool's 5-min series, exit from token_daily (the most liquid pool). Birth-pool and liquid-pool prices can disagree by orders of magnitude — pool '.' entered at $3.3e-09 in a birth pool that crashed 8,500x inside its creation bucket, while token_daily held $2.8e-05, a +855,399% paper return no trader could realise (the birth pool never recovered). The token-consistent sensitivity below (token_daily for entry AND exit, executable prices) gives strategy 5 a realisable mean net of -7.92% (zero-recovery, ex-best -9.29%), median -2.57%, win rate 1.09% on the same zero-recovery basis — the 7-day hold loses like everything else. Its mark-to-last mean (850.72%) is still one dust print: Gold exits on a day that traded $0.06; excluding it the mark-to-last mean is -2.29%.)

**The tradeable version of the strategies is the executable-price table below**: only candles that traded at least the $100 position size count as prices you could buy or sell at. 316 pools have no executable entry at all and are excluded there. Under zero-recovery (variant b) — the value you could actually realise — excluding the single 0xTraction trade, every 24h/48h hold strategy averages about −77% to −81% (strategy 1: -81.1%; take-profit: -76.97%). The median realisable outcome is −100%: most positions have no liquid exit at all (591 of 698 in strategy 1).

### Executable prices only (candle volume >= $100)

| Strategy | Entered | Uninvestable | No liquid exit | Win rate (b) | Median net (b) | Mean net (b) | Mean net (b) ex-best | Total net (b) | Survivors-only mean net (b) | Bias gap (b) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Buy at creation, hold 24h, exit at close (5-min) | 698 | 316 | 591 (84.67%) | 6.59% | -100.0% | 1708.73% | -81.1% | $1,192,692 | 2170.37% | +461.64 pp |
| Buy at creation, take-profit +50%, else hold 24h (5-min) | 698 | 316 | 570 (81.66%) | 9.74% | -100.0% | -75.57% | -76.97% | $-52,745 | -75.56% | +0.01 pp |
| Buy at creation, stop-loss -25%, else hold 24h (5-min) | 698 | 316 | 532 (76.22%) | 6.59% | -100.0% | 1711.49% | -78.33% | $1,194,621 | 2173.4% | +461.91 pp |
| Buy at creation, hold 48h, exit at close (5-min) | 698 | 316 | 594 (85.1%) | 6.73% | -100.0% | 1708.64% | -81.19% | $1,192,630 | 2170.08% | +461.44 pp |
| Buy at creation, hold 7 days, exit at close (token daily) | 698 | 316 | 62 (8.88%) | 8.88% | -2.57% | 4119.66% | 2333.29% | $2,875,522 | 2288.39% | -1831.27 pp |

And under mark-to-last-trade (variant a) on executable prices — note variant (a) still books dust prints, so Boepln's $0.42 print still props up these means:

| Strategy | Mean net (a) | Mean net (a) ex-best | Median net (a) | Win rate (a) |
|---|---:|---:|---:|---:|
| Buy at creation, hold 24h, exit at close (5-min) | 1803.29% | 13.6% | -2.57% | 9.17% |
| Buy at creation, take-profit +50%, else hold 24h (5-min) | 17.22% | -4.7% | -2.57% | 11.46% |
| Buy at creation, stop-loss -25%, else hold 24h (5-min) | 1803.86% | 14.17% | -2.57% | 9.17% |
| Buy at creation, hold 48h, exit at close (5-min) | 1803.11% | 13.41% | -2.57% | 9.31% |
| Buy at creation, hold 7 days, exit at close (token daily) | 4125.16% | 2338.8% | -2.57% | 9.74% |

### Strategy 5, token-consistent (entry and exit both from token_daily)

| View | Entered | Unenterable | Mean net (a) | Median net (a) | Mean net (b) | Median net (b) | Win rate (a) | Bias gap (a) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Full cohort | 731 | 283 | 850.72% | -2.57% | -7.92% | -2.57% | 2.46% | +211.27 pp |
| Survivors only | 586 | 230 | 1061.99% | -2.57% | -6.85% | -2.57% | 2.22% | — |

Two facts drive the losses:

1. **Most pools never trade again.** 47.73% of pools have their only trade in the creation bucket. Under zero-recovery those positions are −100%; under mark-to-last-trade they sit at roughly −2.6% (round-trip costs on an unmoved price). The no-exit share column above is the size of that block in each strategy.
2. **Survivorship bias is enormous — except where it flips.** The bias-gap column shows how much better the same strategy looks when dead pools are dropped. For the 24h/48h holds the gap is hundreds of percentage points of mean return on the raw table. For strategy 5 the gap is NEGATIVE on executable prices (4119.66% full vs 2288.39% survivors-only): the biggest 7-day pumps had already died by 9–10 Dec, so restricting to survivors understates the 7-day return. Either way, the survivors-only view is not the strategy's return.

Take-profit (+50%) is the only variant that changes the shape: it caps the upside at +50% per trade, which kills the dust-print jackpots but also the only source of positive mean return — its executable zero-recovery mean is the only negative raw (b) mean of the five (-75.57%), and ex-best it is unremarkable next to the holds. Stop-loss (−25%) barely differs from plain holding, because most losers never trade again at all: there is no price action to stop out of.

Censoring matters too: most pools are so young that their 24h/48h/7d hold window runs past the observation end, so their exit is the last observed trade, not a true end-of-hold price (see 'censored' counts in results.json). The fully-observed subset below — pools whose hold window actually ended before the observation end — is the cleaner read on the hold strategies, at the cost of a smaller, older sample.

### Fully-observed holds only (hold window ended before observation end)

| Strategy | Entered | Mean net (a) | Median net (a) | Win rate (a) | Mean net (b) | Median net (b) |
|---|---:|---:|---:|---:|---:|---:|
| Buy at creation, hold 24h, exit at close (5-min) | 380 | 30.91% | -2.57% | 8.95% | -11.14% | -95.71% |
| Buy at creation, take-profit +50%, else hold 24h (5-min) | 380 | 36.39% | -2.57% | 11.84% | -5.66% | -91.9% |
| Buy at creation, stop-loss -25%, else hold 24h (5-min) | 380 | 31.72% | -2.57% | 8.95% | -10.33% | -94.95% |
| Buy at creation, hold 48h, exit at close (5-min) | 240 | -12.94% | -2.57% | 9.17% | -48.67% | -84.48% |
| Buy at creation, hold 7 days, exit at close (token daily) | 40 | 20809.43% | -12.26% | 5.0% | 20809.43% | -12.26% |

### Fully-observed holds, executable prices only

| Strategy | Entered | Mean net (a) | Median net (a) | Mean net (b) | Median net (b) |
|---|---:|---:|---:|---:|---:|
| Buy at creation, hold 24h, exit at close (5-min) | 275 | 41.18% | -2.57% | -79.86% | -100.0% |
| Buy at creation, take-profit +50%, else hold 24h (5-min) | 275 | 48.12% | -2.57% | -71.96% | -100.0% |
| Buy at creation, stop-loss -25%, else hold 24h (5-min) | 275 | 41.94% | -2.57% | -77.11% | -100.0% |
| Buy at creation, hold 48h, exit at close (5-min) | 178 | -15.74% | -2.73% | -75.51% | -100.0% |
| Buy at creation, hold 7 days, exit at close (token daily) | 31 | 26855.59% | -14.45% | 26834.6% | -25.28% |

Strategy 5's fully-observed means above are still the cross-pool artifact (pool '.'); the token-consistent table is the honest 7-day read.

### Sensitivities

- **Strict entry rule** (first real candle with timestamp ≥ pool_created_at, excluding the creation bucket): 483 pools become unenterable — their only trade sits in the creation bucket. Full results per strategy are in results.json under sensitivities.
- **Strategy 5, no-lookahead exit** (last daily candle strictly before the exit day, instead of the exit-day close): full-cohort mean net (a) 950114.43%, (b) 950053.51%; survivors-only mean net (a) 222075.26%. Only 40 pools are old enough for a full 7-day hold; 974 of 1,014 are censored at the observation end in strategy 5.

## Limitations

- Stated sample, not a census: 1,014 pools from newest-first intake windows; oldest windows under-represent deaths because discovery sheds dead pools as they age (cohort.json meta).
- 5-min candles are bucket-start timestamped; a bucket's close is realised up to 5 minutes after its timestamp. Exits use the last candle at or before the exit time, so up to 5 minutes of lookahead is embedded in 5-min exits (negligible).
- Strategy 5 daily exits embed up to ~24h of lookahead (exit-day close); the no-lookahead sensitivity above bounds it.
- Entry at the creation bucket's close assumes you can buy at that close ~5 minutes after creation; real-world fills on a minutes-old pool would face wider spreads and failed transactions than the assumed 1% slippage.
- Lifetimes use candle timestamps (bucket/day starts): a lower bound for pools whose last activity is only visible in daily candles.
- Costs are assumptions (0.3% fee + 1% slippage per side), not measured fills.

## Reproducibility

Every number in results.json is recomputable from the local data by running `python3 src/engine.py` from the project root. No API calls are made.
