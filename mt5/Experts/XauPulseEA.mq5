//+------------------------------------------------------------------+
//|                                                      XauPulseEA.mq5 |
//|      Pullback-fade EA for XAUUSD on M10/M15. Mirrors the logic of |
//|      analyzer/backtest.py (see docs/STRATEGY.md).                  |
//|                                                                   |
//|      Signal (pullback mode, evaluated at the close of each M10):  |
//|        trend  : EMA(21) > EMA(55) of M30 closes, where the        |
//|                 current M30 bucket is updated with the live M10   |
//|                 close (identical recursion to the backtest)       |
//|        entry  : RSI(14, M10) < 45 and close > open (long)         |
//|        exit   : TP = +0.3*ATR(14), SL = -2.0*ATR(14)              |
//|        filters: UTC session window, news windows, max spread      |
//|                                                                   |
//|      XauPulse Pro (MODE_CONFLUENCE): M30 trend is a hard gate,    |
//|      then six confirmations are scored (+1 each) and the entry    |
//|      fires when the score reaches InpMinScore:                    |
//|        1. RSI below InpRsiBuy and turning up (mirror for short)   |
//|        2. Stochastic %K(14,3) in the deep zone (< InpStochBuy)    |
//|        3. MACD(12,26,9) histogram with the trend                  |
//|        4. Close inside the Bollinger(20,2) value zone (below mid) |
//|        5. Candle confirmation (close > open for longs)            |
//|        6. Close vs EMA(200) of M30 closes (long-term alignment)   |
//|                                                                   |
//|      Copyright 2026 danielprtg18-glitch. MIT License.             |
//|      Educational software, not financial advice.                  |
//+------------------------------------------------------------------+
#property copyright "2026 danielprtg18-glitch"
#property version   "1.10"
#property strict

#include <Trade\Trade.mqh>

enum ENUM_ENTRY_MODE
{
   MODE_PULLBACK = 0,    // RSI extreme + candle confirmation
   MODE_FADE_RSI,        // RSI extreme, no confirmation
   MODE_FADE_EXTREME,    // big bar against the M30 trend
   MODE_RSI_CROSS,       // RSI crossing back through threshold
   MODE_CONFLUENCE       // XauPulse Pro: multi-indicator confluence
};

input group "=== XauPulse: entry ==="
input ENUM_ENTRY_MODE InpMode          = MODE_CONFLUENCE; // Entry mode
input int             InpRsiPeriod     = 14;            // RSI period (M10)
input double          InpRsiBuy         = 45.0;          // RSI threshold (short uses 100-threshold)
input double          InpFadeThreshPct  = 0.25;          // % bar return for fade_extreme
input int             InpAtrPeriod      = 14;            // ATR period (M10)
input double          InpAtrMin         = 1.0;           // ATR band low (USD)
input double          InpAtrMax         = 100.0;         // ATR band high (USD)

input group "=== XauPulse Pro: confluence ==="
input int             InpMinScore       = 4;             // Minimum confluence score (1-6)
input double          InpStochBuy       = 25.0;          // Stochastic deep zone (short uses 100-this)

input group "=== XauPulse: exits ==="
input double          InpTpMult         = 0.3;           // TP = tp_mult * ATR
input double          InpSlMult         = 2.5;           // SL = sl_mult * ATR (PRECISION preset)
input double          InpBeMult         = 0.0;           // Break-even after be_mult*ATR in favor (0 = off; tested: hurts)
input double          InpBeBuffer       = 0.30;          // BE stop distance above entry (price units)

input group "=== XauPulse: filters ==="
input int             InpSessionStartUtc = 8;            // Session start (UTC hour, inclusive)
input int             InpSessionEndUtc   = 13;           // Session end (UTC hour, exclusive)
input double          InpServerUtcOffsetHours = 0.0;     // Server = UTC + this (e.g. 2 for UTC+2)
input bool            InpUseNewsFilter   = true;         // Block entries inside news windows
// News windows in UTC, format "YYYY-MM-DD HH:MM-HH:MM" separated by ';'.
// Maintain from an economic calendar. Defaults: FOMC decision + CPI (Dec 2026).
input string          InpNewsWindows     = "2026-12-09 18:30-21:00;2026-12-10 13:00-14:30";
input double          InpMaxSpreadPoints = 50.0;         // Skip entries if spread > N points

