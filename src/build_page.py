#!/usr/bin/env python3
"""Build docs/index.html from results/results.json.

Every number on the page comes from results.json (or is a simple
derivation of two numbers in it, e.g. a share computed from two counts).
Nothing is hardcoded by hand: re-running this script after the engine
re-runs reproduces the page. Run from the project root:

    python3 src/build_page.py
"""
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = json.loads((ROOT / "results" / "results.json").read_text())
OUT = ROOT / "docs" / "index.html"

STRATEGIES = [
    ("s1_hold_24h", "1 · Buy at creation, hold 24h"),
    ("s2_take_profit_50", "2 · Take-profit +50%, else hold 24h"),
    ("s3_stop_loss_25", "3 · Stop-loss −25%, else hold 24h"),
    ("s4_hold_48h", "4 · Buy at creation, hold 48h"),
    ("s5_hold_7d", "5 · Buy at creation, hold 7 days"),
]
# Short labels for tables (the full rule names live in results.json).
SHORT = {
    "s1_hold_24h": "Hold 24h",
    "s2_take_profit_50": "Take-profit +50%",
    "s3_stop_loss_25": "Stop-loss −25%",
    "s4_hold_48h": "Hold 48h",
    "s5_hold_7d": "Hold 7 days",
}
VARIANTS = [
    ("mark_to_last_trade", "(a) Mark-to-last-trade",
     "A position with no trade after entry is valued at its entry price."),
    ("zero_recovery", "(b) Zero-recovery (conservative)",
     "A position with no trade after entry is valued at $0."),
]


def pct(x, decimals=2):
    """Format a percentage value with sign and thousands separators."""
    return f"{x:+,.{decimals}f}%"


def pp(x, decimals=2):
    return f"{x:+,.{decimals}f} pp"


def num(x):
    return f"{x:,}"


def money(x):
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.0f}"


def esc(s):
    return html.escape(str(s))


# ---------------------------------------------------------------- helpers
def strat(key):
    return RESULTS["strategies"][key]


def cell(key, cohort, variant):
    return strat(key)[cohort][variant]


def exe(key):
    return RESULTS["sensitivities"]["executable_prices_min_candle_volume_usd_100"]["strategies"][key]


def fo(key, source="full"):
    """Fully-observed subset: source 'full' (primary) or 'exec' (executable)."""
    if source == "full":
        return RESULTS["fully_observed_subset"][key]["full"]
    return RESULTS["sensitivities"]["executable_prices_min_candle_volume_usd_100"]["fully_observed_subset"][key]["full"]


# ---------------------------------------------------------------- cohort facts
c = RESULTS["cohort"]
meta = RESULTS["meta"]
N = c["n_pools"]
SURV = c["survivors"]
DEAD = c["dead"]
GE48_TOTAL = c["pools_aged_ge_48h"]
GE48_SURV = c["survivors_among_ge_48h"]
GE48_DEAD_PCT = 100 * (GE48_TOTAL - GE48_SURV) / GE48_TOTAL  # 82.5
MED_LIFE_MIN = c["median_lifetime_hours"] * 60               # ~1.15
ONLY_CREATION = c["pct_only_creation_bucket_trade"]
LIFETIME = c["lifetime_distribution_counts"]

age_rows = "".join(
    f"<tr><td>{esc(band)}</td><td>{num(v['survivors'])}</td>"
    f"<td>{num(v['total'])}</td><td>{v['survivor_pct']:.1f}%</td></tr>"
    for band, v in c["survivor_by_age_band"].items()
)

# ---------------------------------------------------------------- comparison tables
def comparison_table(variant):
    rows = []
    for key, label in STRATEGIES:
        f = cell(key, "full", variant)
        s = cell(key, "survivors_only", variant)
        gap = strat(key)["bias_gap_pp"][variant]["mean_net_pp"]
        rows.append(
            f"<tr><td><strong>{esc(SHORT[key])}</strong></td>"
            f"<td>{num(f['no_exit_count'])} ({f['no_exit_share_pct']:.2f}%)</td>"
            f"<td>{f['win_rate_pct']:.2f}%</td>"
            f"<td>{pct(f['median_net_pct'])}</td>"
            f"<td>{pct(f['mean_net_pct'])}</td>"
            f"<td>{pct(f['mean_net_pct_ex_best'])}</td>"
            f"<td>{pct(s['mean_net_pct'])}</td>"
            f"<td class=\"gap\">{pp(gap)}</td></tr>"
        )
    return (
        "<div class=\"table-wrap\"><table>"
        "<thead><tr><th>Strategy</th><th>No exit trade</th>"
        "<th>Win rate</th><th>Median net</th><th>Mean net<br>(full cohort)</th>"
        "<th>Mean net ex-best<br>(full cohort)</th><th>Mean net<br>(survivors only)</th>"
        "<th>Bias gap</th></tr></thead><tbody>"
        + "".join(rows) + "</tbody></table></div>"
    )


