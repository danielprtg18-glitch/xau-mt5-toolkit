//+------------------------------------------------------------------+
//|                                                  XauPulsePanel.mq5 |
//|   On-chart status panel for the XauPulse system (XAUUSD M10/M15). |
//|   Shows the live UTC hour and session state, the M30 EMA trend    |
//|   (with partial-bucket update, same as the EA), RSI(14), ATR(14), |
//|   spread and whether a news window is active.                     |
//|   XauPulse Pro: also shows the confluence score of the six        |
//|   confirmations (RSI turn, Stochastic, MACD hist, Bollinger       |
//|   value zone, candle, EMA200 alignment) as seen by the EA.        |
//|                                                                   |
//|   Copyright 2026 danielprtg18-glitch. MIT License.                |
//+------------------------------------------------------------------+
#property copyright "2026 danielprtg18-glitch"
#property version   "1.10"
#property strict
#property indicator_chart_window
#property indicator_plots 0

input int    InpSessionStartUtc = 8;      // Session start (UTC hour)
input int    InpSessionEndUtc   = 13;     // Session end (UTC hour)
input double InpServerUtcOffsetHours = 0.0; // Server = UTC + this
input string InpNewsWindows = "2026-12-09 18:30-21:00;2026-12-10 13:00-14:30"; // UTC, ';' separated
input bool   InpShowPro        = true;    // Show XauPulse Pro confluence score
input int    InpMinScore       = 4;       // Pro: entry score threshold (1-6)
input double InpRsiBuy         = 45.0;    // Pro: RSI pullback threshold
input double InpStochBuy       = 25.0;    // Pro: Stochastic deep zone
input color  InpColorUp   = clrLimeGreen;
input color  InpColorDn   = clrOrangeRed;
input color  InpColorFlat = clrGray;

int      g_hEmaFast = INVALID_HANDLE, g_hEmaSlow = INVALID_HANDLE;
int      g_hRsi = INVALID_HANDLE, g_hAtr = INVALID_HANDLE;
int      g_hEma200 = INVALID_HANDLE, g_hMacd = INVALID_HANDLE;
int      g_hStoch = INVALID_HANDLE, g_hBands = INVALID_HANDLE;
datetime g_lastBarTime = 0;

struct NewsWin { datetime start, end; };
NewsWin g_news[];

//+------------------------------------------------------------------+
void ParseNewsWindows()
{
   ArrayResize(g_news, 0);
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
         continue;
      int offSec = (int)MathRound(InpServerUtcOffsetHours * 3600.0);
      int m = ArrayResize(g_news, ArraySize(g_news) + 1) - 1;
      g_news[m].start = s - offSec;
      g_news[m].end   = e - offSec;
   }
}