input group "=== XauPulse: money management ==="
input bool            InpUseRiskPercent  = true;         // Size lots from SL distance
input double          InpRiskPercent     = 1.0;          // Risk % of balance per trade
input double          InpFixedLots       = 0.01;         // Lot size when InpUseRiskPercent=false
input long            InpMagic           = 20261206;     // Magic number
input int             InpDeviationPoints = 100;          // Max slippage in points

CTrade  g_trade;
int     g_hEmaFast = INVALID_HANDLE, g_hEmaSlow = INVALID_HANDLE;
int     g_hRsi = INVALID_HANDLE, g_hAtr = INVALID_HANDLE;
int     g_hEma200 = INVALID_HANDLE, g_hMacd = INVALID_HANDLE;
int     g_hStoch = INVALID_HANDLE, g_hBands = INVALID_HANDLE;
datetime g_lastBarTime = 0;
double  g_entryPx = 0.0, g_atrEntry = 0.0;
int     g_dir = 0;
int     g_lastScore = 0;
bool    g_warnedStops = false;

struct NewsWin { datetime start, end; };
NewsWin g_news[];

//+------------------------------------------------------------------+
int OnInit()
{
   g_hEmaFast = iMA(_Symbol, PERIOD_M30, 21, 0, MODE_EMA, PRICE_CLOSE);
   g_hEmaSlow = iMA(_Symbol, PERIOD_M30, 55, 0, MODE_EMA, PRICE_CLOSE);
   g_hRsi     = iRSI(_Symbol, PERIOD_M10, InpRsiPeriod, PRICE_CLOSE);
   g_hAtr     = iATR(_Symbol, PERIOD_M10, InpAtrPeriod);
   if(g_hEmaFast == INVALID_HANDLE || g_hEmaSlow == INVALID_HANDLE ||
      g_hRsi == INVALID_HANDLE || g_hAtr == INVALID_HANDLE)
   {
      Print("XauPulse: failed to create indicator handles");
      return INIT_FAILED;
   }
   if(InpMode == MODE_CONFLUENCE)
   {
      g_hEma200 = iMA(_Symbol, PERIOD_M30, 200, 0, MODE_EMA, PRICE_CLOSE);
      g_hMacd   = iMACD(_Symbol, PERIOD_M10, 12, 26, 9, PRICE_CLOSE);
      g_hStoch  = iStochastic(_Symbol, PERIOD_M10, 14, 3, 3, MODE_SMA, STO_LOWHIGH);
      g_hBands  = iBands(_Symbol, PERIOD_M10, 20, 0, 2.0, PRICE_CLOSE);
      if(g_hEma200 == INVALID_HANDLE || g_hMacd == INVALID_HANDLE ||
         g_hStoch == INVALID_HANDLE || g_hBands == INVALID_HANDLE)
      {
         Print("XauPulse: failed to create confluence indicator handles");
         return INIT_FAILED;
      }
   }
   g_trade.SetExpertMagicNumber(InpMagic);
   g_trade.SetDeviationInPoints(InpDeviationPoints);
   ParseNewsWindows();
   Print("XauPulse EA initialized. Preset: ", EnumToString(InpMode),
         " tp=", InpTpMult, " sl=", InpSlMult, " sess=",
         InpSessionStartUtc, "-", InpSessionEndUtc, " UTC");
   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(g_hEmaFast != INVALID_HANDLE) IndicatorRelease(g_hEmaFast);
   if(g_hEmaSlow != INVALID_HANDLE) IndicatorRelease(g_hEmaSlow);
   if(g_hRsi != INVALID_HANDLE)     IndicatorRelease(g_hRsi);
   if(g_hAtr != INVALID_HANDLE)     IndicatorRelease(g_hAtr);
   if(g_hEma200 != INVALID_HANDLE)  IndicatorRelease(g_hEma200);
   if(g_hMacd != INVALID_HANDLE)    IndicatorRelease(g_hMacd);
   if(g_hStoch != INVALID_HANDLE)   IndicatorRelease(g_hStoch);
   if(g_hBands != INVALID_HANDLE)   IndicatorRelease(g_hBands);
}

