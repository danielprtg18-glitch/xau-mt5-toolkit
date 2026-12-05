# XauPulse strategy specification

## 1. Core idea

Gold mean-reverts in the London session. When the M30 trend is up, a short-term
RSI dip below the buy threshold that closes with a bullish candle is a pullback
buy; the mirror applies for shorts. The take-profit is deliberately small
(0.3 × ATR) and the stop wide (2.0–2.5 × ATR), which produces ~90% win rates
on favorable months — the system profits **often and small**, and loses rarely
but larger.

The win rate by itself is meaningless (a coin flip hits TP first ~86% of the
time at a 0.3 : 2.0 ratio). **On the 20-year Kaggle spot feed the system has
no edge**: profit factors 0.69–0.80, net-negative every year, statistically
indistinguishable from random entries. The one-month study window (Nov-Dec
2026) that produced the presets was a favorable sample (n ≈ 23–39), not proof.
The toolkit ships the honest numbers for both windows.

## 2. Signals (identical in backtest and EA)

Trend filter (M30, built from M10 closes):
- `EMA_fast = EMA(21)` of M30 closes, `EMA_slow = EMA(55)` of M30 closes
- M30 close series = last M10 close of each :00/:30-aligned bucket; the current
  (partially formed) bucket contributes the latest M10 close. The EA reproduces
  this by updating the last completed M30-bar EMA value with the live M10 close
  (same recursion, same k = 2/(period+1)). The backtest's `m30_ema()` is the
  O(n) equivalent — each M10 close contributes to the EMA **once** (the first
  release double-counted it when the bar index was 2 mod 3; results above and
  in `reports/longterm.md` are from the corrected engine).

Entry (pullback mode) at the close of an M10 bar `i`, all conditions:
1. `EMA_fast > EMA_slow` (long) or `<` (short)
2. `RSI(14, M10 close) < 45` (long) / `> 55` (short)
3. Confirmation candle: close > open (long) / close < open (short)
4. UTC hour in session window (PRECISION: 08–13 London)
5. Not inside a scheduled news window (NFP/CPI/FOMC days)
6. `1.0 <= ATR(14) <= 100.0` (volatility band; mostly a sanity guard)
7. No position already open (one position at a time, magic-number scoped)

Exit:
- `TP = entry + 0.3 × ATR(14)` (long; mirrored for short)
- `SL = entry − 2.5 × ATR(14)` (PRECISION; 2.0 for EDGE)
- No break-even move by default (`BeMult = 0`): the tested BE variants
  (0.4 × ATR) **destroyed** out-of-sample profit factor (test PF 0.17) because
  BE-stopped trades forfeited the mean-reversion that was about to happen.
- At 5-min resolution the backtest resolves same-bar TP/SL hits conservatively
  (SL first), charges $0.30 round-turn spread per trade, $100 per $1 per lot.

## 3. Presets and measured performance

Study window: **5 Nov – 4 Dec 2026** (GC=F futures). Train 5–19 Nov,
test 20 Nov – 4 Dec. Engine: corrected M30-EMA (single count per close).

### PRECISION — M10, London 08–13 UTC

`pullback, rsi=45, tp=0.3×ATR, sl=2.5×ATR, be=0, news filter on`

| Window | n | Win % | PF | Net (1 lot) | Max DD | avg W / avg L |
|---|---|---|---|---|---|---|
| Train | 8 | 87.5 | 0.67 | −$582 | $1,760 | $168 / $1,760 |
| Test | 15 | 93.3 | 2.48 | +$2,008 | $1,358 | $240 / $1,358 |
| **Full** | **23** | **91.3** | **1.46** | **+$1,427** | **$1,760** | $216 / $1,559 |

Random baseline at the same ratio and window: 82.7% win, PF 0.67.

### EDGE — M10, overlap 13–17 UTC, fade_rsi

`fade_rsi, rsi=45, tp=0.3×ATR, sl=2.0×ATR, be=0, news filter on`

| Window | n | Win % | PF | Net (1 lot) | Max DD |
|---|---|---|---|---|---|
| Train | 18 | 100.0 | ∞ | +$4,519 | $0 |
| Test | 21 | 81.0 | 0.72 | −$1,921 | $2,873 |
| **Full** | **39** | **89.7** | **1.38** | **+$2,598** | **$2,873** |

### 20-year verdict (Kaggle broker spot feed, 2004-06 .. 2026-01)

The same family of configs over 21.6 years of broker spot data
(`reports/longterm.md`, 5-min exit resolution, no news filter):

