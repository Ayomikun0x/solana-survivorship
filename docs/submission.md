# Honest Solana Backtester — submission pack

Prepared 2026-12-10 for the CoinGecko × Superteam Long Tail hackathon.
Deadline: **15 Dec 2026, 23:59 UTC**.
Nothing here has been submitted or posted — submission (Superteam Earn) and the X post both need Ayotomiwa's own accounts.

All figures below are from `results/summary.md` / `results/results.json` (frozen at observation end 10 Dec 2026 22:51 WAT). Repo and demo links are the planned URLs — the repo does not exist yet (see checklist).

---

## 1. Superteam Earn submission fields (ready to paste)

**Project name**
Honest Solana Backtester

**Track**
Trading & Financial Markets

**One-line description**
A backtester for Solana trading strategies that includes dead and rugged pools, so the survivorship bias is measured instead of hidden.

**Longer description**
Most Solana backtests only look at tokens that are still alive today. Tokens that rugged, died, or were abandoned are silently dropped from the sample, so any strategy tested on the survivors looks better than it really was.

Honest Solana Backtester fixes that. It captures 1,014 Solana pools at birth, freezes the cohort locally so dead pools cannot quietly drop out later, and backtests five buy-at-creation strategies (hold 24h, take-profit +50%, stop-loss −25%, hold 48h, hold 7d) on 5-minute candles for the first 48 hours and daily candles after that. Every strategy is run twice — once on the full cohort and once on survivors only — so the size of the survivorship bias is visible instead of assumed away.

