# M5 directional audit — exploratory, not a validated trading system

Data: repository data/gcf_m5.csv, COMEX gold futures, 9,735 regular M5 rows from 2026-10-22 through 2026-12-11. Chronological split 2026-11-20 UTC. No future higher-timeframe close used. Signals require contiguous neighboring bars and 12 subsequent contiguous bars for outcome measurement. UTC session 08–17. Warmup 200 closed M30 bars.

| Rule | Period | N | Direction correct 15m | 30m | 60m | Bracket PF |
|---|---|---:|---:|---:|---:|---:|
| Legacy M5 proxy | Early | 171 | 60.82% | 60.82% | 62.57% | 1.491 |
| Strict M5 | Early | 63 | 44.44% | 41.27% | 52.38% | 0.737 |
| Legacy M5 proxy | Later | 215 | 52.09% | 52.56% | 51.16% | 1.006 |
| Strict M5 | Later | 17 | 64.71% | 64.71% | 52.94% | 1.018 |

Direction means signed close move from next M5 open, before costs. Bracket test uses same 1.5 ATR TP / 1 ATR SL for both rules, 0.30 price-unit cost, stop-first on ambiguous candles, exit after 12 bars. Signals are evaluated independently; overlapping trades are possible. No commission, dynamic spread, slippage or news model. This is not a portfolio backtest. Legacy proxy differs from original M10 EA (raw stochastic, closed HTF, corrected MACD). JS EMA/ATR/RSI initialization and MACD signal smoothing may differ from MT5 built-ins (notably MT5 MACD signal SMA vs JS EMA); exact signal parity is not established. Later period is an exploratory chronological comparison, not a certified untouched validation set. No claim of improvement overall. A 20-year spot validation and native MetaEditor compile/test are pending. Do not interpret rule count as probability or use these results as a basis for live trading.

Reproduce: node analyzer/m5_direction_audit.js data/gcf_m5.csv
