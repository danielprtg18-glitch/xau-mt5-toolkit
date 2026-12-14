/* Directional audit. Run: node analyzer/m5_direction_audit.js data/gcf_m5.csv */
function evaluate(csv){
 const b=csv.trim().split(/\r?\n/).slice(1).map(l=>{const [t,o,h,lw,c]=l.split(",");return {t:Date.parse(t.replace(" ","T")+"Z"),o:+o,h:+h,l:+lw,c:+c}}).filter(x=>Number.isFinite(x.t)&&x.t%300000===0&&x.c>0).sort((a,b)=>a.t-b.t);
 const ema=(a,n)=>{let v=a[0];return a.map(x=>v+=2/(n+1)*(x-v))},wild=(a,n)=>{let v=a[0];return a.map(x=>v+=(x-v)/n)};
 const cl=b.map(x=>x.c),e20=ema(cl,20),e12=ema(cl,12),e26=ema(cl,26),mac=e12.map((v,i)=>v-e26[i]),sig=ema(mac,9),hist=mac.map((v,i)=>v-sig[i]),atr=wild(b.map((x,i)=>Math.max(x.h-x.l,i?Math.abs(x.h-b[i-1].c):0,i?Math.abs(x.l-b[i-1].c):0)),14),u=wild(cl.map((x,i)=>i?Math.max(0,x-cl[i-1]):0),14),d=wild(cl.map((x,i)=>i?Math.max(0,cl[i-1]-x):0),14),rsi=u.map((v,i)=>d[i]===0?100:100-100/(1+v/d[i]));
 // Use only higher-timeframe bars already closed when M5 signal closes.
 function ht(m){let a=[];for(const x of b){let t=Math.floor(x.t/(m*60000))*m*60000; if(a.length&&a[a.length-1].t===t)a[a.length-1].c=x.c;else a.push({t,c:x.c})}const f=ema(a.map(x=>x.c),21),s=ema(a.map(x=>x.c),55),e=ema(a.map(x=>x.c),200);let j=-1;return b.map(x=>{while(j+1<a.length&&a[j+1].t+m*60000<=x.t+300000)j++;return j>=200?{f:f[j],s:s[j],e:e[j],p:f[j-1]}:null})}
 const h15=ht(15),h30=ht(30),cut=Date.parse("2026-11-20T00:00:00Z"),rows={};let total=0;
 for(let i=200;i<b.length-13;i++){const x=b[i],p=b[i-1],n=b[i+1],a=h15[i],z=h30[i],A=atr[i];if(!a||!z||n.t!==x.t+300000||p.t!==x.t-300000||A<=0)continue;const hour=new Date(n.t).getUTCHours();if(hour<8||hour>=17)continue;
 let dir=Math.sign(z.f-z.s);if(!dir)continue;let score=0;const r=rsi[i],range=b.slice(i-13,i+1),lo=Math.min(...range.map(v=>v.l)),hi=Math.max(...range.map(v=>v.h));const st=(cl[i]-lo)/(hi-lo||1)*100,mid=cl.slice(i-19,i+1).reduce((a,v)=>a+v,0)/20;
 score+=+(dir>0?r<45&&r>rsi[i-1]:r>55&&r<rsi[i-1]);score+=+(dir>0?st<25:st>75);score+=+(dir*hist[i]>0);score+=+(dir*(x.c-mid)<0);score+=+(dir*(x.c-x.o)>0);score+=+(dir*(x.c-z.e)>0);
 const base=score>=4;const align=dir*(a.f-a.s)>0&&dir*(a.f-a.p)>0&&dir*(z.f-z.p)>0&&dir*(x.c-z.e)>0;const pull=dir>0?p.l<=e20[i-1]+.15*atr[i-1]&&p.c>=e20[i-1]-.5*atr[i-1]:p.h>=e20[i-1]-.15*atr[i-1]&&p.c<=e20[i-1]+.5*atr[i-1];const confirm=dir>0?x.c>p.h:x.c<p.l;const quality=dir*(x.c-x.o)>=.4*(x.h-x.l)&&Math.abs(x.c-x.o)<=1.5*A&&dir*(x.c-e20[i])>0&&dir*(e20[i]-e20[i-1])>0&&(dir>0?r>=50&&r<=70:r>=30&&r<=50)&&dir*hist[i]>0;
 const strict=align&&pull&&confirm&&quality&&A>=.9;
 if(!base&&!strict)continue; if(b[i+12].t!==x.t+12*300000)continue;if(x.t<cut&&b[i+12].t>=cut)continue;
 const entry=n.o;let pnl=dir*(b[i+12].c-entry)-.3;for(let j=i+1;j<=i+12;j++){const q=b[j],adverse=dir>0?entry-q.l:q.h-entry,favor=dir>0?q.h-entry:entry-q.l;if(adverse>=A){pnl=-A-.3;break}if(favor>=1.5*A){pnl=1.5*A-.3;break}}
 for(const [key,ok] of [["legacy_proxy",base],["m5_strict",strict]])if(ok){const k=key+"_"+(x.t<cut?"early":"holdout");const q=rows[k]??={n:0,correct3:0,correct6:0,correct12:0,win:0,gain:0,loss:0,buy:0,sell:0};q.n++;q.buy+=+(dir>0);q.sell+=+(dir<0);for(const k of [3,6,12])q["correct"+k]+=+(dir*(b[i+k].c-entry)>0);q.win+=+(pnl>0);q.gain+=Math.max(pnl,0);q.loss+=Math.max(-pnl,0)}
 }
 return {bars:b.length,first:new Date(b[0].t).toISOString(),last:new Date(b[b.length-1].t).toISOString(),split:new Date(cut).toISOString(),rows:Object.fromEntries(Object.entries(rows).map(([k,q])=>[k,{...q,accuracy3:100*q.correct3/q.n,accuracy6:100*q.correct6/q.n,accuracy12:100*q.correct12/q.n,pf:q.loss?q.gain/q.loss:null,net:q.gain-q.loss}]))}
}
const fs=require('node:fs'); console.log(JSON.stringify(evaluate(fs.readFileSync(process.argv[2]||'data/gcf_m5.csv','utf8')),null,2));
