# XauPulse strategy specification

## 1. Core idea

Gold mean-reverts in the London session. When the M30 trend is up, a short-term
RSI dip below the buy threshold that closes with a bullish candle is a pullback
buy; the mirror applies for shorts. The take-profit is deliberately small
(0.3 × ATR) and the stop wide (2.0 × ATR), which produces the ~90% win rate —
the system profits **often and small**, and loses rarely but larger.

The win rate by itself is meaningless (a coin flip hits TP first ~86% of the
time at a 0.3 : 2.0 ratio). The edge is that, in the London session, the
pullback filter raised the profit factor from the random baseline **0.93 to
2.15** on the study window.

## 2. Signals (identical in backtest and EA)

Trend filter (M30, built from M10 closes):
- `EMA_fast = EMA(21)` of M30 closes, `EMA_slow = EMA(55)` of M30 closes
- M30 close series = last M10 close of each :00/:30-aligned bucket; the current
  (partially formed) bucket contributes the latest M10 close. The EA reproduces
  this by updating the last completed M30-bar EMA value with the live M10 close
  (same recursion, same k = 2/(period+1)).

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
- `SL = entry − 2.0 × ATR(14)`
- No break-even move by default (`BeMult = 0`): the tested BE variants
  (0.4 × ATR) **destroyed** out-of-sample profit factor (test PF 0.17) because
  BE-stopped trades forfeited the mean-reversion that was about to happen.
- At 5-min resolution the backtest resolves same-bar TP/SL hits conservatively
  (SL first), charges $0.30 round-turn spread per trade, $100 per $1 per lot.

## 3. Presets and measured performance

Study window: **5 Nov – 4 Dec 2026** (GC=F futures). Train 5–19 Nov,
test 20 Nov – 4 Dec.

### PRECISION — M10, London 08–13 UTC

`pullback, rsi=45, tp=0.3×ATR, sl=2.0×ATR, be=0, news filter on`

| Window | n | Win % | PF | Net (1 lot) | Max DD | avg W / avg L |
|---|---|---|---|---|---|---|
| Train | 7 | 100.0 | ∞ | +$1,179 | $0 | $168 / — |
| Test | 16 | 87.5 | 1.59 | +$1,253 | $1,961 | $241 / $1,060 |
| **Full** | **23** | **91.3** | **2.15** | **+$2,431** | **$1,961** | $217 / $1,060 |

Weekday (full): Mon 100% (7), Tue 100% (2), Wed 80% (10), Fri 100% (4),
Thu 0 trades. All losing days are Wednesdays — consider `SessionDays` masking
Wednesday if that pattern persists in live observation.

Random baseline at the same ratio and window: 86.1% win, PF 0.93.

### EDGE — M15, 07–21 UTC

`pullback, rsi=45, tp=0.3×ATR, sl=2.0×ATR, be=0, news filter on`

| Window | n | Win % | PF | Net (1 lot) | Max DD |
|---|---|---|---|---|---|
| Train | 9 | 88.9 | 1.21 | +$332 | $1,606 |
| Test | 21 | 90.5 | 1.17 | +$962 | $3,934 |
| **Full** | **30** | **90.0** | **1.18** | **+$1,294** | **$3,934** |

Most consistent win rate across train/test of anything tested (88.9% → 90.5%).
Random baseline at the same ratio: 84.7% win, PF 0.82.

### What does NOT work (tested and rejected)

- **Break-even management** (0.4 × ATR): test PF collapsed to 0.17–0.42.
- **Wider sessions** (07–21 on M10): PF 0.61–0.77 — Asia and NY-afternoon
  entries are noise.
- **Other entry modes** (fade_rsi, fade_extreme, rsi_cross) at n ≥ 15 train
  thresholds: none survived out-of-sample with PF ≥ 1.
- **95% win-rate targets:** see §5 — mathematically net-negative.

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
win rate second, and the honest ceiling with this design is ~90%.

## 5. Risk management (use these live)

- Risk **≤ 1% of equity per trade** (the EA's `InpRiskPercent` sizes lots from
  the SL distance automatically).
- The backtest assumes one position at a time; do not stack.
- Expect ~$2,000 drawdown per lot on PRECISION (2 consecutive losses) and
  ~$3,900 on EDGE — size lots so that a 3-loss streak is survivable.
- The study window was one strong downtrend month. If M10 ATR leaves the
  4–12 $ band or the M30 EMA pair goes flat, the regime changed — re-run
  `analyzer/presets.py` on fresh data (the daily workflow refreshes the CSVs)
  and re-validate before trading.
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
- Single-month sample, n = 23–30 trades: statistically suggestive, not proof.