//+------------------------------------------------------------------+
int OnInit()
{
   g_hEmaFast = iMA(_Symbol, PERIOD_M30, 21, 0, MODE_EMA, PRICE_CLOSE);
   g_hEmaSlow = iMA(_Symbol, PERIOD_M30, 55, 0, MODE_EMA, PRICE_CLOSE);
   g_hRsi     = iRSI(_Symbol, PERIOD_M10, 14, PRICE_CLOSE);
   g_hAtr     = iATR(_Symbol, PERIOD_M10, 14);
   if(g_hEmaFast == INVALID_HANDLE || g_hEmaSlow == INVALID_HANDLE ||
      g_hRsi == INVALID_HANDLE || g_hAtr == INVALID_HANDLE)
      return INIT_FAILED;
   if(InpShowPro)
   {
      g_hEma200 = iMA(_Symbol, PERIOD_M30, 200, 0, MODE_EMA, PRICE_CLOSE);
      g_hMacd   = iMACD(_Symbol, PERIOD_M10, 12, 26, 9, PRICE_CLOSE);
      g_hStoch  = iStochastic(_Symbol, PERIOD_M10, 14, 3, 3, MODE_SMA, STO_LOWHIGH);
      g_hBands  = iBands(_Symbol, PERIOD_M10, 20, 0, 2.0, PRICE_CLOSE);
      if(g_hEma200 == INVALID_HANDLE || g_hMacd == INVALID_HANDLE ||
         g_hStoch == INVALID_HANDLE || g_hBands == INVALID_HANDLE)
         return INIT_FAILED;
   }
   ParseNewsWindows();
   string prefix = "XP_";
   string rows[] = {"title", "trend", "rsi", "atr", "session", "news", "spread"};
   int nRows = ArraySize(rows);
   if(InpShowPro)
   {
      ArrayResize(rows, nRows + 1);
      rows[nRows] = "score";
      nRows++;
   }
   for(int i = 0; i < nRows; i++)
   {
      if(ObjectFind(0, prefix + rows[i]) < 0)
         ObjectCreate(0, prefix + rows[i], OBJ_LABEL, 0, 0, 0);
      ObjectSetInteger(0, prefix + rows[i], OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, prefix + rows[i], OBJPROP_XDISTANCE, 12);
      ObjectSetInteger(0, prefix + rows[i], OBJPROP_YDISTANCE, 24 + i * 20);
      ObjectSetInteger(0, prefix + rows[i], OBJPROP_FONTSIZE, 9);
      ObjectSetString(0, prefix + rows[i], OBJPROP_FONT, "Consolas");
      ObjectSetInteger(0, prefix + rows[i], OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, prefix + rows[i], OBJPROP_HIDDEN, true);
   }
   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   string prefix = "XP_";
   string rows[] = {"title", "trend", "rsi", "atr", "session", "news", "spread", "score"};
   for(int i = 0; i < ArraySize(rows); i++)
      ObjectDelete(0, prefix + rows[i]);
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
double TrendEma(const int handle, const int period, const double close1)
{
   double buf[1];
   if(CopyBuffer(handle, 0, 0, 1, buf) != 1)
      return 0.0;
   double e = buf[0];
   datetime t0 = iTime(_Symbol, PERIOD_M10, 0);
   MqlDateTime t0d;
   TimeToStruct(t0, t0d);
   if(t0d.min % 30 != 0)
   {
      double k = 2.0 / (period + 1.0);
      e = close1 * k + e * (1.0 - k);
   }
   return e;
}

//+------------------------------------------------------------------+
void SetLabel(const string name, const string text, const color clr)
{
   ObjectSetString(0, "XP_" + name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, "XP_" + name, OBJPROP_COLOR, clr);
}

//+------------------------------------------------------------------+
// Read-only mirror of the EA's ConfluenceDirection(): the six
// confirmations scored +1 each, based on the just-closed M10 bar.
void ShowConfluenceScore(const double emaF, const double emaS, const double c1,
                         const double o1)
{
   if(!InpShowPro)
      return;
   bool up = emaF > emaS && emaF > 0.0;
   bool dn = emaF < emaS && emaS > 0.0;
   if(!up && !dn)
   {
      SetLabel("score", "Confluence: --/6  (no M30 trend)", InpColorFlat);
      return;
   }
   bool  longSide = up;
   int   score = 0;
   double rb = InpRsiBuy, sb = InpStochBuy;

   double rsiBuf[2];
   if(CopyBuffer(g_hRsi, 0, 0, 2, rsiBuf) != 2)
      return;
   if(longSide && rsiBuf[0] < rb && rsiBuf[0] > rsiBuf[1])       score++;
   else if(!longSide && rsiBuf[0] > 100.0 - rb && rsiBuf[0] < rsiBuf[1]) score++;

   double stochBuf[1];
   if(CopyBuffer(g_hStoch, MAIN_LINE, 0, 1, stochBuf) != 1)
      return;
   if(longSide && stochBuf[0] < sb)                             score++;
   else if(!longSide && stochBuf[0] > 100.0 - sb)               score++;

   double macdBuf[1];
   if(CopyBuffer(g_hMacd, 1, 0, 1, macdBuf) != 1)
      return;
   if(longSide && macdBuf[0] > 0.0)                             score++;
   else if(!longSide && macdBuf[0] < 0.0)                       score++;

   double bbBuf[1];
   if(CopyBuffer(g_hBands, BASE_LINE, 0, 1, bbBuf) != 1)
      return;
   if(longSide && c1 < bbBuf[0])                                score++;
   else if(!longSide && c1 > bbBuf[0])                          score++;

   if(longSide && c1 > o1)                                      score++;
   else if(!longSide && c1 < o1)                                score++;

   double ema200 = TrendEma(g_hEma200, 200, c1);
   if(ema200 <= 0.0)
      return;
   if(longSide && c1 > ema200)                                  score++;
   else if(!longSide && c1 < ema200)                            score++;

   bool signal = score >= InpMinScore;
   SetLabel("score",
            StringFormat("Confluence: %d/6  (%s %s)", score,
                         longSide ? "LONG" : "SHORT",
                         signal ? "-> signal" : "no entry"),
            signal ? (longSide ? InpColorUp : InpColorDn) : InpColorFlat);
}

//+------------------------------------------------------------------+
int OnCalculate(const int rates_total, const int prev_calculated,
                const datetime &time[], const double &open[], const double &high[],
                const double &low[], const double &close[], const long &tick_volume[],
                const long &volume[], const int &spread[])
{
   datetime t0 = iTime(_Symbol, PERIOD_M10, 0);
   if(t0 == g_lastBarTime)
      return rates_total;
   g_lastBarTime = t0;

   SetLabel("title", "XauPulse  M" + IntegerToString(PeriodSeconds(_Period) / 60),
            clrGold);

   double c1 = iClose(_Symbol, PERIOD_M10, 1);
   double emaF = TrendEma(g_hEmaFast, 21, c1);
   double emaS = TrendEma(g_hEmaSlow, 55, c1);
   if(emaF > emaS && emaF > 0.0)
      SetLabel("trend", "Trend: UP   (M30 EMA21>55)", InpColorUp);
   else if(emaF < emaS && emaS > 0.0)
      SetLabel("trend", "Trend: DOWN (M30 EMA21<55)", InpColorDn);
   else
      SetLabel("trend", "Trend: FLAT", InpColorFlat);

   double rsiBuf[1], atrBuf[1];
   if(CopyBuffer(g_hRsi, 0, 0, 1, rsiBuf) == 1)
      SetLabel("rsi", StringFormat("RSI(14) M10: %.1f", rsiBuf[0]), clrSilver);
   if(CopyBuffer(g_hAtr, 0, 0, 1, atrBuf) == 1)
      SetLabel("atr", StringFormat("ATR(14) M10: $%.2f", atrBuf[0]), clrSilver);

   double h = UtcHourNow();
   bool inSess = (InpSessionStartUtc <= h && h < InpSessionEndUtc);
   SetLabel("session", StringFormat("UTC %.2f  [%d-%d]  %s", h,
            InpSessionStartUtc, InpSessionEndUtc, inSess ? "IN SESSION" : "idle"),
            inSess ? InpColorUp : InpColorFlat);

   if(InNewsWindow())
      SetLabel("news", "NEWS WINDOW ACTIVE", InpColorDn);
   else
      SetLabel("news", "news: clear", InpColorFlat);

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   SetLabel("spread", StringFormat("spread: %.0f pts", (ask - bid) / _Point),
            clrSilver);

   ShowConfluenceScore(emaF, emaS, c1, iOpen(_Symbol, PERIOD_M10, 1));

   return rates_total;
}
//+------------------------------------------------------------------+