| Config | n | Win % | PF | Net (1 lot) | Random baseline PF |
|---|---|---|---|---|---|
| pullback 08-13, tp0.3/sl2.0 | 9,644 | 79.8 | 0.69 | −$166,544 | 0.65 |
| pullback 08-13, tp0.3/sl2.5 | 9,050 | 83.6 | 0.71 | −$150,083 | 0.67 |
| pullback 08-13, tp0.4/sl2.0 | 9,002 | 76.6 | 0.74 | −$156,229 | — |
| pullback 07-21, tp0.3/sl2.0 | 22,333 | 81.3 | 0.75 | −$354,620 | 0.73 |
| fade_rsi 13-17, tp0.3/sl2.0 | 15,487 | 83.1 | 0.80 | −$225,229 | 0.73 |
| M15 pullback 07-21, tp0.3/sl2.0 | 14,478 | 81.7 | 0.74 | −$276,941 | — |

Every config is net-negative in every full year except 2025 (barely positive,
+$0.3–0.9k on ~$10k max drawdown). Profit factors sit at or just above the
random-entry baseline — **the pullback/fade edge measured on the study month
does not generalize**. The high win rates (80–84%) are the mechanical
consequence of the wide SL, not skill. This is the primary lesson of the
20-year dataset and it is applied in the repository: the presets remain
available for research, but README and reports state plainly that they have no
demonstrated edge.

### What does NOT work (tested and rejected)

- **Break-even management** (0.4 × ATR): test PF collapsed to 0.17–0.42.
- **Wider sessions** (07–21 on M10): PF 0.61–0.77 — Asia and NY-afternoon
  entries are noise.
- **Other entry modes** (fade_rsi, fade_extreme, rsi_cross) at n ≥ 15 train
  thresholds: none survived out-of-sample with PF ≥ 1.
- **95% win-rate targets:** see §4 — mathematically net-negative.

## 4. Why 95% is not the goal

Win rate, profit factor and payoff are locked together:

```
break-even win% = SL / (TP + SL)
```

At TP = 0.3, SL = 2.0 ATR the mechanical floor is already 87.0% — any system
with a wide stop *looks* accurate. To move from 90% to a sustainable 95% you
must widen the ratio to ~1 : 19. Then, with spread ~$0.30 on an ~$2.4 TP and a
~$46 SL: expected PnL = 0.95 × 2.4 − 0.05 × 46 − 0.30 ≈ **−$0.32 per trade**.
High accuracy at that ratio is a negative-expectancy lottery — one loss erases
19 wins. The toolkit therefore optimizes **expectancy first** (PF > 1) and
win rate second, and the honest ceiling with this design is ~90% win rate
*with negative expectancy* — the 20-year tables quantify exactly that.

## 5. Risk management (use these live)

- Risk **≤ 1% of equity per trade** (the EA's `InpRiskPercent` sizes lots from
  the SL distance automatically).
- The backtest assumes one position at a time; do not stack.
- Expect ~$2,000 drawdown per lot on PRECISION (2 consecutive losses) — size
  lots so that a 3-loss streak is survivable.
- If M10 ATR leaves the 4–12 $ band or the M30 EMA pair goes flat, the regime
  changed — re-run `analyzer/presets.py` on fresh data (the daily workflow
  refreshes the CSVs) and re-validate before trading.
- Verify the EA's UTC session mapping with the panel indicator (it shows the
  live UTC hour and session state).

## 6. Backtest assumptions (bias report)

- Conservative: SL resolved first on same-bar hits; full spread charged;
  no pyramiding; news windows block entries.
- Optimistic: fills at exact prices (real slippage adds cost); 5-min exit
  resolution can't see sub-5-minute wicks that would stop a trade live;
  GC=F data used as a proxy for broker XAUUSD quotes (basis risk).
- Data: Yahoo occasionally revises individual bars after the fact (one bar
  changed on NFP day); the downloader keeps first-seen values, so shipped
  CSVs are stable and the daily workflow only appends new bars.
- 20-year Kaggle feed: spot broker data (spread not directly measurable from
  the feed), UTC conversion via US-DST-schedule offsets, known gaps
  (2025-09-12 → 2025-10-14, 2026-01-13 → 2026-01-22). Early years have tiny
  M10 ATRs ($2–5), so the fixed $0.30 spread is proportionally brutal — a
  real 2004–2010 account would have paid wider relative costs still.
- Single-month sample, n = 23–39 trades: statistically suggestive, not proof —
  and disproven by the 20-year window.