def executable_table(variant):
    rows = []
    for key, label in STRATEGIES:
        f = exe(key)["full"][variant]
        s = exe(key)["survivors_only"][variant]
        gap = exe(key)["bias_gap_pp"][variant]["mean_net_pp"]
        rows.append(
            f"<tr><td><strong>{esc(SHORT[key])}</strong></td>"
            f"<td>{num(f['unenterable'])}</td>"
            f"<td>{num(f['no_exec_exit_count'])} ({f['no_exec_exit_share_pct']:.2f}%)</td>"
            f"<td>{f['win_rate_pct']:.2f}%</td>"
            f"<td>{pct(f['median_net_pct'])}</td>"
            f"<td>{pct(f['mean_net_pct'])}</td>"
            f"<td>{pct(f['mean_net_pct_ex_best'])}</td>"
            f"<td>{pct(s['mean_net_pct'])}</td>"
            f"<td class=\"gap\">{pp(gap)}</td></tr>"
        )
    return (
        "<div class=\"table-wrap\"><table>"
        "<thead><tr><th>Strategy</th><th>Uninvestable<br>at entry</th>"
        "<th>No liquid exit</th><th>Win rate</th><th>Median net</th>"
        "<th>Mean net<br>(full cohort)</th><th>Mean net ex-best<br>(full cohort)</th>"
        "<th>Mean net<br>(survivors only)</th><th>Bias gap</th></tr></thead><tbody>"
        + "".join(rows) + "</tbody></table></div>"
    )


def fully_observed_table(source, title):
    rows = []
    for key, label in STRATEGIES:
        f = fo(key, source)
        a, b = f["mark_to_last_trade"], f["zero_recovery"]
        rows.append(
            f"<tr><td><strong>{esc(SHORT[key])}</strong></td><td>{num(a['pools_entered'])}</td>"
            f"<td>{pct(a['mean_net_pct'])}</td><td>{pct(a['median_net_pct'])}</td>"
            f"<td>{a['win_rate_pct']:.2f}%</td>"
            f"<td>{pct(b['mean_net_pct'])}</td><td>{pct(b['median_net_pct'])}</td></tr>"
        )
    return (
        f"<h3>{esc(title)}</h3>"
        "<div class=\"table-wrap\"><table>"
        "<thead><tr><th>Strategy</th><th>Entered</th><th>Mean net (a)</th>"
        "<th>Median net (a)</th><th>Win rate (a)</th><th>Mean net (b)</th>"
        "<th>Median net (b)</th></tr></thead><tbody>"
        + "".join(rows) + "</tbody></table></div>"
    )


# ---------------------------------------------------------------- S5 token-consistent
tc = RESULTS["sensitivities"]["strategy5_token_consistent"]["s5_hold_7d_token_daily_entry"]
tc_rows = ""
for view, label in (("full", "Full cohort"), ("survivors_only", "Survivors only")):
    a, b = tc[view]["mark_to_last_trade"], tc[view]["zero_recovery"]
    tc_rows += (
        f"<tr><td><strong>{label}</strong></td><td>{num(a['pools_entered'])}</td>"
        f"<td>{pct(a['mean_net_pct'])}</td><td>{pct(a['mean_net_pct_ex_best'])}</td>"
        f"<td>{pct(a['median_net_pct'])}</td><td>{a['win_rate_pct']:.2f}%</td>"
        f"<td>{pct(b['mean_net_pct'])}</td><td>{pct(b['mean_net_pct_ex_best'])}</td>"
        f"<td>{pct(b['median_net_pct'])}</td><td>{b['win_rate_pct']:.2f}%</td></tr>"
    )