//+------------------------------------------------------------------+
// Parse "YYYY-MM-DD HH:MM-HH:MM;..." (UTC) into server-time windows.
void ParseNewsWindows()
{
   ArrayResize(g_news, 0);
   if(!InpUseNewsFilter)
      return;
   string parts[];
   int n = StringSplit(InpNewsWindows, ';', parts);
   for(int i = 0; i < n; i++)
   {
      string p = parts[i];
      StringTrimLeft(p);
      StringTrimRight(p);
      if(StringLen(p) < 25)
         continue;
      datetime s = StringToTime(StringSubstr(p, 0, 16));
      datetime e = StringToTime(StringSubstr(p, 17, 16));
      if(s <= 0 || e <= 0 || e <= s)
      {
         Print("XauPulse: bad news window '", p, "'");
         continue;
      }
      int offSec = (int)MathRound(InpServerUtcOffsetHours * 3600.0);
      int m = ArrayResize(g_news, ArraySize(g_news) + 1) - 1;
      g_news[m].start = s - offSec;   // UTC -> server time
      g_news[m].end   = e - offSec;
   }
}

//+------------------------------------------------------------------+
double UtcHourNow()
{
   double h = MathMod((double)TimeCurrent() / 3600.0 + InpServerUtcOffsetHours, 24.0);
   if(h < 0.0)
      h += 24.0;
   return h;
}

//+------------------------------------------------------------------+
bool InNewsWindow()
{
   datetime now = TimeCurrent();
   for(int i = 0; i < ArraySize(g_news); i++)
      if(now >= g_news[i].start && now < g_news[i].end)
         return true;
   return false;
}

//+------------------------------------------------------------------+
// M30 EMA evaluated the same way as the backtest: the last completed M30
// bar's EMA value, updated once with the just-closed M10 close -- unless
// the M30 bar that contains that M10 bar has already completed (then the
// iMA value already includes it).
double TrendEma(const int handle, const int period, const double close1)
{
   double buf[1];
   if(CopyBuffer(handle, 0, 0, 1, buf) != 1)
      return 0.0;
   double e = buf[0];
   datetime t0 = iTime(_Symbol, PERIOD_M10, 0);
   MqlDateTime t0d;
   TimeToStruct(t0, t0d);
   if(t0d.min % 30 != 0)   // current bucket still forming -> apply partial update
   {
      double k = 2.0 / (period + 1.0);
      e = close1 * k + e * (1.0 - k);
   }
   return e;
}

//+------------------------------------------------------------------+
// Mirror of entry_direction() in analyzer/backtest.py. Returns +1/-1/0.
int EntryDirection(const double rsiNow, const double rsiPrev, const double atrNow,
                   const double emaF, const double emaS, const double retPct,
                   const double o1, const double c1)
{
   if(atrNow <= 0.0 || !(InpAtrMin <= atrNow && atrNow <= InpAtrMax))
      return 0;
   double hour = UtcHourNow();
   if(!(InpSessionStartUtc <= hour && hour < InpSessionEndUtc))
      return 0;
   if(InUseNewsFilter && InNewsWindow())
      return 0;

   bool up = emaF > emaS && emaF > 0.0 && emaS > 0.0;
   bool dn = emaF < emaS && emaF > 0.0 && emaS > 0.0;
   double rb = InpRsiBuy;
   int d = 0;
   switch(InpMode)
   {
      case MODE_PULLBACK:
         if(up && rsiNow < rb && c1 > o1)        d = 1;
         else if(dn && rsiNow > 100.0 - rb && c1 < o1) d = -1;
         break;
      case MODE_FADE_RSI:
         if(up && rsiNow < rb)                   d = 1;
         else if(dn && rsiNow > 100.0 - rb)      d = -1;
         break;
      case MODE_FADE_EXTREME:
         if(up && retPct < -InpFadeThreshPct)    d = 1;
         else if(dn && retPct > InpFadeThreshPct) d = -1;
         break;
      case MODE_RSI_CROSS:
         if(up && rsiPrev < rb && rb <= rsiNow)  d = 1;
         else if(dn && rsiPrev > 100.0 - rb && 100.0 - rb >= rsiNow) d = -1;
         break;
   }
   return d;
}