The honest headline: the typical trade loses in every strategy. The median net return is −2.57% (exactly the round-trip cost) and win rates are 8–12% — roughly 9 in 10 buy-at-creation bets lose money. The hold-24h mean of +1,240% is one trade (0xTraction, +1,249,219%, 99.33% of the strategy's entire total return); excluding it, the mean is +8.26% (mark-to-last) and −38.39% (zero-recovery). Dropping the dead pools inflates the 24h mean by +304 percentage points. At prices a real trader could actually use (candles with at least $100 of volume), the realisable average is roughly −77% to −81% once that one trade is excluded, and the median realisable outcome is −100% — most positions have no liquid exit at all. The 7-day hold's raw mean of +1.46 billion % is a cross-pool measurement artifact, not a return; the token-consistent read is −7.92%.

The repo includes the frozen cohort data, the engine (`python3 src/engine.py` recomputes every number in `results/results.json` with no API calls), a full results page (`docs/index.html`), and an honest limits section — including that the sample is a stated cohort, not a census, and that the oldest cohorts under-represent deaths.

**How CoinGecko API is used**
- **Megafilter for birth-cohort intake** — CoinGecko's on-chain megafilter finds pools by age, so the intake captures pools born in a specific window (0–1h, 1–2h, … up to 240–336h) rather than whatever happens to be trending now.
- **OHLCV for pool price history** — CoinGecko's OHLCV endpoint provides the pool price history used for backtesting: 5-minute candles for the first 48 hours after birth, then daily candles.
- **Pro API** — requests go to the Pro host, `pro-api.coingecko.com`, with the key sent in the `x-cg-pro-api-key` header. The key lives in `.env` and is never committed.

Data by CoinGecko.

**How Solana is used**
- The backtest runs on **Solana mainnet pools**. The unit of selection is the pool, identified by its pool address and base-mint (base token) address.
- **Graduation:** the 7-day hold exits on the token's daily series (`token_daily`), which follows the token's most liquid pool across graduation; the 5-minute strategies track the birth pool itself. (See "README fixes needed" — the README currently overstates this.)

**Repository URL**
https://github.com/Ayomikun0x/solana-survivorship

**Demo video URL**
https://github.com/Ayomikun0x/solana-survivorship/blob/main/docs/demo.mp4

**Team**
Ayotomiwa — X: @Blockventis (solo builder)

---

## 2. X announcement (as @Blockventis)

### Main post

> Every Solana backtest you've seen only counts the tokens still alive.
>
> I bought all 1,014 pools at birth — dead and rugged ones included. Median trade: -2.57%. The +1,240% mean is one trade.
>
> Built with @coingecko_api for @superteam ↓
> https://github.com/Ayomikun0x/solana-survivorship

(258 chars by X's count — URLs count as 23. Tags @coingecko_api and @superteam included, repo link included.)

### Follow-up thread (optional, reply to the main post)

**1/ The bias number**

> Drop the dead pools and the same strategy's mean jumps from +1,240% to +1,544% — survivorship bias inflates it by 304 percentage points.
>
> The charts aren't showing you the strategy's return. They're showing you the survivors'.

(226 chars.)

**2/ The typical trade loses**

> 9 in 10 buy-at-creation bets lose money. Half the pools never trade again after their first 5 minutes.
>
> At prices you could actually trade ($100+ of volume), the realisable average is about -77% to -81%.
>
> Results + code ↓
> https://github.com/Ayomikun0x/solana-survivorship

(245 chars by X's count.)

---

## 3. Pre-submit checklist

- [ ] **Repo created**: public repo `Ayomikun0x/solana-survivorship` on github.com (does not exist yet — Ayotomiwa to create).
- [ ] **Code + data pushed**: `src/`, `data/` (frozen cohort + OHLCV), `results/`, `docs/index.html`, README.
- [ ] **Demo video**: `docs/demo.mp4` does **not** exist in the working directory yet — only `docs/demo_narration.mp3` and `docs/demo_narration.txt` are there. The video still needs to be produced, committed to `docs/demo.mp4`, and checked that it plays from the GitHub blob link above. The repo is public, so anyone with the link can view it once committed.
- [ ] **README sections present** (verified 2026-12-10): setup steps, "How CoinGecko API is used", "How Solana is used", "Data by CoinGecko" attribution — all present.
- [ ] **No API keys anywhere in the repo**: `.env.example` contains only the placeholder `COINGECKO_API_KEY=your_key_here` (verified — no real key). `.env` is gitignored. Before pushing, grep the repo for the real key and for `x-cg-pro-api-key` values; also check `data/` logs (`ohlcv_run*.log`, `data/raw/`) for any leaked key.
- [ ] **README fixes needed applied** (see below) — fix the graduation claim before pushing.
- [ ] **Reproducibility spot-check**: `python3 src/engine.py` from the project root recomputes `results/results.json` with no API calls.
- [ ] **Superteam Earn form**: paste the fields from section 1; confirm the demo video link plays for a signed-out viewer.
- [ ] **X post**: post the main post from @Blockventis, then the two thread replies; confirm the @coingecko_api and @superteam tags rendered.
- [ ] **Deadline**: submit by 15 Dec 2026 23:59 UTC.

---

## README verification

Checked 2026-12-10: every factual claim in `README.md` was compared against `results/summary.md` and `results/results.json`. The graduation-handling bullet now reads exactly as verified (only the 7-day hold follows the token across graduation via `token_daily`; the 5-minute strategies track the birth pool itself). Everything else checked clean — see below.

- Birth-cohort intake frozen in `data/cohort.json` (1,014 pools, intake windows in the file's meta) — matches.
- "5-minute candles for the first 48 hours, then daily candles after that" — matches the 576-bucket (48h) 5-minute grid and the `token_daily` series used for strategy 5.
- Setup steps — `requirements.txt` exists, `.env.example` exists with only the placeholder key, `.env` is gitignored.
- Megafilter intake (`src/intake.py` calls `/onchain/pools/megafilter` with min/max age windows), OHLCV history (`src/fetch_ohlcv.py`), Pro host `pro-api.coingecko.com` via the `coingecko.py` helper — all match.
- Limits section (not a census; oldest cohorts under-represent deaths; no historical liquidity; candles not ticks; paper simulation only) — matches `results/summary.md` limitations.
- "Data by CoinGecko" attribution — present.
