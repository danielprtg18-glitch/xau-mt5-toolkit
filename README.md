# XauPulse — XAU (Gold) trading toolkit for MetaTrader 5

A data-backed toolkit for trading XAUUSD on the **M10 timeframe**, built from a
one-month study of COMEX gold futures (GC=F) price action, **5 Nov – 4 Dec 2026**,
and validated against a **20-year broker spot feed (2004-06 .. 2026-01)** from Kaggle.

| Component | What it does |
|---|---|
| `analyzer/backtest.py` | M10 backtester: 4 entry modes, ATR-scaled TP/SL, session & news filters, 5-min exit resolution, parameter sweep |
| `analyzer/characterize.py` | Market characterization: volatility, sessions, streaks, RSI-extreme conditionals |
| `analyzer/presets.py` | Reproducible evaluation of the two shipped presets + trade-list export |
| `analyzer/longterm.py` | 20-year validation on the Kaggle spot feed (yearly breakdown + random baselines) |
| `analyzer/payoff_curve.py` | Diagnostic TP/SL-ratio sweep over the 20-year window |
| `analyzer/test_engine.py` | Regression test of the exit engine against random-walk theory |
| `mt5/Experts/XauPulseEA.mq5` | The EA — mirrors the backtest logic exactly |
| `mt5/Indicators/XauPulsePanel.mq5` | On-chart panel: trend, RSI, ATR, session & news status |
| `downloader/` | Data pipeline (Yahoo Finance GC=F, MT5 export, Kaggle 20y spot conversion) |
| `.github/workflows/update-data.yml` | Daily automatic data refresh (commits new CSV back to the repo) |
| `data/` | GC=F futures: `gcf_m5/m10/m15.csv` (UTC); Kaggle spot: `xauusd_m5/m10/m15_20y.csv.gz` |

## The two presets

Both presets were selected on the Nov-Dec 2026 study window with the corrected
engine (the first release used a buggy M30-EMA that double-counted one close per
bucket — see git history for the fix):

| | **PRECISION** | **EDGE** | Random baseline |
|---|---|---|---|
| Timeframe | M10 | M10 | M10 |
| Session (UTC) | London 08–13 | Overlap 13–17 | same |
| Entry | RSI(14) < 45 pullback with trend | RSI(14) < 45 fade, with trend | coin flip |
| TP / SL | 0.3 × ATR / 2.5 × ATR | 0.3 × ATR / 2.0 × ATR | same |
| Full-month win rate | **91.3%** (n=23) | **89.7%** (n=39) | 86.1% |
| Full-month profit factor | **1.46** | **1.38** | 0.93 |
| Test window (out-of-sample) | 93.3% win, PF 2.48 | 81.0% win, PF 0.72 | — |

> **Read this before trading — the 20-year validation is decisive.** The same
> configs run over the Kaggle broker spot feed (2004-06 .. 2026-01, ~9k–22k
> trades each) produce profit factors of **0.69–0.80** and are **net-negative
> every year** (the one exception, 2025, is +$0.3–0.9k on a ~$10k max drawdown).
> They do not beat the random-entry baseline (PF 0.65–0.73) by a meaningful
> margin. The impressive one-month numbers above are what ~n=25 sample noise
> looks like — this is why the study window alone must never be traded.
> See `reports/longterm.md` for the full tables.
>
> A sustained **95% win rate is not achievable**: it requires a ~1:19 payoff,
> which is net-negative after spread (see `docs/STRATEGY.md` §4). The toolkit
> optimizes profit factor first; win rate is a by-product of the payoff ratio,
> not a goal. Treat this repo as a research rig, not a money printer.

## Quick start (backtest)

```bash
# requirements: Python 3.9+ (stdlib only)
python analyzer/backtest.py data/gcf_m10.csv --m5 data/gcf_m5.csv --m15 data/gcf_m15.csv
python analyzer/presets.py          # preset evaluation + trade lists
python analyzer/test_engine.py      # engine sanity check
python analyzer/longterm.py         # 20-year validation (needs data/xauusd_m10_20y.csv.gz)
python analyzer/payoff_curve.py     # TP/SL-ratio diagnostic over 20 years
```

## Quick start (MT5)

1. Copy `mt5/Experts/XauPulseEA.mq5` to `<MT5 data folder>/MQL5/Experts/` and
   `mt5/Indicators/XauPulsePanel.mq5` to `MQL5/Indicators/`.
2. In MetaEditor, compile both (F7).
3. Attach the EA to an **XAUUSD M10 chart** and enable algorithmic trading.
4. Set `InpServerUtcOffsetHours` so that session hours are interpreted in UTC
   (most brokers: server = UTC+2/+3 in winter/summer). The panel indicator
   shows the live UTC session status so you can verify the offset.

Defaults ship as the PRECISION preset. Inputs (`RsiBuy`, `TpMult`, `SlMult`,
`SessionStartUtc`, …) are all exposed — see `docs/STRATEGY.md` for what was
actually tested. Use it on a demo account first.

## Data notes

- **Study window source:** COMEX gold futures (GC=F) via Yahoo Finance — the
  global price-discovery venue for gold. Retail XAUUSD spot tracks it closely
  (basis typically $1–30).
- **20-year validation source:** Kaggle
  [`novandraanugrah/xauusd-gold-price-historical-data-2004-2024`](https://www.kaggle.com/datasets/novandraanugrah/xauusd-gold-price-historical-data-2004-2024) —
  a broker XAUUSD spot feed of 1.44M 5-minute bars (2004-06-11 .. 2026-01-30).
  The feed is UTC+2/+3 broker time switching on the **US** DST calendar
  (verified against NFP/CPI/FOMC release spikes); `downloader/kaggle_download.py`
  converts it to UTC and aggregates M5 → M10/M15. Known gaps: 2025-09-12 →
  2025-10-14 and 2026-01-13 → 2026-01-22 (broker outages) plus holiday
  half-days.
- A histdata.com spot M10 dataset was evaluated and **rejected** (returns
  correlated at −0.03 with the futures tape). Details in
  `reports/characterization.md` §9.
- November 2026 was a violent trend month (−7.1%, M10 ATR ≈ $8). Results are
  descriptive of that regime; the 20-year tables show what happens when the
  regime changes.

## License

MIT — see [LICENSE](LICENSE).

## Disclaimer

Educational software. Not financial advice. Gold trading involves substantial
risk of loss. Backtests contain assumptions (spread, intrabar fill order,
5-min exit resolution) that live trading may violate. The 20-year validation
shows the shipped presets have **no demonstrated edge** — do not trade them
with real money.
