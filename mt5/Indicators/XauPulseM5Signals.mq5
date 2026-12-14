// XauPulse M5 Manual Signals - experimental, MIT, 2026.
// No trading API, no orders. Signals on completed M5 candles only.
// Directional rules audited in analyzer/m5_direction_audit.js.
#property copyright "2026 danielprtg18-glitch"
#property version "2.00"
#property strict
#property indicator_chart_window
#property indicator_buffers 2
#property indicator_plots 2
#property indicator_label1 "M5 BUY"
#property indicator_type1 DRAW_ARROW
#property indicator_color1 clrLimeGreen
#property indicator_width1 2
#property indicator_label2 "M5 SELL"
#property indicator_type2 DRAW_ARROW
#property indicator_color2 clrOrangeRed
#property indicator_width2 2

input group "Signal rules - experimental"
input int InpHistoryBars=1500;
input double InpMinATR=0.9;
input double InpPullbackToleranceATR=0.15;
input double InpMinBodyFraction=0.40;
input double InpMaxBodyATR=1.50;
input double InpTpATR=1.50;
input double InpSlATR=1.00;
input group "UTC session and notifications"
input bool InpUseSession=true;
input int InpStartUTC=8;
input int InpEndUTC=17;
input double InpServerUtcOffsetHours=0.0; // server time = UTC + offset
input bool InpPopup=true;
input bool InpSound=false;
input bool InpPush=false;
input bool InpShowLevels=true;
input bool InpShowScoreLabels=true;
input string InpInstance="A";
double Buy[],Sell[];
int h20=INVALID_HANDLE,hRsi=INVALID_HANDLE,hAtr=INVALID_HANDLE,hMacd=INVALID_HANDLE;
int h15f=INVALID_HANDLE,h15s=INVALID_HANDLE,h30f=INVALID_HANDLE,h30s=INVALID_HANDLE,h30e=INVALID_HANDLE;
datetime lastDone=0,lastAlert=0;
string prefix;
struct Result {int dir; int score; double atr; double rsi; double entry; double tp; double sl; string state;};