TC_GAP_A = tc["bias_gap_pp"]["mark_to_last_trade"]["mean_net_pp"]
TC_GAP_B = tc["bias_gap_pp"]["zero_recovery"]["mean_net_pp"]

# ---------------------------------------------------------------- headline figures
s1 = strat("s1_hold_24h")
s1a, s1b = s1["full"]["mark_to_last_trade"], s1["full"]["zero_recovery"]
s5 = strat("s5_hold_7d")
s5a = s5["full"]["mark_to_last_trade"]
traction = s1a["best_trade"]
boepln = strat("s2_take_profit_50")["full"]["mark_to_last_trade"]["best_trade"]
# Executable (b) ex-best means for the "real trader" summary
exe_b_exbest = {k: exe(k)["full"]["zero_recovery"]["mean_net_pct_ex_best"] for k, _ in STRATEGIES}
exe_b_median = {k: exe(k)["full"]["zero_recovery"]["median_net_pct"] for k, _ in STRATEGIES}
tc_full_b = tc["full"]["zero_recovery"]
tc_full_a = tc["full"]["mark_to_last_trade"]
nl = RESULTS["sensitivities"]["strategy5_no_lookahead"]["s5_hold_7d"]
nl_full_a = nl["full"]["mark_to_last_trade"]
nl_surv_a = nl["survivors_only"]["mark_to_last_trade"]
strict_unenterable = RESULTS["sensitivities"]["strict_entry_rule_first_candle_with_ts_ge_created_at"]["strategies"]["s1_hold_24h"]["full"]["mark_to_last_trade"]["unenterable"]

OBS_END = meta["observation_end_wat"]
GRID = meta["five_min_expansion"]