//+------------------------------------------------------------------+
// Mirror of _confluence_direction() in analyzer/backtest.py. The M30
// trend is a hard gate; six confirmations score +1 each; entry fires at
// InpMinScore. All buffers are the just-closed M10 bar (shift 0).
int ConfluenceDirection(const bool up, const bool dn, const double rsiNow,
                        const double rsiPrev, const double c1, const double o1)
{
   if(!up && !dn)
      return 0;
   bool   longSide = up;
   double rb = InpRsiBuy, sb = InpStochBuy;
   int    score = 0;

   // 1: RSI in the pullback zone and turning back toward the trend
   if(longSide && rsiNow < rb && rsiNow > rsiPrev)       score++;
   else if(!longSide && rsiNow > 100.0 - rb && rsiNow < rsiPrev) score++;

   double stochBuf[1];
   if(CopyBuffer(g_hStoch, MAIN_LINE, 0, 1, stochBuf) != 1)
      return 0;
   double macdBuf[1];
   if(CopyBuffer(g_hMacd, 1, 0, 1, macdBuf) != 1)   // buffer 1 = histogram
      return 0;
   double bbBuf[1];
   if(CopyBuffer(g_hBands, BASE_LINE, 0, 1, bbBuf) != 1)
      return 0;
   double ema200 = TrendEma(g_hEma200, 200, c1);
   if(ema200 <= 0.0)
      return 0;

   // 2: stochastic deep zone
   if(longSide && stochBuf[0] < sb)                     score++;
   else if(!longSide && stochBuf[0] > 100.0 - sb)       score++;
   // 3: MACD histogram with the trend
   if(longSide && macdBuf[0] > 0.0)                     score++;
   else if(!longSide && macdBuf[0] < 0.0)               score++;
   // 4: price pulled back into the Bollinger value zone
   if(longSide && c1 < bbBuf[0])                        score++;
   else if(!longSide && c1 > bbBuf[0])                  score++;
   // 5: candle confirmation
   if(longSide && c1 > o1)                              score++;
   else if(!longSide && c1 < o1)                        score++;
   // 6: long-term alignment (M30 EMA200)
   if(longSide && c1 > ema200)                          score++;
   else if(!longSide && c1 < ema200)                    score++;

   if(score >= InpMinScore)
   {
      g_lastScore = score;
      return longSide ? 1 : -1;
   }
   g_lastScore = score;
   return 0;
}

//+------------------------------------------------------------------+
bool PositionOpenByMagic()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(PositionGetString(POSITION_SYMBOL) == _Symbol &&
         PositionGetInteger(POSITION_MAGIC) == InpMagic)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
double NormalizeLots(double lots)
{
   double minL = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maxL = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      lots = MathFloor(lots / step) * step;
   lots = MathMax(minL, MathMin(maxL, lots));
   return NormalizeDouble(lots, 2);
}

//+------------------------------------------------------------------+
double CalcLots(const double slDist)
{
   if(!InpUseRiskPercent || slDist <= 0.0)
      return NormalizeLots(InpFixedLots);
   double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE); // per 1 lot
   double tickSize  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(tickValue <= 0.0 || tickSize <= 0.0)
      return NormalizeLots(InpFixedLots);
   double valPerUnit = tickValue / tickSize;   // $ per 1.0 lot per 1.0 price unit
   double riskUSD = AccountInfoDouble(ACCOUNT_BALANCE) * InpRiskPercent / 100.0;
   return NormalizeLots(riskUSD / (slDist * valPerUnit));
}

