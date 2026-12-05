# XauPulse — XAU (Gold) trading toolkit for MetaTrader 5

A data-backed toolkit for trading XAUUSD on the **M10 timeframe**, built from a
one-month study of COMEX gold futures (GC=F) price action, **5 Nov – 4 Dec 2026**.

| Component | What it does |
|---|---|
| `analyzer/backtest.py` | M10 backtester: 4 entry modes, ATR-scaled TP/SL, session & news filters, 5-min exit resolution, parameter sweep |
| `analyzer/characterize.py` | Market characterization: volatility, sessions, streaks, RSI-extreme conditionals |
| `analyzer/presets.py` | Reproducible evaluation of the two shipped presets + trade-list export |
| `analyzer/test_engine.py` | Regression test of the exit engine against random-walk theory |
| `mt5/Experts/XauPulseEA.mq5` | The EA — mirrors the backtest logic exactly |
| `mt5/Indicators/XauPulsePanel.mq5` | On-chart panel: trend, RSI, ATR, session & news status |
| `downloader/` | Data pipeline (Yahoo Finance GC=F and MT5 terminal export) |
| `.github/workflows/update-data.yml` | Daily automatic data refresh (commits new CSV back to the repo) |
| `data/` | GC=F futures: `gcf_m5.csv`, `gcf_m10.csv`, `gcf_m15.csv` (UTC) |

## The two presets

Derived from a train/test split (train 5–19 Nov, test 20 Nov – 4 Dec 2026),
both beating the random-entry baseline measured at the same TP/SL ratio:

| | **PRECISION** | **EDGE** | Random baseline |
|---|---|---|---|
| Timeframe | M10 | M15 | M10 |
| Session (UTC) | London 08–13 | 07–21 | same |
| Entry | RSI(14) < 45 pullback with trend | same | coin flip |
| TP / SL | 0.3 × ATR / 2.0 × ATR | same | same |
| Full-month win rate | **91.3%** (n=23) | **90.0%** (n=30) | 86.1% / 84.7% |
| Full-month profit factor | **2.15** | 1.18 | 0.93 / 0.82 |
| Net (1 lot, $100/oz) | +$2,431 | +$1,294 | −$ |
| Test window (out-of-sample) | 87.5% win, PF 1.59 | 90.5% win, PF 1.17 | — |

> **Read this before trading:** win rates near 90% are only possible with a
> tight TP and a wide SL (0.3 : 2.0 ATR ≈ 1 : 6.7 payoff). That means one loss
> costs ~6.7 wins. The *edge* here is not the win rate (a coin flip achieves
> ~86% at this ratio) — it is the profit factor vs. the random baseline
> (2.15 vs 0.93 in the London session). A sustained **95% win rate is not
> achievable**: it requires a ~1:19 payoff, which is net-negative after spread.
> See [docs/STRATEGY.md](docs/STRATEGY.md) for the math and risk rules.
> Past performance on one month of data does not guarantee future results.

## Quick start (backtest)

```bash
# requirements: Python 3.9+ (stdlib only)
python analyzer/backtest.py data/gcf_m10.csv --m5 data/gcf_m5.csv --m15 data/gcf_m15.csv
python analyzer/presets.py          # preset evaluation + trade lists
python analyzer/test_engine.py      # engine sanity check
```

## Quick start (MT5)

1. Copy `mt5/Experts/XauPulseEA.mq5` to `<MT5 data folder>/MQL5/Experts/` and
   `mt5/Indicators/XauPulsePanel.mq5` to `MQL5/Indicators/`.
2. In MetaEditor, compile both (F7).
3. Attach the EA to an **XAUUSD M10 chart** (PRECISION preset) or **M15 chart**
   (EDGE preset) and enable algorithmic trading.
4. Set `InpServerUtcOffsetHours` so that session hours are interpreted in UTC
   (most brokers: server = UTC+2/+3 in winter/summer). The panel indicator
   shows the live UTC session status so you can verify the offset.

Defaults ship as the PRECISION preset. Inputs (`RsiBuy`, `TpMult`, `SlMult`,
`SessionStartUtc`, …) are all exposed — see `docs/STRATEGY.md` for what was
actually tested. Use it on a demo account first.

## Data notes

- **Source:** COMEX gold futures (GC=F) via Yahoo Finance — the global
  price-discovery venue for gold. Retail XAUUSD spot tracks it closely
  (basis typically $1–30), so the findings transfer to XAUUSD; run the MT5
  downloader to validate against your own broker's feed.
- A spot XAUUSD M10 dataset (histdata.com) was evaluated and **rejected**:
  returns correlated at −0.03 with the futures tape and daily moves
  contradicted it. Details in `reports/characterization.md` §9.
- November 2026 was a violent trend month (−7.1%, M10 ATR ≈ $8). Results are
  descriptive of this regime; regimes change.

## License

MIT — see [LICENSE](LICENSE).

## Disclaimer

Educational software. Not financial advice. Gold trading involves substantial
risk of loss. Backtests contain assumptions (spread, intrabar fill order,
5-min exit resolution) that live trading may violate.