bool Value(int h,int buffer,int shift,double &v)
{
   double a[1];
   if(shift<0 || CopyBuffer(h,buffer,shift,1,a)!=1) return false;
   v=a[0];
   return MathIsValidNumber(v) && v!=EMPTY_VALUE;
}
// end is the decision timestamp (close of signal M5 candle).
// A higher-timeframe bar is admissible ONLY if its full duration has elapsed.
int ClosedShift(ENUM_TIMEFRAMES tf,datetime end)
{
   int s=iBarShift(_Symbol,tf,end-1,false);
   if(s<0) return -1;
   datetime t=iTime(_Symbol,tf,s);
   if(t<=0) return -1;
   if(t+PeriodSeconds(tf)>end) s++;
   return s;
}
bool Session(datetime server)
{
   if(!InpUseSession) return true;
   MqlDateTime d;
   TimeToStruct(server-(int)MathRound(InpServerUtcOffsetHours*3600.0),d);
   if(InpStartUTC==InpEndUTC) return true;
   if(InpStartUTC<InpEndUTC) return d.hour>=InpStartUTC && d.hour<InpEndUTC;
   return d.hour>=InpStartUTC || d.hour<InpEndUTC;
}
int OnInit()
{
   if(_Period!=PERIOD_M5){Print("XauPulse M5: attach to an M5 chart.");return INIT_FAILED;}
   if(InpHistoryBars<1 || InpMinATR<=0 || InpPullbackToleranceATR<0 ||
      InpMinBodyFraction<=0 || InpMinBodyFraction>1 || InpMaxBodyATR<=0 ||
      InpTpATR<=0 || InpSlATR<=0 || InpStartUTC<0 || InpStartUTC>23 ||
      InpEndUTC<0 || InpEndUTC>24 || MathAbs(InpServerUtcOffsetHours)>14)
      return INIT_PARAMETERS_INCORRECT;
   prefix="XPM5_"+InpInstance+"_";
   SetIndexBuffer(0,Buy,INDICATOR_DATA);SetIndexBuffer(1,Sell,INDICATOR_DATA);
   ArraySetAsSeries(Buy,true);ArraySetAsSeries(Sell,true);
   PlotIndexSetInteger(0,PLOT_ARROW,233);PlotIndexSetInteger(1,PLOT_ARROW,234);
   PlotIndexSetDouble(0,PLOT_EMPTY_VALUE,EMPTY_VALUE);PlotIndexSetDouble(1,PLOT_EMPTY_VALUE,EMPTY_VALUE);
   IndicatorSetString(INDICATOR_SHORTNAME,"XauPulse M5 Manual (experimental)");
   h20=iMA(_Symbol,PERIOD_M5,20,0,MODE_EMA,PRICE_CLOSE);
   hRsi=iRSI(_Symbol,PERIOD_M5,14,PRICE_CLOSE);
   hAtr=iATR(_Symbol,PERIOD_M5,14);
   hMacd=iMACD(_Symbol,PERIOD_M5,12,26,9,PRICE_CLOSE);
   h15f=iMA(_Symbol,PERIOD_M15,21,0,MODE_EMA,PRICE_CLOSE);
   h15s=iMA(_Symbol,PERIOD_M15,55,0,MODE_EMA,PRICE_CLOSE);
   h30f=iMA(_Symbol,PERIOD_M30,21,0,MODE_EMA,PRICE_CLOSE);
   h30s=iMA(_Symbol,PERIOD_M30,55,0,MODE_EMA,PRICE_CLOSE);
   h30e=iMA(_Symbol,PERIOD_M30,200,0,MODE_EMA,PRICE_CLOSE);
   if(h20==INVALID_HANDLE||hRsi==INVALID_HANDLE||hAtr==INVALID_HANDLE||hMacd==INVALID_HANDLE||
      h15f==INVALID_HANDLE||h15s==INVALID_HANDLE||h30f==INVALID_HANDLE||h30s==INVALID_HANDLE||h30e==INVALID_HANDLE)
      return INIT_FAILED;
   return INIT_SUCCEEDED;
}
void OnDeinit(const int reason)
{
   int a[9];a[0]=h20;a[1]=hRsi;a[2]=hAtr;a[3]=hMacd;a[4]=h15f;a[5]=h15s;a[6]=h30f;a[7]=h30s;a[8]=h30e;
   for(int i=0;i<9;i++)if(a[i]!=INVALID_HANDLE)IndicatorRelease(a[i]);
   if(StringLen(prefix)>0)ObjectsDeleteAll(0,prefix);
}
bool Evaluate(int i,const datetime &t[],const double &o[],const double &h[],
              const double &l[],const double &c[],Result &r)
{
   r.dir=0;r.score=0;r.entry=0;r.tp=0;r.sl=0;r.atr=0;r.rsi=0;r.state="WAIT / no setup";
   datetime end=t[i]+300;
   // Avoid signals at a missing-bar/weekend discontinuity.
   if(t[i-1]!=end || t[i]-t[i+1]!=300){r.state="WAIT / data gap";return true;}
   int a=ClosedShift(PERIOD_M15,end),b=ClosedShift(PERIOD_M30,end);
   if(a<0||b<0||Bars(_Symbol,PERIOD_M15)<a+201||Bars(_Symbol,PERIOD_M30)<b+201)return false;
   double f15,s15,p15,f30,s30,p30,e200,e,ep,ap,main,signal;
   if(!Value(h15f,0,a,f15)||!Value(h15s,0,a,s15)||!Value(h15f,0,a+1,p15)||
      !Value(h30f,0,b,f30)||!Value(h30s,0,b,s30)||!Value(h30f,0,b+1,p30)||!Value(h30e,0,b,e200)||
      !Value(h20,0,i,e)||!Value(h20,0,i+1,ep)||!Value(hAtr,0,i,r.atr)||!Value(hAtr,0,i+1,ap)||
      !Value(hRsi,0,i,r.rsi)||!Value(hMacd,0,i,main)||!Value(hMacd,1,i,signal))return false;
   if(r.atr<=0||ap<=0)return false;
   int d=f30>s30?1:(f30<s30?-1:0);
   if(d==0){r.state="WAIT / flat M30";return true;}
   // Six mandatory, independently visible gates. Score is NOT probability.
   bool align=d*(f15-s15)>0&&d*(f15-p15)>0&&d*(f30-p30)>0&&d*(c[i]-e200)>0;
   bool pull=d>0 ? l[i+1]<=ep+InpPullbackToleranceATR*ap&&c[i+1]>=ep-0.5*ap :
                  h[i+1]>=ep-InpPullbackToleranceATR*ap&&c[i+1]<=ep+0.5*ap;
   bool breakout=d>0?c[i]>h[i+1]:c[i]<l[i+1];
   bool body=h[i]>l[i]&&d*(c[i]-o[i])>=InpMinBodyFraction*(h[i]-l[i])&&
             MathAbs(c[i]-o[i])<=InpMaxBodyATR*r.atr;
   bool momentum=d*(c[i]-e)>0&&d*(e-ep)>0&&(d>0?r.rsi>=50&&r.rsi<=70:r.rsi>=30&&r.rsi<=50)&&
                 d*(main-signal)>0;
   bool market=Session(end)&&r.atr>=InpMinATR;
   r.score=(int)align+(int)pull+(int)breakout+(int)body+(int)momentum+(int)market;
   if(!market){r.state="WAIT / session or ATR";return true;}
   if(r.score<6){r.state="WAIT / "+(d>0?"bullish bias":"bearish bias");return true;}
   r.dir=d;r.state=d>0?"BUY setup":"SELL setup";
   // Reference only: next M5 bar open (not executable bid/ask).
   r.entry=NormalizeDouble(o[i-1],_Digits);
   r.tp=NormalizeDouble(r.entry+d*InpTpATR*r.atr,_Digits);
   r.sl=NormalizeDouble(r.entry-d*InpSlATR*r.atr,_Digits);
   return true;
}
void Label(string name,int y,string value,color col)
{
   string n=prefix+name;
   if(ObjectFind(0,n)<0)ObjectCreate(0,n,OBJ_LABEL,0,0,0);
   ObjectSetInteger(0,n,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   ObjectSetInteger(0,n,OBJPROP_XDISTANCE,12);
   ObjectSetInteger(0,n,OBJPROP_YDISTANCE,y);
   ObjectSetInteger(0,n,OBJPROP_COLOR,col);
   ObjectSetInteger(0,n,OBJPROP_FONTSIZE,10);
   ObjectSetInteger(0,n,OBJPROP_SELECTABLE,false);
   ObjectSetString(0,n,OBJPROP_FONT,"Consolas");
   ObjectSetString(0,n,OBJPROP_TEXT,value);
}
void Level(string name,double price,color col)
{
   string n=prefix+name;
   if(ObjectFind(0,n)<0)ObjectCreate(0,n,OBJ_HLINE,0,0,price);
   ObjectSetDouble(0,n,OBJPROP_PRICE,price);
   ObjectSetInteger(0,n,OBJPROP_COLOR,col);
   ObjectSetInteger(0,n,OBJPROP_STYLE,STYLE_DASH);
   ObjectSetInteger(0,n,OBJPROP_SELECTABLE,false);
   ObjectSetString(0,n,OBJPROP_TOOLTIP,name+" "+DoubleToString(price,_Digits)+" (reference)");
}
void ClearLevels()
{
   ObjectDelete(0,prefix+"Entry");ObjectDelete(0,prefix+"TP");ObjectDelete(0,prefix+"SL");
}
void Mark(datetime t,double price,int dir)
{
   if(!InpShowScoreLabels)return;
   string n=prefix+"Mark_"+IntegerToString((long)t);
   if(ObjectFind(0,n)<0)ObjectCreate(0,n,OBJ_TEXT,0,t,price);
   ObjectSetString(0,n,OBJPROP_TEXT,dir>0?"BUY 6/6":"SELL 6/6");
   ObjectSetInteger(0,n,OBJPROP_COLOR,dir>0?clrLimeGreen:clrOrangeRed);
   ObjectSetInteger(0,n,OBJPROP_ANCHOR,dir>0?ANCHOR_UPPER:ANCHOR_LOWER);
   ObjectSetInteger(0,n,OBJPROP_FONTSIZE,8);
   ObjectSetInteger(0,n,OBJPROP_SELECTABLE,false);
}
void Panel(const Result &r,datetime t)
{
   color col=r.dir>0?clrLimeGreen:(r.dir<0?clrOrangeRed:clrSilver);
   Label("title",22,"XauPulse M5 | MANUAL / EXPERIMENTAL",clrGold);
   Label("state",42,r.state+"  "+IntegerToString(r.score)+"/6",col);
   Label("metrics",62,StringFormat("RSI %.1f | ATR %.2f",r.rsi,r.atr),clrSilver);
   MqlTick tick;string spr="--";
   if(SymbolInfoTick(_Symbol,tick)&&_Point>0)spr=DoubleToString((tick.ask-tick.bid)/_Point,0);
   Label("spread",82,"Spread now: "+spr+" pts | not a signal gate",clrSilver);
   Label("date",102,"Closed M5: "+TimeToString(t,TIME_DATE|TIME_MINUTES),clrSilver);
   string prices="No current setup";
   if(r.dir!=0)prices="Ref "+DoubleToString(r.entry,_Digits)+" | TP "+DoubleToString(r.tp,_Digits)+" | SL "+DoubleToString(r.sl,_Digits);
   Label("prices",122,prices,col);
   Label("risk",142,"6/6 is rule count, NOT win probability",clrSilver);
   if(InpShowLevels&&r.dir!=0){Level("Entry",r.entry,clrGold);Level("TP",r.tp,clrLimeGreen);Level("SL",r.sl,clrOrangeRed);}
   else ClearLevels();
}
int OnCalculate(const int rates_total,const int prev_calculated,const datetime &time[],
                const double &open[],const double &high[],const double &low[],const double &close[],
                const long &tick_volume[],const long &volume[],const int &spread[])
{
   if(rates_total<220)return 0;
   ArraySetAsSeries(time,true);ArraySetAsSeries(open,true);ArraySetAsSeries(high,true);
   ArraySetAsSeries(low,true);ArraySetAsSeries(close,true);
   bool initial=prev_calculated==0||lastDone==0;
   if(!initial&&time[1]==lastDone)return rates_total;
   if(initial){ArrayInitialize(Buy,EMPTY_VALUE);ArrayInitialize(Sell,EMPTY_VALUE);ObjectsDeleteAll(0,prefix+"Mark_");}
   Buy[0]=EMPTY_VALUE;Sell[0]=EMPTY_VALUE;
   int count=(int)MathMin(InpHistoryBars,rates_total-2);
   if(!initial)
   {
      int prior=iBarShift(_Symbol,PERIOD_M5,lastDone,true);
      if(prior>1)count=(int)MathMin(count,prior-1);
      else count=1;
   }
   // Check readiness for the newest closed bar before processing history.
   Result latest;
   if(!Evaluate(1,time,open,high,low,close,latest))
   {Label("state",42,"WAIT / loading indicator history",clrSilver);return initial?0:prev_calculated;}
   for(int i=count;i>=1;i--)
   {
      Buy[i]=EMPTY_VALUE;Sell[i]=EMPTY_VALUE;
      Result r;
      if(!Evaluate(i,time,open,high,low,close,r))continue;
      if(r.dir>0){Buy[i]=low[i]-0.25*r.atr;Mark(time[i],low[i]-0.55*r.atr,r.dir);}
      else if(r.dir<0){Sell[i]=high[i]+0.25*r.atr;Mark(time[i],high[i]+0.55*r.atr,r.dir);}
   }
   Panel(latest,time[1]);
   if(!initial&&latest.dir!=0&&lastAlert!=time[1])
   {
      string msg="XauPulse M5 "+_Symbol+" "+(latest.dir>0?"BUY":"SELL")+" 6/6 | reference "+DoubleToString(latest.entry,_Digits);
      if(InpPopup)Alert(msg);
      if(InpSound)PlaySound("alert.wav");
      if(InpPush)SendNotification(msg);
      lastAlert=time[1];
   }
   lastDone=time[1];
   ChartRedraw();
   return rates_total;
}
