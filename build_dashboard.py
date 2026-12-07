"""Builds docs/index.html from research/results.json. One self-contained file: no external scripts, fonts or requests.
Every figure on the page is read from results.json; the event list below carries its own sources."""
import json, datetime
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent
R = json.load(open(ROOT / "research" / "results.json"))
LIVE = json.load(open(ROOT / "research" / "live.json")) if (ROOT / "research" / "live.json").exists() else {}
BUILT = datetime.datetime.now().strftime("%d %b %Y %H:%M")

# ------------------------------------------------------------------ upcoming events (dated, sourced; checked 07 Dec 2026)
SRC = {
    "fed": ("Federal Reserve calendar", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"),
    "eia": ("EIA release schedule", "https://www.eia.gov/petroleum/supply/weekly/schedule.php"),
    "opec": ("TASS, 29 Nov 2026", "https://tass.com/economy/2226671"),
    "opec2": ("CNBC, 29 Nov 2026", "https://www.cnbc.com/2026/11/29/opec-oil-output-iran-war.html"),
    "te": ("Trading Economics, 7 Dec 2026", "https://tradingeconomics.com/commodity/brent-crude-oil"),
    "en": ("EnergyNow, 4 Dec 2026", "https://energynow.com/2026/12/oil-prices-fall-friday-as-u-s-job-losses-and-rising-inventories-fuel-oversupply-concerns-wti-closes-at-83-15-brent-at-91-63/"),
}
EVENTS = {
    "2026-12-09": [("EIA weekly petroleum report, 16:30 Berlin", "eia", "Falls in the last half hour of an open trade. Measured effect is small: the 16:00 candle on Wednesdays averages %.2f %% high to low against %.2f %% on other days." % (R["eia"]["wed_range"], R["eia"]["other_range"]))],
    "2026-12-10": [("Morning after the Fed decision (Wed 9 Dec, 20:00 Berlin)", "fed", "The decision lands inside the 17:00 to 09:00 window. Not tested here: this study holds no list of past Fed dates.")],
    "2026-12-16": [("EIA weekly petroleum report, 16:30 Berlin", "eia", "As above.")],
}
STANDING = [
    ("Tanker attacks in the Strait of Hormuz and on Gulf energy sites", "te", "Unscheduled. This is the kind of news that produced the 2026 signals. It cannot be dated, which is why the regime rate below matters more than the calendar."),
    ("OPEC+: no meeting before late January", "opec", "The monitoring committee meets in late January or early February 2027; the next ministerial meeting is set for 6 June 2027. The last meeting was Sunday 29 Nov 2026; the Monday gap after it was %+.2f %%, far from the threshold." % next((g for d, g in R["history_gaps"] if d == "2026-11-30"), float("nan"))),
    ("US stocks rising, record US output", "en", "Reported as the bearish side of the market last week. Background only; not a dated trigger."),
    ("Year-end contract roll in the price feed", None, "In this data the front-month roll shows as a downward step at the 02:00 reopening two to four trading days before month end. A downward step cannot create a signal, but it can hide one."),
    ("Exchange holidays around 24 Dec to 1 Jan", None, "Check the exchange calendar before relying on a 09:00 entry; holiday sessions were not studied separately."),
]
# next ten weekdays after the build date, each with the historical rate of its cell (regime x Monday/other)
cross = {(c["regime"], c["kind"]): c for c in R["rate"]["cross"]}
reg_key = "high or extreme" if R["now"]["vol10"] >= R["rate"]["vol_quantiles"]["0.8"] else "calm or raised"
wk = {w["day"]: w for w in R["rate"]["by_weekday"]}
sessions = []
d = pd.Timestamp(datetime.date.today())
while len(sessions) < 10:
    d += pd.Timedelta(days=1)
    if d.dayofweek >= 5: continue
    cell = cross[(reg_key, "Monday (weekend gap)" if d.dayofweek == 0 else "Tuesday to Friday")]
    alt = cross[("high or extreme" if reg_key.startswith("calm") else "calm or raised", "Monday (weekend gap)" if d.dayofweek == 0 else "Tuesday to Friday")]
    sessions.append(dict(date=str(d.date()), dow=d.strftime("%a"), p=cell["rate"], ci=cell["ci"], n=cell["days"], k=cell["signals"], p_alt=alt["rate"],
                         wd=wk[d.strftime("%a")]["rate"], events=[dict(t=t, src=SRC[s][0] if s else None, url=SRC[s][1] if s else None, note=n) for t, s, n in EVENTS.get(str(d.date()), [])]))
PAGE = dict(R=R, live=LIVE, built=BUILT, sessions=sessions, regime_key=reg_key, standing=[dict(t=t, src=SRC[s][0] if s else None, url=SRC[s][1] if s else None, note=n) for t, s, n in STANDING])

HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BRENT S1 | Overnight spike fade | research monitor</title>
<meta name="robots" content="noindex">
<style>
:root{--bg:#000;--rule:#262626;--rule2:#3a3a3a;--tx:#e9e9e9;--tx2:#9a9a9a;--tx3:#6d6d6d;--amb:#ffa028;--s1:#338ced;--s2:#e76624;--neu:#7c7c7c;--good:#0aac23;--crit:#eb6263;--warn:#fbb315;
--mono:"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;--sans:-apple-system,"Helvetica Neue",Helvetica,Arial,sans-serif}
*{box-sizing:border-box}html{background:var(--bg)}body{margin:0;background:var(--bg);color:var(--tx);font:13px/1.45 var(--mono);-webkit-font-smoothing:antialiased}
a{color:var(--s1);text-decoration:none}a:hover{text-decoration:underline}a:focus-visible,button:focus-visible{outline:2px solid var(--amb);outline-offset:2px}
.top{display:flex;flex-wrap:wrap;align-items:baseline;gap:0 22px;padding:9px 16px;border-bottom:1px solid var(--rule2);position:sticky;top:0;background:#000;z-index:5}
.top b{color:var(--amb);font-weight:600;letter-spacing:.02em}.top span{color:var(--tx2);white-space:nowrap}.top i{font-style:normal;color:var(--tx)}
.wrap{max-width:1500px;margin:0 auto;padding:0 16px 60px}
.grid{display:grid;grid-template-columns:repeat(12,1fr);gap:0;border-left:1px solid var(--rule);border-top:1px solid var(--rule);margin-top:16px}
.p{grid-column:span 6;border-right:1px solid var(--rule);border-bottom:1px solid var(--rule);padding:12px 14px 14px;min-width:0}
.p.w4{grid-column:span 4}.p.w8{grid-column:span 8}.p.w12{grid-column:span 12}.p.w5{grid-column:span 5}.p.w7{grid-column:span 7}.p.w3{grid-column:span 3}
.p h2{margin:0 0 10px;font:600 11.5px var(--mono);color:var(--amb);letter-spacing:.07em;text-transform:uppercase;display:flex;justify-content:space-between;gap:10px}
.p h2 em{font-style:normal;color:var(--tx3);font-weight:400;letter-spacing:0;text-transform:none}
.note{font:13.5px/1.55 var(--sans);color:#c9c9c9;max-width:74ch;margin:8px 0 0}.note b{color:#fff;font-weight:600}.small{font-size:11.5px;color:var(--tx2)}
.big{font:600 34px/1 var(--mono);letter-spacing:-.01em}.big small{font-size:13px;color:var(--tx2);font-weight:400;margin-left:8px}
.kv{display:grid;grid-template-columns:1fr auto;gap:5px 14px;margin-top:10px}.kv dt{color:var(--tx2)}.kv dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
.st{display:inline-block;padding:1px 7px;border:1px solid currentColor;font-size:11px;letter-spacing:.05em}.st.no{color:var(--tx2)}.st.ok{color:var(--good)}.st.bad{color:var(--crit)}.st.man{color:var(--warn)}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th{font-weight:400;color:var(--tx2);text-align:right;padding:4px 8px;border-bottom:1px solid var(--rule2);white-space:nowrap;font-size:11.5px}
td{padding:4px 8px;text-align:right;border-bottom:1px solid #181818;white-space:nowrap}th:first-child,td:first-child{text-align:left;padding-left:0}td{vertical-align:top}#prob td:first-child,#oos td:first-child,#rates td:first-child,#stress th:first-child{white-space:normal}#calendar td.wrap{min-width:260px}tr.hl td{background:#12100a;color:#fff}tr.hl td:first-child{box-shadow:inset 2px 0 var(--amb);padding-left:8px}
td.l,th.l{text-align:left}td.wrap{white-space:normal;font:12.5px/1.45 var(--sans);color:#bdbdbd}.pos{color:var(--good)}.neg{color:var(--crit)}.dim{color:var(--tx3)}
.scroll{overflow-x:auto}svg{display:block;width:100%;height:auto;overflow:visible}svg text{font:10.5px var(--mono);fill:var(--tx2)}
.leg{display:flex;flex-wrap:wrap;gap:4px 16px;margin:0 0 6px;font-size:11.5px;color:var(--tx2)}.leg i{display:inline-block;width:14px;height:3px;margin-right:6px;vertical-align:middle}
#tip{position:fixed;pointer-events:none;background:#111;border:1px solid var(--rule2);padding:6px 9px;font-size:11.5px;line-height:1.5;color:var(--tx);z-index:9;display:none;max-width:280px;white-space:pre-line}
.verdict{display:grid;grid-template-columns:1fr 1fr;gap:0 28px}.verdict h3{font:600 12px var(--mono);margin:0 0 6px;color:var(--tx)}.verdict ul{margin:0;padding-left:16px;font:13.5px/1.55 var(--sans);color:#c9c9c9}.verdict li{margin-bottom:5px}
.bar{height:8px;background:#1b1b1b;position:relative;margin-top:6px}.bar span{position:absolute;left:0;top:0;bottom:0;background:var(--s1)}.bar u{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--amb)}
#simple,#simple2,.sp{max-width:980px;margin:0 auto}
.hero{padding:34px 0 26px;border-bottom:1px solid var(--rule)}.hero .tag{font:600 12px var(--mono);color:var(--amb);letter-spacing:.07em}
.hero h1{font:600 46px/1.05 var(--sans);margin:10px 0 12px;letter-spacing:-.02em}.hero p{font:18px/1.5 var(--sans);color:#d2d2d2;max-width:60ch;margin:0 0 8px}.hero p b{color:#fff}
.hero .old{font:14px/1.5 var(--sans);color:var(--warn);margin-top:12px}
.cards{display:grid;grid-template-columns:repeat(3,1fr);border-left:1px solid var(--rule);margin:26px auto 0}.card{border:1px solid var(--rule);border-left:0;padding:18px 18px 20px}
.card h3{font:600 15px/1.3 var(--sans);color:#fff;margin:0 0 12px}.card .n{font:600 40px/1 var(--sans);letter-spacing:-.02em}.card .n small{font:400 15px var(--sans);color:var(--tx2);margin-left:6px}
.card p{font:15px/1.5 var(--sans);color:#bdbdbd;margin:10px 0 0}.card p b{color:#fff}
.sec{padding:30px 0 6px}.sec h2,.sp h2{font:600 24px/1.2 var(--sans);color:#fff;margin:0 0 6px;letter-spacing:-.01em;text-transform:none;display:block}.sp h2 em{display:none}
.sec .lead,.sp .lead{font:16px/1.55 var(--sans);color:#c4c4c4;max-width:66ch;margin:0 0 14px}.sp{padding:30px 0 6px}.sp .note{font-size:15px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:0 36px}.two h3{font:600 15px var(--sans);margin:0 0 8px}.two ul{margin:0;padding-left:18px;font:16px/1.5 var(--sans);color:#cfcfcf}.two li{margin-bottom:8px}
.good h3{color:var(--good)}.bad h3{color:var(--crit)}
.verd{display:inline-block;font:600 13px var(--mono);letter-spacing:.06em;color:var(--warn);border:1px solid var(--warn);padding:3px 10px;margin-bottom:10px}
.plain{width:100%;font:15px/1.4 var(--sans)}.plain th{font:400 13px var(--sans)}.plain td,.plain th{padding:8px 10px}.plain td:first-child,.plain th:first-child{padding-left:0}.plain td.l{white-space:normal}
.win{color:var(--good)}.loss{color:var(--crit)}.gl{display:grid;grid-template-columns:auto 1fr;gap:6px 18px;font:15px/1.5 var(--sans);color:#c4c4c4;margin:0}.gl dt{color:#fff;font-weight:600}.gl dd{margin:0}
details#expert{margin-top:40px;border-top:1px solid var(--rule2)}details#expert>summary{cursor:pointer;padding:16px 0;font:600 15px var(--sans);color:var(--amb)}details#expert>summary:hover{color:#fff}
@media(max-width:800px){.cards,.two{grid-template-columns:1fr}.card{border-left:1px solid var(--rule);border-top:0}.card:first-child{border-top:1px solid var(--rule)}.hero h1{font-size:34px}.cards{border-left:0}}
footer{margin-top:22px;color:var(--tx3);font:12px/1.6 var(--sans);max-width:110ch}
@media(max-width:1100px){.p,.p.w4,.p.w8,.p.w5,.p.w7,.p.w3{grid-column:span 12}.verdict{grid-template-columns:1fr}.top{position:static}}
</style></head><body>
<div class="top" id="top"></div>
<div class="wrap">
<div id="simple"></div>
<section class="sp" id="timeline"></section>
<section class="sp" id="buckets"></section>
<div id="simple2"></div>
<details id="expert"><summary>All details and tests, for readers who want the statistics</summary>
<div class="grid">
 <section class="p w5" id="monitor"></section>
 <section class="p w7" id="prob"></section>
 <section class="p w12" id="verdict"></section>
 <section class="p w7" id="calendar"></section>
 <section class="p w5" id="standing"></section>
 <section class="p w12" id="path"></section>
 <section class="p w7" id="ledger"></section>
 <section class="p w5" id="scatter"></section>
 <section class="p w4" id="thr"></section>
 <section class="p w4" id="exit"></section>
 <section class="p w4" id="stress"></section>
 <section class="p w6" id="oos"></section>
 <section class="p w6" id="rates"></section>
 <section class="p w12" id="method"></section>
</div></details>
<footer id="foot"></footer>
</div><div id="tip"></div>
<script>
const P=__DATA__,R=P.R,S=R.s1,N=R.now,C=R.confirm;
const $=id=>document.getElementById(id),f=(x,d=2)=>x==null?"n/a":(+x).toFixed(d),sg=(x,d=2)=>x==null?"n/a":(x>0?"+":"")+(+x).toFixed(d),pc=(x,d=0)=>x==null?"n/a":(100*x).toFixed(d)+" %",cls=x=>x>0?"pos":x<0?"neg":"";
const ci=(a,d=0)=>a&&a[0]!=null?pc(a[0],d)+" to "+pc(a[1],d):"n/a",cin=(a,d=2)=>a&&a[0]!=null?sg(a[0],d)+" to "+sg(a[1],d):"n/a";
const tip=$("tip");function T(el,txt){el.addEventListener("mousemove",e=>{tip.style.display="block";tip.textContent=txt;const w=tip.offsetWidth;tip.style.left=Math.min(e.clientX+14,innerWidth-w-8)+"px";tip.style.top=(e.clientY+14)+"px"});el.addEventListener("mouseleave",()=>tip.style.display="none")}
const NS="http://www.w3.org/2000/svg";function E(tag,a,par,txt){const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);if(txt!=null)e.textContent=txt;if(par)par.appendChild(e);return e}
function chart(par,W,H,m){const s=E("svg",{viewBox:`0 0 ${W} ${H}`,role:"img"},par);return{s,W,H,m,x0:m.l,x1:W-m.r,y0:H-m.b,y1:m.t}}
function axY(c,lo,hi,step,fmt,lab){const y=v=>c.y0-(v-lo)/(hi-lo)*(c.y0-c.y1);for(let v=Math.ceil(lo/step)*step;v<=hi+1e-9;v+=step){E("line",{x1:c.x0,x2:c.x1,y1:y(v),y2:y(v),stroke:Math.abs(v)<1e-9?"#555":"#1c1c1c"},c.s);E("text",{x:c.x0-6,y:y(v)+3.5,"text-anchor":"end"},c.s,fmt(v))}if(lab)E("text",{x:c.x0,y:c.y1-8},c.s,lab);return y}
const dd=s=>{const[y,m,d]=s.split("-");return d+"."+m+"."+y};

/* ---------- top line */
const LV=P.live&&P.live.ok?P.live:null;$("top").innerHTML=`<b>BRENT S1</b><span>${LV?"CHECKED":"PRICES TO"} <i>${LV?LV.checked+" BERLIN":dd(N.last_day)}</i></span><span>BRENT <i>${f(LV?LV.last_price:N.last_close)}</i></span><span>RESEARCH, NOT INVESTMENT ADVICE</span>`;

/* ---------- plain summary */
const stale=(Date.now()-new Date(N.last_day+"T17:00:00"))/864e5;
const oneIn=p=>Math.round(1/p),hiReg=R.rate.by_regime[3],fired=N.last_gap>=5,evs=P.sessions.filter(s=>s.events.length||s.dow=="Mon");
const wd={Mon:"Monday",Tue:"Tuesday",Wed:"Wednesday",Thu:"Thursday",Fri:"Friday"},dm=s=>{const[y,m,d]=s.split("-");return +d+" "+["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][m-1]};
const L=P.live||{},useLive=L.ok&&L.session&&L.session>=N.last_day&&L.gap_pct!=null,headline=useLive?(L.status=="signal"?"Signal this morning":L.status=="unconfirmed"?"No confirmed signal":"No signal"):(fired?"Signal this morning":"No signal");
$("simple").innerHTML=`<div class="hero"><div class="tag">BRENT OIL, MORNING CHECK <span id="clock" style="color:var(--tx2);margin-left:14px"></span></div><h1>${headline}</h1>
<p>The rule is simple: <b>if oil jumps 5 % or more overnight, bet on it falling back during the day</b> (in at 09:00, out at 17:00).</p>
${useLive?`<p>Check for ${wd[new Date(L.session+"T12:00").toLocaleDateString("en",{weekday:"short"})]||""} ${dm(L.session)}: oil moved <b>${sg(L.best_gap_pct)} %</b> overnight${L.status=="signal"?", which reaches the 5 % threshold":", below the 5 % threshold"}. Brent stood at ${f(L.open_0900)} dollars at 09:00 and is at ${f(L.last_price)} now.</p>
${L.ref_unstable?`<div class="old">Careful with this reading: the price source jumped ${f(L.ref_candle_range_pct,1)} % inside the 17:00 hour of the previous session, which looks like a switch between futures contracts, not a real move. Measured from before that jump the gap would read ${sg(L.gap_pct)} %; measured from after it, ${sg(L.gap_from_ref_close_pct)} %. Only the second is used, and a signal counts only when both agree.</div>`:""}
${L.trigger_px?`<p>For a signal at the next check, Brent would have to stand at about <b>${f(L.trigger_px)} dollars or higher</b> at 09:00 (it was ${f(L.ref_px)} at 17:00 on ${dm(L.ref_date)}).</p>`:""}
<p style="font-size:14px;color:var(--tx2)">Checked ${L.checked} German time. Current prices: ${L.source}. The five-year study below uses a different source that ends on ${dm(N.last_day)}.</p>`
:`<p>At the last check on ${dm(N.last_day)}, oil had moved <b>${sg(N.last_gap)} %</b> overnight. For a signal at the next check, Brent would have to stand at <b>${f(N.trigger_px)} dollars or higher</b> at 09:00 (it was ${f(N.ref_1700_px)} at 17:00).</p>
${stale>1.5?`<div class="old">These prices are ${Math.floor(stale)} days old. The price source did not deliver the newest days when this page was built.</div>`:""}`}</div>
<div class="cards">
<div class="card"><h3>How often does a signal come?</h3><div class="n">1 in ${oneIn(N.rate_regime)}<small>mornings</small></div><p>That is the rate in a market as quiet as now. In the most nervous weeks it was <b>1 in ${oneIn(hiReg.rate)}</b>. Over five years it fired <b>${R.rate.n} times</b>.</p></div>
<div class="card"><h3>When it fired, how often did it work?</h3><div class="n">${C.trade_win} of ${C.trade_n}<small>trades</small></div><p>With so few trades the true rate could be anywhere between <b>${Math.round(C.trade_ci[0]*10)} and ${Math.round(C.trade_ci[1]*10)} wins out of 10</b>. Nobody can narrow that down yet.</p></div>
<div class="card"><h3>What did a trade bring on average?</h3><div class="n">${sg(S.mean_net,1)} %</div><p>After costs, on the money in the trade. Worst trade <b>${sg(S.worst,1)} %</b>, best <b>${sg(S.best,1)} %</b>. These are calculated, not real fills.</p></div></div>
<div class="sec"><div class="verd">PROMISING, NOT PROVEN</div><h2>Can it be trusted?</h2><p class="lead">The pattern is there and it is not just luck. But it rests on very few cases, so treat it as something to watch, not something to rely on.</p>
<div class="two"><div class="good"><h3>What speaks for it</h3><ul>
<li>After a jump of 5 % or more, oil fell back on <b>${C.brent_down} of ${C.brent_n}</b> days, by ${f(-C.brent_mean,1)} % on average.</li>
<li>Picking days at random almost never gave a result this good (fewer than 1 try in 5,000).</li>
<li>It still works if the three best trades are left out, and in both halves of the five years.</li></ul></div>
<div class="bad"><h3>What speaks against it</h3><ul>
<li><b>Only ${S.trades} trades</b>, most of them in two oil crises (March 2022 and 2026). In normal years it almost never fires.</li>
<li>It only works above exactly 5 %. Jumps of 3 to 5 % showed <b>no</b> fall-back, which is a warning sign.</li>
<li>Nearly all the gain came in the last two hours before 17:00. Leaving earlier brought almost nothing.</li>
<li>The results are calculated from the oil price. The real product can behave differently.</li></ul></div></div></div>`;
$("simple2").innerHTML=`<div class="sec"><h2>What is coming up</h2><p class="lead">A signal needs a sudden jump in the oil price. The calendar matters less than how nervous the market is, but these are the dates to know.</p>
<table class="plain"><tr><th class="l">When</th><th class="l">What</th><th>Chance of a signal that morning</th></tr>
${evs.map(s=>`<tr><td class="l">${wd[s.dow]}, ${dm(s.date)}</td><td class="l">${s.events.length?s.events.map(e=>e.t.replace(", 16:30 Berlin"," at 16:30")).join("; "):"Monday open: two days of weekend news hit the price at once"}</td><td>about 1 in ${oneIn(s.p)}</td></tr>`).join("")}
<tr><td class="l">Any day</td><td class="l">Attacks on tankers or oil sites in the Gulf. Cannot be planned for, and this is what caused the 2026 signals.</td><td class="dim">not predictable</td></tr>
<tr><td class="l">Late January</td><td class="l">Next OPEC+ committee meeting. No oil-cartel decision is due before then.</td><td class="dim">none before</td></tr></table></div>
<div class="sec"><h2>Every time it fired</h2><p class="lead">All ${S.signals} signals since December 2021. Two were skipped by the safety rules.</p>
<div class="scroll"><table class="plain"><tr><th class="l">Date</th><th>Overnight jump</th><th>Result of the trade</th><th class="l">Outcome</th></tr>
${S.trades_list.map(t=>`<tr><td class="l">${dm(t.date)} ${t.date.slice(0,4)}</td><td>${sg(t.gap,1)} %</td><td class="${t.net>0?"win":t.net<0?"loss":""}">${t.net==null?"":sg(t.net,1)+" %"}</td><td class="l ${t.net==null?"dim":t.net>0?"win":"loss"}">${t.net==null?(t.status=="cooldown_skip"?"skipped: too soon after the last trade":"skipped: the jump was too violent"):t.net>0?"win":"loss"}</td></tr>`).join("")}</table></div></div>
<div class="sec"><h2>Words used here</h2><dl class="gl"><dt>Brent</dt><dd>The main European oil price, in dollars per barrel.</dd><dt>Overnight jump</dt><dd>How much the price changed between 17:00 one day and 09:00 the next trading day (German time).</dd>
<dt>3x short product</dt><dd>An exchange-traded product that gains about 3 % when oil falls 1 % in a day, and loses about 3 % when oil rises 1 %. It can lose most of its value in a single day.</dd>
<dt>Calculated result</dt><dd>What the trade would have made according to a model of the product, including typical costs. No real trades were made.</dd></dl></div>`;

/* ---------- monitor */

$("monitor").innerHTML=`<h2>Signal monitor <em>as of the last stored session, ${dd(N.last_day)}</em></h2>
<div class="big ${N.last_gap>=5?"pos":""}">${N.last_gap>=5?"SIGNAL":"NO SIGNAL"}<small>overnight gap ${sg(N.last_gap)} %, threshold +5.00 %</small></div>
<div class="bar" title="gap against threshold"><span style="width:${Math.max(0,Math.min(100,N.last_gap/8*100))}%"></span><u style="left:${5/8*100}%"></u></div>
<dl class="kv">
<dt>Rule 1: Brent 09:00 at least 5 % above 17:00 of the previous session</dt><dd><span class="st ${N.last_gap>=5?"ok":"no"}">${N.last_gap>=5?"MET":"NOT MET"}</span></dd>
<dt>Rule 2: no restrike of the 3x short since the last settlement (rise of 20 %; now ${sg(N.move_since_settle)} %)</dt><dd><span class="st ${N.restrike_since_settle?"bad":"ok"}">${N.restrike_since_settle?"RESTRIKE":"CLEAR"}</span></dd>
<dt>Rule 3: quoted spread of the product at most 0.6 %</dt><dd><span class="st man">CHECK LIVE</span></dd>
<dt>Rule 4: no entry in the previous 3 sessions (last entry ${dd(N.last_trade)})</dt><dd><span class="st ${N.cooldown_clear?"ok":"bad"}">${N.cooldown_clear?"CLEAR":"COOLDOWN"}</span></dd>
<dt>Reference price, 17:00 on ${dd(N.ref_1700_date)}</dt><dd>${f(N.ref_1700_px)}</dd>
<dt>Brent level at 09:00 that would trigger the next session</dt><dd><b>${f(N.trigger_px)}</b></dd>
<dt>Mean absolute overnight gap, last 10 sessions</dt><dd>${f(N.vol10)} %</dd>
</dl>
<p class="note">${stale>1.5?`<b>The data is ${Math.floor(stale)} days old.</b> The price feed refused the newest day files when this page was built. Run <span style="font-family:var(--mono)">update_data.py</span> and rebuild before reading the state above as current. `:""}The rule is mechanical: it either fires at 09:00 or it does not. Nothing here forecasts the direction of oil.</p>`;

/* ---------- probability */
const nx=P.sessions[0];
$("prob").innerHTML=`<h2>Probabilities <em>historical frequencies with 95 % intervals, ${R.days} sessions</em></h2>
<div class="scroll"><table><tr><th class="l">Question</th><th>Estimate</th><th>95 % interval or second value</th><th>Count</th></tr>
<tr class="hl"><td class="l">A signal fires on a given morning in today's regime (${N.regime})</td><td>${pc(N.rate_regime,1)}</td><td>${ci(N.rate_regime_ci,1)}</td><td>${R.rate.by_regime.find(x=>x.regime==N.regime).signals} / ${R.rate.by_regime.find(x=>x.regime==N.regime).days}</td></tr>
${N.horizon.filter(h=>h.days>1).map(h=>`<tr><td class="l">At least one signal within ${h.days} sessions, same regime</td><td>${pc(h.p,1)}</td><td>${ci([h.lo,h.hi],1)}</td><td class="dim">derived</td></tr>`).join("")}
<tr><td class="l">A signal on any morning, all regimes</td><td>${pc(R.rate.overall,1)}</td><td>${ci(R.rate.ci,1)}</td><td>${R.rate.n} / ${R.rate.days}</td></tr>
<tr><td class="l">After a signal: another one within 10 sessions</td><td>${pc(R.rate.cluster.within10)}</td><td class="dim">n = ${R.rate.n}</td><td class="dim">unconditional ${pc(R.rate.cluster.base10)}</td></tr>
<tr class="hl"><td class="l">Confirmation: Brent lower at 17:00 than at 09:00, given a signal</td><td>${pc(C.brent_rate)}</td><td>${ci(C.brent_ci)}</td><td>${C.brent_down} / ${C.brent_n}</td></tr>
<tr class="hl"><td class="l">Confirmation: the modelled product trade ends positive after costs</td><td>${pc(C.trade_rate)}</td><td>${ci(C.trade_ci)}</td><td>${C.trade_win} / ${C.trade_n}</td></tr>
<tr><td class="l">Mean modelled product return per trade, after costs</td><td>${sg(S.mean_net)} %</td><td>${cin(S.mean_ci)} %</td><td>${S.trades} trades</td></tr>
<tr><td class="l">Worst trade and best trade</td><td>${sg(S.worst)} %</td><td>${sg(S.best)} %</td><td class="dim">stop hit ${C.stop_hits} times</td></tr>
</table></div>
<p class="note">Read the intervals, not the point estimates. <b>${C.trade_win} wins out of ${C.trade_n}</b> is compatible with a true win rate anywhere from ${pc(C.trade_ci[0])} to ${pc(C.trade_ci[1])}. The multi-session rows assume the regime's daily rate stays constant and days are independent; signals in fact arrive in clusters, so they understate the chance during a crisis and overstate it in quiet weeks.</p>`;

/* ---------- verdict */
const b5=R.buckets.find(b=>b.bucket==">= 5"),b3=R.buckets.find(b=>b.bucket=="3 to 5"),ex=o=>R.exit_hour.find(e=>e.exit==o),y26=R.by_year.find(y=>y.year==2026),y22=R.by_year.find(y=>y.year==2022);
$("verdict").innerHTML=`<h2>What the evidence supports, and what it does not</h2><div class="verdict"><div><h3>Holds up</h3><ul>
<li>After overnight rises of 5 % or more, Brent fell from 09:00 to 17:00 by ${f(-b5.mean)} % on average (interval ${cin(b5.ci)} %), on ${b5.n} mornings.</li>
<li>Random entry days do not reproduce it: ${S.trades} random 09:00 to 17:00 short trades matched the result in ${pc(S.random_days.share_random_at_least_as_good,2)} of 40,000 draws. The same trade on an average day loses ${f(-S.random_days.mean_all_days)} %.</li>
<li>It does not rest on one trade: without the best one, two or three trades the mean is ${sg(S.without_best)}, ${sg(S.without_best2)} and ${sg(S.without_best3)} %.</li>
<li>Both halves of the sample are positive (${R.halves.first.trades} trades at ${sg(R.halves.first.mean_net)} %, then ${R.halves.second.trades} at ${sg(R.halves.second.mean_net)} %), and so are weekend gaps and weekday nights taken separately.</li>
<li>Every threshold from 4 % to 8 % is positive, and wider spreads change little: at a 1.5 % round-trip spread the mean is still ${sg(R.spread.find(s=>s.spread==1.5).mean_net)} %.</li>
<li>None of the ${S.signals} signals was produced by a contract roll in the price feed.</li></ul></div>
<div><h3>Weak points</h3><ul>
<li><b>Thirteen trades.</b> ${y22.trades+y26.trades} of them fall in two oil crises (March 2022 and 2026). In calm years the rule almost never fires.</li>
<li><b>The effect starts abruptly at 5 %.</b> Gaps of 3 to 5 % show no fade at all (mean ${sg(b3.mean)} %, ${b3.n} mornings). A real mechanism would more likely build gradually; a cliff exactly at the chosen threshold is what a fitted rule looks like.</li>
<li><b>The exit time carries the result.</b> Leaving at 11:00, 13:00 or 15:00 gives ${sg(ex("11:00").mean_net)}, ${sg(ex("13:00").mean_net)} and ${sg(ex("15:00").mean_net)} %, all with intervals that include zero. Almost the whole gain arrives between 15:00 and 17:00.</li>
<li><b>No mirror image.</b> Overnight falls of 5 % or more show no rebound (${R.mirror.n} mornings, mean ${sg(R.mirror.mean_intraday)} %).</li>
<li><b>No product prices.</b> Returns are modelled from front-month Brent with a 3x path. The product follows the second-month contract and has moved less than this model in the past. At 75 % capture the mean is ${sg(R.basis_haircut.find(h=>h.capture==.75).mean_net)} %, at 50 % it is ${sg(R.basis_haircut.find(h=>h.capture==.5).mean_net)} %.</li>
<li><b>Entry at the 09:00 mid price</b> is assumed. On a spike morning the product may open wide or late.</li></ul></div></div>
<p class="note">Bottom line: there is a measurable pattern, it is not noise by the usual tests, and it is still too thin to treat as proven. The honest use of this page is shadow tracking: log each new signal and compare it with the ranges shown here until the count is far above thirteen.</p>`;

/* ---------- calendar */
$("calendar").innerHTML=`<h2>Next ten sessions <em>chance of a 09:00 signal, from the historical cell each morning falls into</em></h2><div class="scroll"><table><tr><th class="l">Morning</th><th>P(signal)</th><th>95 % interval</th><th>Cell count</th><th>If regime turns high</th><th class="l">Scheduled event</th></tr>
${P.sessions.map(s=>`<tr class="${s.dow=="Mon"?"hl":""}"><td class="l">${s.dow} ${dd(s.date)}</td><td>${pc(s.p,1)}</td><td>${ci(s.ci,1)}</td><td>${s.k} / ${s.n}</td><td>${pc(s.p_alt,1)}</td><td class="wrap l">${s.events.length?s.events.map(e=>`${e.t}. ${e.note} <a href="${e.url}" rel="noopener">${e.src}</a>`).join("<br>"):(s.dow=="Mon"?"Weekend gap: two days of news priced at the reopening.":"<span class='dim'>none dated</span>")}</td></tr>`).join("")}
</table></div><p class="note">Cells: regime (${P.regime_key} now, from the last 10 overnight gaps) crossed with Monday or Tuesday to Friday. The scheduled events are listed for awareness; this study could only measure the EIA effect, and it is small. <b>What moves the probability is the regime, not the calendar:</b> the daily rate is ${pc(R.rate.by_regime[0].rate,1)} in calm markets and ${pc(R.rate.by_regime[3].rate,1)} in the most volatile 5 % of days.</p>`;
$("standing").innerHTML=`<h2>Unscheduled and background <em>checked 7 Dec 2026</em></h2><table>${P.standing.map(e=>`<tr><td class="wrap l" style="padding:7px 0"><b style="color:#fff;font-weight:600">${e.t}.</b> ${e.note}${e.url?` <a href="${e.url}" rel="noopener">${e.src}</a>`:""}</td></tr>`).join("")}</table>`;

/* ---------- timeline: Brent with signal mornings */
(function(){const el=$("timeline");el.innerHTML=`<h2>Five years of oil, and when the rule fired</h2><p class="lead">The line is the Brent price in dollars. Each dot is a signal. They bunch together in the two crises.</p><div class="leg"><span><i style="background:var(--neu)"></i>Brent price</span><span><i style="background:var(--s1);height:9px;width:9px;border-radius:50%"></i>signal that was traded</span><span><i style="background:none;border:2px solid var(--s2);height:9px;width:9px;border-radius:50%"></i>signal that was skipped</span></div>`;
const d=R.price_daily,c=chart(el,1000,270,{l:40,r:12,t:16,b:24}),t0=+new Date(d[0][0]),t1=+new Date(d[d.length-1][0]),x=s=>c.x0+(+new Date(s)-t0)/(t1-t0)*(c.x1-c.x0),lo=40,hi=140,y=axY(c,lo,hi,20,v=>v.toFixed(0));
for(let yr=2022;yr<=2026;yr++){const xx=x(yr+"-01-01");E("line",{x1:xx,x2:xx,y1:c.y0,y2:c.y0+4,stroke:"#555"},c.s);E("text",{x:xx+3,y:c.y0+15},c.s,yr)}
E("path",{d:d.map((p,i)=>(i?"L":"M")+x(p[0]).toFixed(1)+" "+y(Math.max(lo,Math.min(hi,p[1]))).toFixed(1)).join(""),fill:"none",stroke:"var(--neu)","stroke-width":1.2},c.s);
const px=Object.fromEntries(d);S.trades_list.forEach(t=>{const yy=y(px[t.date]||px[d.filter(p=>p[0]<=t.date).pop()[0]]),xx=x(t.date),tr=t.status=="closed";E("line",{x1:xx,x2:xx,y1:yy,y2:c.y1,stroke:"#2a2a2a"},c.s);const m=E("circle",{cx:xx,cy:yy,r:5,fill:tr?"var(--s1)":"#000",stroke:tr?"#000":"var(--s2)","stroke-width":2},c.s);const h=E("circle",{cx:xx,cy:yy,r:13,fill:"transparent"},c.s);T(h,`${dd(t.date)}  ${t.status.replace("_"," ")}\nOvernight gap ${sg(t.gap)} %${t.net!=null?`\nProduct return ${sg(t.net)} %  (${sg(t.r,2)} R)`:""}`)});})();

/* ---------- buckets */
(function(){const el=$("buckets");el.innerHTML=`<h2>Only the biggest jumps fall back</h2><p class="lead">Each bar shows how oil moved on average during the day, grouped by how much it had moved overnight. Only jumps of 5 % or more (orange) were followed by a clear fall. The thin white lines show how uncertain each average is.</p><div class="leg"><span><i style="background:var(--s2);height:9px"></i>jumps of 5 % or more</span><span><i style="background:var(--neu);height:9px"></i>all other days</span><span><i style="background:#ddd;width:2px;height:11px"></i>how uncertain the average is</span></div>`;
const B=R.buckets,c=chart(el,700,300,{l:40,r:10,t:18,b:46}),lo=-4.5,hi=2,y=axY(c,lo,hi,1,v=>sg(v,0)),w=(c.x1-c.x0)/B.length;
B.forEach((b,i)=>{const xx=c.x0+i*w+w*.18,bw=w*.64,y0=y(0),yv=y(b.mean),foc=b.bucket==">= 5";E("rect",{x:xx,y:Math.min(y0,yv),width:bw,height:Math.max(1,Math.abs(yv-y0)),fill:foc?"var(--s2)":"var(--neu)"},c.s);
if(b.ci[0]!=null){E("line",{x1:xx+bw/2,x2:xx+bw/2,y1:y(b.ci[0]),y2:y(b.ci[1]),stroke:"#ddd","stroke-width":1.5},c.s);[b.ci[0],b.ci[1]].forEach(v=>E("line",{x1:xx+bw/2-4,x2:xx+bw/2+4,y1:y(v),y2:y(v),stroke:"#ddd","stroke-width":1.5},c.s))}
E("text",{x:xx+bw/2,y:c.y0+14,"text-anchor":"middle"},c.s,b.bucket);E("text",{x:xx+bw/2,y:c.y0+28,"text-anchor":"middle",style:"fill:#6d6d6d"},c.s,b.n+" days");
if(foc)E("text",{x:xx+bw/2,y:yv+14,"text-anchor":"middle",style:"fill:#fff"},c.s,sg(b.mean));
T(E("rect",{x:c.x0+i*w,y:c.y1,width:w,height:c.y0-c.y1,fill:"transparent"},c.s),`Overnight gap ${b.bucket} %\n${b.n} mornings\nMean ${sg(b.mean)} %  (${cin(b.ci)})\nMedian ${sg(b.median)} %\nBrent lower at 17:00: ${pc(b.share_down)}`)});
E("text",{x:c.x0,y:c.H-4},c.s,"overnight move in %, with the number of days in each group");
el.insertAdjacentHTML("beforeend",`<p class="note">The bar next to it (jumps of 3 to 5 %) points slightly up, not down. A real effect would normally grow step by step, so this sharp edge is a reason for caution.</p>`)})();

/* ---------- path */
(function(){const el=$("path");el.innerHTML=`<h2>Brent after 09:00 on the ${R.path.each.length} traded signal days <em>% against the 09:00 price</em></h2><div class="leg"><span><i style="background:var(--s1)"></i>mean of signal days</span><span><i style="background:#1d3552;height:9px"></i>middle half of signal days</span><span><i style="background:var(--neu)"></i>mean of all ${R.days} days</span></div>`;
const p=R.path,c=chart(el,700,300,{l:40,r:54,t:18,b:30}),lo=-9,hi=5,y=axY(c,lo,hi,2,v=>sg(v,0)),x=i=>c.x0+i/8*(c.x1-c.x0),L=a=>a.map((v,i)=>(i?"L":"M")+x(i).toFixed(1)+" "+y(v).toFixed(1)).join("");
E("path",{d:L(p.signal_hi)+p.signal_lo.map((v,i)=>"L"+x(8-i).toFixed(1)+" "+y(p.signal_lo[8-i]).toFixed(1)).join("")+"Z",fill:"#1d3552"},c.s);
p.each.forEach(a=>E("path",{d:L(a),fill:"none",stroke:"#2b4a6e","stroke-width":1},c.s));E("path",{d:L(p.all_mean),fill:"none",stroke:"var(--neu)","stroke-width":2},c.s);E("path",{d:L(p.signal_mean),fill:"none",stroke:"var(--s1)","stroke-width":2.5},c.s);
p.hours.forEach((h,i)=>{E("text",{x:x(i),y:c.y0+15,"text-anchor":"middle"},c.s,h+":00");T(E("rect",{x:x(i)-(c.x1-c.x0)/16,y:c.y1,width:(c.x1-c.x0)/8,height:c.y0-c.y1,fill:"transparent"},c.s),`${h}:00 Berlin\nSignal days, mean ${sg(p.signal_mean[i])} %\nMiddle half ${sg(p.signal_lo[i])} to ${sg(p.signal_hi[i])} %\nRange ${sg(p.signal_min[i])} to ${sg(p.signal_max[i])} %\nAll days, mean ${sg(p.all_mean[i])} %`)});
E("text",{x:c.x1+5,y:y(p.signal_mean[8])+4,style:"fill:#fff"},c.s,sg(p.signal_mean[8])+" %");E("text",{x:c.x1+5,y:y(p.all_mean[8])-3},c.s,"all days");
el.insertAdjacentHTML("beforeend",`<p class="note">The mean drifts little until early afternoon and drops late. The worst rise against the position inside a trade was ${sg(Math.max(...S.trades_list.filter(t=>t.max_up!=null).map(t=>t.max_up)))} %; the 6 % emergency stop was never reached.</p>`)})();

/* ---------- ledger */
$("ledger").innerHTML=`<h2>All ${S.signals} signals <em>modelled 3x short, costs included</em></h2><div class="scroll"><table><tr><th class="l">Morning</th><th class="l">Kind</th><th>Gap %</th><th>Since settle %</th><th>Max against %</th><th>Position %</th><th>Product %</th><th>R</th><th class="l">Status</th></tr>
${S.trades_list.map(t=>`<tr><td class="l">${dd(t.date)}</td><td class="l dim">${t.weekend?"weekend":"night"}</td><td>${sg(t.gap)}</td><td>${sg(t.since_settle)}</td><td>${t.max_up==null?"":sg(t.max_up)}</td><td>${t.pos==null?"":f(t.pos,1)}</td><td class="${cls(t.net)}">${t.net==null?"":sg(t.net)}</td><td class="${cls(t.r)}">${t.r==null?"":sg(t.r,3)}</td><td class="l ${t.status=="closed"?"":"dim"}">${t.status=="closed"?"traded":t.status.replace("_"," ")}</td></tr>`).join("")}
<tr class="hl"><td class="l" colspan="6">Mean of the ${S.trades} trades (95 % interval ${cin(S.mean_ci)} %)</td><td>${sg(S.mean_net)}</td><td>${sg(S.mean_r,3)}</td><td class="l">account ${sg(S.account_pct,1)} %</td></tr></table></div>
<p class="note small">R is the result in units of the planned risk (2.5 % of the account at the 6 % stop). Position is the share of the account, sized so that the stop costs 1 R.</p>`;

/* ---------- scatter */
(function(){const el=$("scatter");el.innerHTML=`<h2>Every gap of 1.5 % or more <em>overnight gap against the same day's move, %</em></h2><div class="leg"><span><i style="background:var(--s2);height:8px;width:8px;border-radius:50%"></i>gap of 5 % or more</span><span><i style="background:var(--neu);height:8px;width:8px;border-radius:50%"></i>smaller gaps</span></div>`;
const c=chart(el,600,330,{l:40,r:12,t:18,b:34}),xl=-14,xh=20,lo=-12,hi=10,y=axY(c,lo,hi,4,v=>sg(v,0)),x=v=>c.x0+(Math.max(xl,Math.min(xh,v))-xl)/(xh-xl)*(c.x1-c.x0);
for(let v=-10;v<=20;v+=5){E("line",{x1:x(v),x2:x(v),y1:c.y0,y2:c.y1,stroke:v==0?"#555":v==5?"#5a3a18":"#1c1c1c","stroke-dasharray":v==5?"4 3":""},c.s);E("text",{x:x(v),y:c.y0+15,"text-anchor":"middle"},c.s,sg(v,0))}
E("text",{x:x(5)+4,y:c.y1+10,style:"fill:#c98a3a"},c.s,"threshold");E("text",{x:c.x0,y:c.H-2},c.s,"overnight gap, %");
R.scatter.forEach(p=>{const foc=p[0]>=5,m=E("circle",{cx:x(p[0]),cy:y(Math.max(lo,Math.min(hi,p[1]))),r:foc?4.5:2.6,fill:foc?"var(--s2)":"var(--neu)","fill-opacity":foc?1:.55,stroke:"#000","stroke-width":foc?1.5:0},c.s);T(m,`${dd(p[2])}\nOvernight ${sg(p[0])} %\n09:00 to 17:00 ${sg(p[1])} %`)});
el.insertAdjacentHTML("beforeend",`<p class="note small">Across all ${R.regression.all.n} days the overnight gap explains ${pc(R.regression.all.r2,1)} of the day's move. Among rises of 2 % or more the slope is ${f(R.regression.up_gaps_2plus.slope)} (t ${f(R.regression.up_gaps_2plus.t,1)}, ${R.regression.up_gaps_2plus.n} days), driven by the few largest gaps.</p>`)})();

/* ---------- threshold / exit / stress */
const row=(a,x)=>`<tr class="${x.hl?"hl":""}"><td class="l">${a}</td><td>${x.trades}</td><td>${pc(x.hit)}</td><td class="${cls(x.mean_net)}">${sg(x.mean_net)}</td><td>${cin(x.ci,1)}</td><td>${sg(x.worst,1)}</td></tr>`,hd=`<tr><th class="l">%LAB%</th><th>Trades</th><th>Wins</th><th>Mean %</th><th>95 % interval</th><th>Worst %</th></tr>`;
$("thr").innerHTML=`<h2>Threshold</h2><div class="scroll"><table>${hd.replace("%LAB%","Gap at least")}${R.threshold.map(t=>row(f(t.thr,1)+" %",{...t,hl:t.thr==5})).join("")}</table></div><p class="note small">Below 4 % the rule loses money; from 4 % upward every setting is positive, on ever fewer trades.</p>`;
$("exit").innerHTML=`<h2>Exit and entry time</h2><div class="scroll"><table>${hd.replace("%LAB%","Exit, entry 09:00")}${R.exit_hour.map(t=>row(t.exit,{...t,hl:t.exit=="17:00"})).join("")}</table><table style="margin-top:10px">${hd.replace("%LAB%","Entry, exit 17:00")}${R.entry_hour.map(t=>row(t.entry,{...t,hl:t.entry=="09:00"})).join("")}</table></div><p class="note small">The original script ignored its exit-time setting; that is fixed here, which is how the dependence on 17:00 became visible.</p>`;
$("stress").innerHTML=`<h2>Costs and product tracking</h2><div class="scroll"><table><tr><th class="l">Round-trip spread</th><th>Mean %</th><th>Wins</th></tr>${R.spread.map(s=>`<tr class="${s.spread==.35?"hl":""}"><td class="l">${f(s.spread)} %</td><td class="${cls(s.mean_net)}">${sg(s.mean_net)}</td><td>${pc(s.hit)}</td></tr>`).join("")}</table>
<table style="margin-top:10px"><tr><th class="l">Share of the modelled move the product delivers</th><th>Mean %</th><th>Wins</th></tr>${R.basis_haircut.map(s=>`<tr class="${s.capture==1?"hl":""}"><td class="l">${pc(s.capture)}</td><td class="${cls(s.mean_net)}">${sg(s.mean_net)}</td><td>${pc(s.hit)}</td></tr>`).join("")}</table>
<table style="margin-top:10px"><tr><th class="l">Emergency stop</th><th>Trades</th><th>Mean %</th><th>Mean R</th></tr>${R.stop.map(s=>`<tr class="${s.stop==6?"hl":""}"><td class="l">${s.stop=="none"?"none":"+"+s.stop+" %"}</td><td>${s.trades}</td><td class="${cls(s.mean_net)}">${sg(s.mean_net)}</td><td>${sg(s.mean_r,3)}</td></tr>`).join("")}</table></div>`;

/* ---------- out of sample, rates */
$("oos").innerHTML=`<h2>Sub-samples</h2><div class="scroll"><table><tr><th class="l">Slice</th><th>Trades</th><th>Wins</th><th>Mean %</th></tr>
<tr><td class="l">First half, to ${dd(R.halves.split)}</td><td>${R.halves.first.trades}</td><td>${pc(R.halves.first.hit)}</td><td class="${cls(R.halves.first.mean_net)}">${sg(R.halves.first.mean_net)}</td></tr>
<tr><td class="l">Second half</td><td>${R.halves.second.trades}</td><td>${pc(R.halves.second.hit)}</td><td class="${cls(R.halves.second.mean_net)}">${sg(R.halves.second.mean_net)}</td></tr>
<tr><td class="l">Threshold picked on the first half (${R.halves.walk_forward.threshold_chosen_on_first_half} %), applied to the second</td><td>${R.halves.walk_forward.second.trades}</td><td>${pc(R.halves.walk_forward.second.hit)}</td><td class="${cls(R.halves.walk_forward.second.mean_net)}">${sg(R.halves.walk_forward.second.mean_net)}</td></tr>
${Object.entries(R.by_kind).map(([k,v])=>`<tr><td class="l">${k[0].toUpperCase()+k.slice(1)}</td><td>${v.trades}</td><td>${pc(v.hit)}</td><td class="${cls(v.mean_net)}">${sg(v.mean_net)}</td></tr>`).join("")}
${R.by_year.map(v=>`<tr><td class="l">${v.year}</td><td>${v.trades}</td><td>${pc(v.hit)}</td><td class="${cls(v.mean_net)}">${sg(v.mean_net)}</td></tr>`).join("")}
<tr><td class="l">Without the restrike filter</td><td>${R.filters.no_restrike_skip.trades}</td><td>${pc(R.filters.no_restrike_skip.hit)}</td><td class="${cls(R.filters.no_restrike_skip.mean_net)}">${sg(R.filters.no_restrike_skip.mean_net)}</td></tr>
<tr><td class="l">Without the 3-session cooldown</td><td>${R.filters.no_cooldown.trades}</td><td>${pc(R.filters.no_cooldown.hit)}</td><td class="${cls(R.filters.no_cooldown.mean_net)}">${sg(R.filters.no_cooldown.mean_net)}</td></tr></table></div>
<p class="note small">The walk-forward row is weak evidence: the first half holds only ${R.halves.first.trades} trades, and the threshold it picks is the one the rule already uses. Years without a row had no trade.</p>`;
$("rates").innerHTML=`<h2>How often the rule fires <em>share of mornings with a gap of 5 % or more</em></h2><div class="scroll"><table><tr><th class="l">Volatility regime (mean absolute gap, 10 sessions)</th><th>Mornings</th><th>Signals</th><th>Rate</th><th>95 % interval</th></tr>
${R.rate.by_regime.map(r=>`<tr class="${r.regime==N.regime?"hl":""}"><td class="l">${r.regime[0].toUpperCase()+r.regime.slice(1)}, ${f(r.lo)} to ${r.hi>50?"above":f(r.hi)} %</td><td>${r.days}</td><td>${r.signals}</td><td>${pc(r.rate,1)}</td><td>${ci(r.ci,1)}</td></tr>`).join("")}</table>
<table style="margin-top:10px"><tr><th class="l">Regime and weekday</th><th>Mornings</th><th>Signals</th><th>Rate</th><th>95 % interval</th></tr>${R.rate.cross.map(r=>`<tr><td class="l">${r.regime[0].toUpperCase()+r.regime.slice(1)}, ${r.kind}</td><td>${r.days}</td><td>${r.signals}</td><td>${pc(r.rate,1)}</td><td>${ci(r.ci,1)}</td></tr>`).join("")}</table>
<table style="margin-top:10px"><tr><th class="l">Weekday</th>${R.rate.by_weekday.map(w=>`<th>${w.day}</th>`).join("")}</tr><tr><td class="l">Signals / mornings</td>${R.rate.by_weekday.map(w=>`<td>${w.signals} / ${w.days}</td>`).join("")}</tr><tr><td class="l">Rate</td>${R.rate.by_weekday.map(w=>`<td>${pc(w.rate,1)}</td>`).join("")}</tr></table></div>`;

/* ---------- method */
$("method").innerHTML=`<h2>Method and sources</h2><div class="verdict"><div><ul>
<li><b>Data:</b> ${R.data.candles.toLocaleString("en")} hourly candles, ${R.data.first} to ${R.data.last} UTC. ${R.data.source}.</li>
<li><b>Rule:</b> open of the 09:00 Berlin candle at least 5 % above the open of the 17:00 candle of the previous session. Enter the 3x short at 09:00, leave at 17:00, emergency stop 6 % above entry, three-session cooldown, no entry after a restrike.</li>
<li><b>Product model:</b> daily reset at the 19:30 London settlement, restrike at a 20 % adverse move, 0.35 % round-trip spread, EUR 1 commission per side on a EUR 10,000 account, carry 0.011 % a day.</li>
<li><b>Intervals:</b> means by bootstrap (20,000 resamples), rates by Wilson score.</li></ul></div><div><ul>
<li><b>Random-day test:</b> 40,000 draws of ${S.trades} random trading days, same trade, same costs.</li>
<li><b>Regime:</b> mean absolute overnight gap of the previous 10 sessions, known the evening before; cut at the 50th, 80th and 95th percentile of the sample.</li>
<li><b>Not tested:</b> real product quotes, fills at 09:00, effects of dated Fed or OPEC+ meetings, holiday sessions.</li>
<li><b>Reproduce:</b> <span style="font-family:var(--mono)">python update_data.py; python research/study.py; python build_dashboard.py</span></li></ul></div></div>`;
(function(){const el=$("clock");if(!el)return;const tick=()=>{const now=new Date(),b=new Date(now.toLocaleString("en-US",{timeZone:"Europe/Berlin"}));let n=new Date(b);n.setHours(9,0,0,0);if(b>=n)n.setDate(n.getDate()+1);while(n.getDay()==0||n.getDay()==6)n.setDate(n.getDate()+1);const s=Math.max(0,Math.floor((n-b)/1000)),h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60;el.textContent=b.toLocaleTimeString("de-DE")+" BERLIN  |  NEXT CHECK IN "+h+"h "+String(m).padStart(2,"0")+"m "+String(x).padStart(2,"0")+"s"};tick();setInterval(tick,1000);if(location.protocol.startsWith("http"))setInterval(()=>fetch(location.href,{cache:"no-store"}).then(r=>r.text()).then(t=>{const m=t.match(/"built":"([^"]+)"/);if(m&&m[1]!=P.built)location.reload()}).catch(()=>{}),60000)})();
$("foot").innerHTML=`Built ${P.built}. Research and backtest only: no orders are placed, nothing here is investment advice or a recommendation to trade, and past results do not predict future ones. Leveraged products can lose most of their value within a day.`;
</script></body></html>"""
(ROOT / "docs").mkdir(exist_ok=True)
(ROOT / "docs" / "index.html").write_text(HTML.replace("__DATA__", json.dumps(PAGE, separators=(",", ":"))), encoding="utf-8")
print("docs/index.html", round((ROOT / "docs" / "index.html").stat().st_size / 1024), "KB,", len(sessions), "sessions from", sessions[0]["date"])