//+------------------------------------------------------------------+
void OnTick()
{
   // --- break-even management (only while a position is open) ---
   if(InpBeMult > 0.0 && g_dir != 0)
   {
      if(PositionSelect(_Symbol))
      {
         double posSl  = PositionGetDouble(POSITION_SL);
         double posTp  = PositionGetDouble(POSITION_TP);
         double bid    = SymbolInfoDouble(_Symbol, SYMBOL_BID);
         double ask    = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
         bool moved = false;
         if(g_dir > 0 && bid >= g_entryPx + InpBeMult * g_atrEntry &&
            posSl < g_entryPx + InpBeBuffer)
         {
            posSl = g_entryPx + InpBeBuffer;
            moved = true;
         }
         else if(g_dir < 0 && ask <= g_entryPx - InpBeMult * g_atrEntry &&
                 (posSl == 0.0 || posSl > g_entryPx - InpBeBuffer))
         {
            posSl = g_entryPx - InpBeBuffer;
            moved = true;
         }
         if(moved)
            g_trade.PositionModify(_Symbol, posSl, posTp);
      }
      else
         g_dir = 0;
   }

   // --- signal evaluation on each new M10 bar ---
   datetime t0 = iTime(_Symbol, PERIOD_M10, 0);
   if(t0 == g_lastBarTime)
      return;
   g_lastBarTime = t0;

   if(PositionOpenByMagic())
      return;

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(ask <= 0.0 || bid <= 0.0)
      return;
   double spread = ask - bid;
   if(spread > InpMaxSpreadPoints * _Point)
      return;

   double c1 = iClose(_Symbol, PERIOD_M10, 1);
   double c2 = iClose(_Symbol, PERIOD_M10, 2);
   double o1 = iOpen(_Symbol, PERIOD_M10, 1);
   if(c1 <= 0.0 || c2 <= 0.0 || o1 <= 0.0)
      return;
   double retPct = MathLog(c1 / c2) * 100.0;

   double rsiBuf[2], atrBuf[1];
   if(CopyBuffer(g_hRsi, 0, 0, 2, rsiBuf) != 2)
      return;
   if(CopyBuffer(g_hAtr, 0, 0, 1, atrBuf) != 1)
      return;

   double emaF = TrendEma(g_hEmaFast, 21, c1);
   double emaS = TrendEma(g_hEmaSlow, 55, c1);
   if(emaF <= 0.0 || emaS <= 0.0)
      return;

   int d;
   if(InpMode == MODE_CONFLUENCE)
   {
      // same hard gates as EntryDirection(), then the confluence scorer
      if(atrBuf[0] <= 0.0 || !(InpAtrMin <= atrBuf[0] && atrBuf[0] <= InpAtrMax))
         return;
      double hour = UtcHourNow();
      if(!(InpSessionStartUtc <= hour && hour < InpSessionEndUtc))
         return;
      if(InUseNewsFilter && InNewsWindow())
         return;
      bool up = emaF > emaS;
      bool dn = emaF < emaS;
      d = ConfluenceDirection(up, dn, rsiBuf[0], rsiBuf[1], c1, o1);
   }
   else
      d = EntryDirection(rsiBuf[0], rsiBuf[1], atrBuf[0], emaF, emaS, retPct, o1, c1);
   if(d == 0)
      return;

   double atr   = atrBuf[0];
   double entry = (d > 0) ? ask : bid;
   double tp    = entry + d * InpTpMult * atr;
   double sl    = entry - d * InpSlMult * atr;

   // broker stops-level guard
   long   stopsLevel = SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double minDist    = (stopsLevel + 10) * _Point + spread;
   if(MathAbs(entry - sl) < minDist || MathAbs(tp - entry) < minDist)
   {
      if(!g_warnedStops)
      {
         Print("XauPulse: TP/SL below broker stops level, skipping. ",
               "SL dist=", MathAbs(entry - sl), " required=", minDist);
         g_warnedStops = true;
      }
      return;
   }

   double lots = CalcLots(MathAbs(entry - sl));
   string comment = StringFormat("XauPulse %s", EnumToString(InpMode));
   bool ok = (d > 0) ? g_trade.Buy(lots, _Symbol, 0.0, sl, tp, comment)
                     : g_trade.Sell(lots, _Symbol, 0.0, sl, tp, comment);
   if(ok)
   {
      g_dir       = d;
      g_entryPx   = entry;
      g_atrEntry  = atr;
      Print("XauPulse ", (d > 0 ? "LONG" : "SHORT"), " entry=", entry,
            " tp=", tp, " sl=", sl, " lots=", lots, " atr=", atr,
            " rsi=", rsiBuf[0],
            (InpMode == MODE_CONFLUENCE ? StringFormat(" score=%d", g_lastScore) : ""));
   }
}
//+------------------------------------------------------------------+