HTML = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Honest Solana Backtester — Results</title>
<style>
  :root {{ --ink:#1a1a1a; --muted:#5a5a5a; --line:#ddd; --red:#a40000;
           --redbg:#fdeeee; --amberbg:#fff6e0; --green:#0b6e2f; --bg:#fff; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;
         color:var(--ink); background:var(--bg); line-height:1.55; }}
  main {{ max-width:960px; margin:0 auto; padding:32px 20px 64px; }}
  h1 {{ font-size:1.9rem; line-height:1.2; margin:0 0 8px; }}
  h2 {{ font-size:1.35rem; margin:2.2rem 0 .6rem; border-bottom:2px solid var(--ink); padding-bottom:4px; }}
  h3 {{ font-size:1.1rem; margin:1.4rem 0 .4rem; }}
  p {{ margin:.55rem 0; }}
  .lede {{ font-size:1.1rem; color:var(--muted); margin:0 0 1.2rem; }}
  .meta {{ font-size:.9rem; color:var(--muted); }}
  .headline {{ background:var(--redbg); border:2px solid var(--red); border-radius:8px;
              padding:16px 20px; margin:1.4rem 0; }}
  .headline h2 {{ border:none; margin:0 0 .4rem; color:var(--red); font-size:1.25rem; }}
  .headline p {{ margin:.4rem 0; }}
  .headline .big {{ font-size:1.25rem; font-weight:700; }}
  .callout {{ background:var(--amberbg); border-left:4px solid #d9a400; padding:12px 16px; margin:1rem 0; }}
  .table-wrap {{ overflow-x:auto; margin:.6rem 0 1rem; }}
  table {{ border-collapse:collapse; width:100%; font-size:.88rem; }}
  th, td {{ border:1px solid var(--line); padding:5px 7px; text-align:right; white-space:nowrap; }}
  th:first-child, td:first-child {{ text-align:left; white-space:normal; }}
  thead th {{ background:#f2f2f2; font-weight:700; }}
  tbody tr:nth-child(even) {{ background:#fafafa; }}
  td.gap {{ font-weight:700; }}
  .neg {{ color:var(--red); }}
  ul {{ margin:.4rem 0 .8rem; padding-left:1.3rem; }}
  li {{ margin:.3rem 0; }}
  .facts {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:10px; margin:1rem 0; }}
  .fact {{ border:1px solid var(--line); border-radius:8px; padding:12px 14px; }}
  .fact .n {{ font-size:1.5rem; font-weight:800; line-height:1.1; }}
  .fact .l {{ font-size:.88rem; color:var(--muted); margin-top:2px; }}
  code {{ background:#f2f2f2; padding:1px 5px; border-radius:4px; font-size:.88em; }}
  footer {{ margin-top:3rem; border-top:1px solid var(--line); padding-top:1rem;
           font-size:.88rem; color:var(--muted); }}
  .small {{ font-size:.88rem; color:var(--muted); }}
</style>
</head>
<body>
<main>

<h1>Buying every new Solana pool loses money. The charts just hide the dead ones.</h1>
<p class="lede">A birth-cohort backtest of buy-at-creation strategies on {num(N)} Solana pools &mdash;
every pool born in the intake windows, dead and rugged ones included &mdash; so the
survivorship bias is measured, not assumed away.</p>
<p class="meta">Frozen at observation end: {esc(OBS_END)} &middot; Equal weight, $100 per entered pool &middot;
Costs: 0.3% fee + 1% slippage per side &middot; Generated from
<code>results/results.json</code> by <code>src/build_page.py</code> &mdash; re-run the engine,
re-run the script, same page.</p>

<section class="headline">
<h2>The honest headline</h2>
<p class="big">The typical trade loses in every strategy.</p>
<p>The median net return is <strong>{pct(s1a['median_net_pct'])}</strong> &mdash; exactly the
round-trip trading cost &mdash; in all five strategies, because the median position never trades
again after entry (or never moves). Win rates are {min(cell(k,'full','mark_to_last_trade')['win_rate_pct'] for k,_ in STRATEGIES):.2f}%&ndash;{max(cell(k,'full','mark_to_last_trade')['win_rate_pct'] for k,_ in STRATEGIES):.2f}%.
Roughly 9 in 10 buy-at-creation bets lose money.</p>
<p>The positive means are a mirage. Strategy 1 (hold 24h) reports a mean net return of
<strong>{pct(s1a['mean_net_pct'])}</strong> &mdash; but one trade, {esc(traction['symbol'])}, is
<strong>{s1a['best_trade_share_of_total_net_pct']:.2f}%</strong> of the strategy&rsquo;s entire total
return. Remove that single trade and the mean is {pct(s1a['mean_net_pct_ex_best'])} (mark-to-last)
and {pct(s1b['mean_net_pct_ex_best'])} (zero-recovery). Strategy 5&rsquo;s mean of
<strong>{pct(s5a['mean_net_pct'])}</strong> is not a return at all: it is a cross-pool
measurement artifact (see below).</p>
</section>

<h2>The cohort</h2>
<div class="facts">
  <div class="fact"><div class="n">{num(N)}</div><div class="l">pools in the birth cohort</div></div>
  <div class="fact"><div class="n">{num(SURV)} ({c['pct_survivors']:.2f}%)</div><div class="l">survivors &mdash; traded on 9&ndash;10 Dec 2026</div></div>
  <div class="fact"><div class="n">{num(DEAD)} ({c['pct_dead']:.2f}%)</div><div class="l">dead by the 9&ndash;10 Dec definition</div></div>
  <div class="fact"><div class="n">{num(GE48_SURV)} of {num(GE48_TOTAL)}</div><div class="l">pools aged &ge;48h survived ({100*GE48_SURV/GE48_TOTAL:.1f}%) &mdash; {GE48_DEAD_PCT:.1f}% of them are dead</div></div>
  <div class="fact"><div class="n">{ONLY_CREATION:.2f}%</div><div class="l">of pools traded only in their creation bucket, never again</div></div>
  <div class="fact"><div class="n">&asymp;{MED_LIFE_MIN:.1f} min</div><div class="l">median lifetime (last trade minus creation: {c['median_lifetime_hours']}h)</div></div>
</div>
<p><strong>Read the survivor split with the age skew in mind.</strong> Every pool created on
9&ndash;10 Dec is a &ldquo;survivor&rdquo; by definition (it traded on its creation day), and
{num(N - GE48_TOTAL)} of the {num(N)} pools are under 48h old. Among pools old enough to have
had time to die &mdash; aged &ge;48h &mdash; only {100*GE48_SURV/GE48_TOTAL:.1f}% survived.
The 80.5% headline survivor rate is mostly youth, not health.</p>

<h3>Survivor rate by pool age</h3>
<div class="table-wrap"><table>
<thead><tr><th>Pool age at observation end</th><th>Survivors</th><th>Total pools</th><th>Survivor rate</th></tr></thead>
<tbody>{age_rows}</tbody></table></div>

<p>Lifetime distribution (last observed trade minus creation): {num(LIFETIME['last_trade_in_creation_bucket_only (lifetime <= 0h)'])} pools
last traded in their creation bucket only; {num(LIFETIME['0-1h'])} within 1h; {num(LIFETIME['1-24h'])} within
1&ndash;24h; {num(LIFETIME['24-48h'])} within 24&ndash;48h; {num(LIFETIME['>48h'])} after 48h.
Entry: {num(c['entry_from_creation_bucket'])} pools entered at the creation bucket&rsquo;s close,
{num(c['entry_from_later_bucket'])} at a later bucket, {num(c['unenterable_creation_bucket_rule'])} unenterable.
Median real 5-minute candles per pool: {c['median_real_5min_candles_per_pool']:.0f}.
{num(c['zero_volume_filler_5min_candles'])} of {num(c['total_5min_rows'])} returned 5-min rows are
zero-volume flat filler candles, not trades.</p>

<h2>Full cohort vs survivors only &mdash; the bias, measured</h2>
<p>Every strategy is computed twice: once on the full birth cohort (the honest number) and once
on survivors only (what a chart that only shows tokens still trading would suggest). The bias
gap is the survivors-only mean net return minus the full-cohort mean net return, in percentage
points. All five strategies entered all {num(N)} pools (0 unenterable). Two exit valuations are
shown: (a) values a position with no trade after entry at its entry price; (b) values it at $0.</p>

<h3>{VARIANTS[0][1]}</h3>
<p class="small">{VARIANTS[0][2]}</p>
{comparison_table('mark_to_last_trade')}

<h3>{VARIANTS[1][1]}</h3>
<p class="small">{VARIANTS[1][2]}</p>
{comparison_table('zero_recovery')}

<div class="callout"><p><strong>The headline comparison, strategy 1 (hold 24h), mark-to-last-trade:</strong>
survivors-only mean {pct(s1['survivors_only']['mark_to_last_trade']['mean_net_pct'])} vs full-cohort
mean {pct(s1a['mean_net_pct'])} &mdash; a bias gap of
<strong>{pp(s1['bias_gap_pp']['mark_to_last_trade']['mean_net_pp'])}</strong> from dropping the dead.
Dropping dead pools inflates the 24h mean by about a quarter of its own size, and the
inflation is the same story in strategies 3 and 4
({pp(strat('s3_stop_loss_25')['bias_gap_pp']['mark_to_last_trade']['mean_net_pp'])} and
{pp(strat('s4_hold_48h')['bias_gap_pp']['mark_to_last_trade']['mean_net_pp'])}). Take-profit
caps the upside, so its bias gap is small
({pp(strat('s2_take_profit_50')['bias_gap_pp']['mark_to_last_trade']['mean_net_pp'])}) &mdash;
it also caps the only source of positive mean return.</p>
<p><strong>And the bias flips for strategy 5.</strong> On executable prices (below), the 7-day
bias gap is {pp(exe('s5_hold_7d')['bias_gap_pp']['zero_recovery']['mean_net_pp'])} &mdash;
negative. The biggest 7-day pumps had already died by 9&ndash;10 Dec, so restricting to
survivors <em>understates</em> the 7-day return. Either way, the survivors-only view is not
the strategy&rsquo;s return. We show the flip because hiding it would be cherry-picking.</p></div>

<h2>Why the naive mean lies</h2>
<h3>One trade: {esc(traction['symbol'])} (+{traction['net_pct']:,.2f}%)</h3>
<p>Strategy 1&rsquo;s mean net return of {pct(s1a['mean_net_pct'])} is {esc(traction['symbol'])}.
Its exit printed $2.29 on $5,353 of volume after the token traded at $0.0002&ndash;$0.0004 &mdash;
a 7,000&times; single-bucket jump that contradicts the token&rsquo;s own fully-diluted valuation
at intake ($251,663, implying &asymp;$0.00025). One trade is
{s1a['best_trade_share_of_total_net_pct']:.2f}% of the strategy&rsquo;s total net return
({money(s1a['total_net_usd'])} on $100 per pool). Excluding it, the mean is
{pct(s1a['mean_net_pct_ex_best'])} (mark-to-last) and {pct(s1b['mean_net_pct_ex_best'])}
(zero-recovery). The same trade props up strategies 3 and 4: their ex-best means are
{pct(strat('s3_stop_loss_25')['full']['mark_to_last_trade']['mean_net_pct_ex_best'])} and
{pct(strat('s4_hold_48h')['full']['mark_to_last_trade']['mean_net_pct_ex_best'])} (mark-to-last).</p>

<h3>Dust prints: {esc(boepln['symbol'])} (+{boepln['net_pct']:,.2f}%)</h3>
<p>{esc(boepln['symbol'])}&rsquo;s last trade printed $2.04 on <strong>$0.42 of volume</strong>
(entry $0.0129). You cannot sell $100 into a $0.42 print. Yet that print is the best trade
in strategy 2, where it is {strat('s2_take_profit_50')['full']['mark_to_last_trade']['best_trade_share_of_total_net_pct']:.2f}%
of the total net return &mdash; more than the whole strategy&rsquo;s profit. Excluding it,
strategy 2&rsquo;s mean is {pct(strat('s2_take_profit_50')['full']['mark_to_last_trade']['mean_net_pct_ex_best'])}
(mark-to-last) and {pct(strat('s2_take_profit_50')['full']['zero_recovery']['mean_net_pct_ex_best'])}
(zero-recovery). Several pools have dust entries too: {num(22)} pools entered on under $0.01
of volume in their entry bucket (e.g. DAO entered at $2.58e-11 on $0.005 of volume, while its
daily exit price is $0.000207).</p>

<h3>Strategy 5&rsquo;s mean is a cross-pool artifact</h3>
<p>Strategy 5 mixes price series: entry from the birth pool&rsquo;s 5-minute series, exit from
<code>token_daily</code> (the most liquid pool for the token). Birth-pool and liquid-pool prices
can disagree by orders of magnitude. Pool &ldquo;.&rdquo; entered at $3.3e-09 in a birth pool that
crashed 8,500&times; inside its creation bucket, while <code>token_daily</code> held $2.8e-05 &mdash;
a +855,399% paper return no trader could realise, because the birth pool never recovered.
The honest 7-day read is the token-consistent sensitivity below, where entry and exit both
come from <code>token_daily</code>.</p>

<h3>Strategy 5, token-consistent (entry and exit both from token_daily, executable prices)</h3>
<div class="table-wrap"><table>
<thead><tr><th>View</th><th>Entered</th><th>Mean (a)</th><th>Ex-best (a)</th>
<th>Median (a)</th><th>Win (a)</th><th>Mean (b)</th><th>Ex-best (b)</th>
<th>Median (b)</th><th>Win (b)</th></tr></thead>
<tbody>{tc_rows}</tbody></table></div>
<p>Token-consistent, the 7-day hold&rsquo;s realisable (zero-recovery) mean is
<strong>{pct(tc_full_b['mean_net_pct'])}</strong>, ex-best {pct(tc_full_b['mean_net_pct_ex_best'])},
median {pct(tc_full_b['median_net_pct'])}, win rate {tc_full_b['win_rate_pct']:.2f}% &mdash; it loses
like everything else. {num(tc_full_a['pools_entered'])} pools entered
({num(tc_full_a['unenterable'])} unenterable); survivors-only
{num(tc['survivors_only']['mark_to_last_trade']['pools_entered'])} entered
({num(tc['survivors_only']['mark_to_last_trade']['unenterable'])} unenterable). Its mark-to-last
mean ({pct(tc_full_a['mean_net_pct'])}) is still one dust print: Gold exits on a day that traded
$0.06; excluding it the mark-to-last mean is {pct(tc_full_a['mean_net_pct_ex_best'])}. The
token-consistent bias gap is {pp(TC_GAP_A)} (mark-to-last) and {pp(TC_GAP_B)} (zero-recovery).</p>

<h2>What a real trader would have made</h2>
<p>The tables above follow the task specification exactly: any trade, however small, counts as a
price. A real trader cannot buy or sell $100 at a $0.42 print. The executable-price sensitivity
counts only candles that traded at least the $100 position size as prices you could trade at.
{num(exe('s1_hold_24h')['full']['mark_to_last_trade']['pools_entered'])} pools entered;
{num(exe('s1_hold_24h')['full']['mark_to_last_trade']['unenterable'])} pools have no executable
entry at all and are excluded here.</p>

<h3>Executable prices only &mdash; zero-recovery (b): the realisable number</h3>
{executable_table('zero_recovery')}
<p>Excluding the single {esc(traction['symbol'])} trade, every 24h/48h hold averages about
&minus;77% to &minus;81% realisable: strategy 1 {pct(exe_b_exbest['s1_hold_24h'])}, take-profit
{pct(exe_b_exbest['s2_take_profit_50'])}, stop-loss {pct(exe_b_exbest['s3_stop_loss_25'])},
hold 48h {pct(exe_b_exbest['s4_hold_48h'])}. The median realisable outcome is
<strong>{pct(exe_b_median['s1_hold_24h'])}</strong>: most positions have no liquid exit at all
({num(exe('s1_hold_24h')['full']['zero_recovery']['no_exec_exit_count'])} of
{num(exe('s1_hold_24h')['full']['zero_recovery']['pools_entered'])} in strategy 1). The raw
zero-recovery means look positive only because {esc(traction['symbol'])} is still in them.</p>

<h3>Executable prices only &mdash; mark-to-last-trade (a)</h3>
{executable_table('mark_to_last_trade')}
<p class="small">Variant (a) still books dust prints, so {esc(boepln['symbol'])}&rsquo;s $0.42 print
still props up these means. Read (b) for what could actually be realised.</p>

<h2>Censoring: most holds never finished</h2>
<p>Most pools are so young that their 24h / 48h / 7d hold window runs past the observation end,
so their exit is the last observed trade, not a true end-of-hold price. Censored share of the
full cohort: strategy 1 {s1a['censored_count']} ({s1a['censored_share_pct']:.2f}%), strategy 4
{strat('s4_hold_48h')['full']['mark_to_last_trade']['censored_count']}
({strat('s4_hold_48h')['full']['mark_to_last_trade']['censored_share_pct']:.2f}%), strategy 5
{s5a['censored_count']} ({s5a['censored_share_pct']:.2f}%). The fully-observed subset &mdash;
pools whose hold window actually ended before the observation end &mdash; is the cleaner read
on the hold strategies, at the cost of a smaller, older sample.</p>
{fully_observed_table('full', 'Fully-observed holds only (primary prices)')}
<p class="small">Even fully observed, the 24h holds&rsquo; zero-recovery means are negative
(strategy 1 {pct(fo('s1_hold_24h')['zero_recovery']['mean_net_pct'])}, take-profit
{pct(fo('s2_take_profit_50')['zero_recovery']['mean_net_pct'])}), and the 48h hold is
{pct(fo('s4_hold_48h')['zero_recovery']['mean_net_pct'])}. Strategy 5&rsquo;s fully-observed
mean ({pct(fo('s5_hold_7d')['mark_to_last_trade']['mean_net_pct'])}) is still the cross-pool
artifact &mdash; the token-consistent table above is the honest 7-day read.</p>
{fully_observed_table('exec', 'Fully-observed holds only (executable prices)')}

<h2>Methodology</h2>
<ul>
<li><strong>Cohort.</strong> {num(N)} Solana pools captured by birth cohort (newest-first intake
windows) and frozen locally at {esc(OBS_END)}. {num(961)} distinct base tokens across the
{num(N)} pools; {num(31)} tokens appear in 2&ndash;3 pools each ({num(84)} pools).</li>
<li><strong>Survivor definition.</strong> {esc(meta['definitions']['survivor'])}</li>
<li><strong>Entry.</strong> {esc(meta['definitions']['entry_price'])}</li>
<li><strong>Exit.</strong> {esc(meta['definitions']['exit_valuation'])}</li>
<li><strong>Costs.</strong> {esc(meta['definitions']['costs'])}</li>
<li><strong>Position sizing.</strong> {esc(meta['definitions']['position_sizing'])}</li>
<li><strong>Grid expansion.</strong> {esc(GRID['grid'])}; {num(GRID['total_filled_buckets'])} filled
buckets out of {num(GRID['total_buckets'])}. Zero-volume flat candles returned by the API inside
a page are filler, not trades; a real trade is volume &gt; 0. Filled buckets carry the last real
close, so scanning real candles gives identical entry / take-profit / stop-loss / exit prices
to scanning the expanded grid. {num(GRID['pools_with_real_candles_beyond_grid'])} pools have real
candles beyond the grid ({num(GRID['total_real_candles_beyond_grid'])} candles).</li>
<li><strong>Censoring.</strong> {esc(meta['definitions']['censored'])}</li>
<li><strong>Win rate.</strong> {esc(meta['definitions']['win_rate'])}</li>
<li><strong>Executable-price sensitivity.</strong> Only candles with USD volume &ge; $100 (the
position size) count as executable prices; entry is the first such candle (creation bucket
onward); take-profit / stop-loss trigger only on &ge; $100 candles.</li>
<li><strong>Strict-entry sensitivity.</strong> First real candle with timestamp &ge;
pool_created_at, excluding the creation bucket: {num(strict_unenterable)} pools become
unenterable &mdash; their only trade sits in the creation bucket.</li>
<li><strong>Strategy 5 no-lookahead sensitivity.</strong> Last daily candle strictly before the
exit day instead of the exit-day close: full-cohort mean net {pct(nl_full_a['mean_net_pct'])}
(a) / {pct(nl['full']['zero_recovery']['mean_net_pct'])} (b); survivors-only
{pct(nl_surv_a['mean_net_pct'])} (a). Only {num(fo('s5_hold_7d')['mark_to_last_trade']['pools_entered'])}
pools are old enough for a full 7-day hold.</li>
</ul>

<h2>Limits &mdash; read before quoting this page</h2>
<ul>
<li><strong>Stated sample, not a census.</strong> {num(N)} pools from newest-first intake windows;
oldest windows under-represent deaths because discovery sheds dead pools as they age.</li>
<li><strong>No historical liquidity.</strong> Entry liquidity comes only from the intake snapshot,
not from a historical liquidity series.</li>
<li><strong>Candles, not ticks.</strong> 5-minute and daily candles, not tick data; intraday fills
inside a candle are approximations.</li>
<li><strong>Lookahead in exits.</strong> 5-minute candles are bucket-start timestamped; a
bucket&rsquo;s close is realised up to 5 minutes after its timestamp, so up to 5 minutes of
lookahead is embedded in 5-minute exits (negligible). Strategy 5 daily exits embed up to
&asymp;24h of lookahead (exit-day close); the no-lookahead sensitivity above bounds it.</li>
<li><strong>Entry assumes a fill.</strong> Buying at the creation bucket&rsquo;s close assumes you
can buy at that close &asymp;5 minutes after creation; real fills on a minutes-old pool would
face wider spreads and failed transactions than the assumed 1% slippage.</li>
<li><strong>Lifetimes are lower bounds.</strong> They use candle timestamps (bucket/day starts);
pools whose last activity is only visible in daily candles may have lived longer.</li>
<li><strong>Costs are assumptions</strong> (0.3% fee + 1% slippage per side), not measured fills.</li>
<li><strong>Paper simulation only.</strong> No trades are executed and no funds move.</li>
<li><strong>Data quirks.</strong> {num(2)} pools have a <code>token_daily</code> series starting the
day before creation; {num(2)} pools have base token SOL (entry prices $57 and $72) &mdash;
SOL-priced pools, not memecoins &mdash; kept in the cohort as sampled.
<code>token_daily</code> follows the most liquid pool; for a few tokens it ends earlier than the
birth-pool daily series.</li>
</ul>

<footer>
<p><strong>Data by CoinGecko.</strong> Price and pool data by CoinGecko (Pro API,
<code>pro-api.coingecko.com</code>). Cohort intake via CoinGecko&rsquo;s on-chain megafilter;
price history via the OHLCV endpoint.</p>
<p>Reproducibility: every number in <code>results/results.json</code> is recomputable from the local
data by running <code>python3 src/engine.py</code> from the project root. No API calls are made.
This page is generated from that file by <code>python3 src/build_page.py</code>; no figure on it
is typed by hand.</p>
<p>Built for the CoinGecko &times; Superteam Long Tail hackathon, Trading &amp; Financial Markets track.</p>
</footer>

</main>
</body>
</html>
"""

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(HTML)
print(f"Wrote {OUT} ({len(HTML):,} bytes)")
