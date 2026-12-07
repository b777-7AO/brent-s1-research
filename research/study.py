"""S1 Overnight-Spike-Fade: full study on the hourly Brent data. Writes research/results.json (read by the dashboard).
Every number on the dashboard comes from this file. Research code, not investment advice."""
import json, sys, math
from dataclasses import replace
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import s1
RNG = np.random.default_rng(7); CFG = s1.Cfg(); R = {}
h = s1.load_csv(ROOT / "data" / "brent_1h.csv")
o, hi, lo, c = (h[k].to_numpy() for k in ("open", "high", "low", "close"))
ber = h.index.tz_convert("Europe/Berlin")
R["data"] = dict(first=str(h.index[0])[:16], last=str(h.index[-1])[:16], candles=int(len(h)), source="Dukascopy BRENTCMDUSD, hourly bid candles (front-month CFD)")

def boot_mean(x, n=20000):
    x = np.asarray(x, float)
    if len(x) < 2: return [None, None, None]
    m = RNG.choice(x, (n, len(x))).mean(1); return [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5)), float((m <= 0).mean())]
def wilson(k, n, z=1.96):
    if n == 0: return [None, None]
    p = k / n; d = 1 + z * z / n; ctr = (p + z * z / (2 * n)) / d; hw = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d; return [max(0, ctr - hw), min(1, ctr + hw)]

# ---------------------------------------------------------------- one row per trading day
rs = s1.reset_flags(h.index); nav_ref, px_ref, n_restr = s1.etc_nav_path(o, hi, lo, c, rs, -3.0, CFG.restrike)
nav_at = lambda i, px: nav_ref[i] * max(0.0, 1 - 3.0 * (px / px_ref[i] - 1))
b9, b17, _bx = s1.map_berlin_bars(h, CFG); dates = sorted(b9); rows = []
for k in range(1, len(dates)):
    d, dp = dates[k], dates[k - 1]
    if dp not in b17 or d not in b17 or b17[d] <= b9[d]: continue
    i0, i9, i17 = b17[dp], b9[d], b17[d]
    gap = o[i9] / o[i0] - 1; intr = o[i17] / o[i9] - 1
    half = CFG.spread_rt / 2; buy = nav_at(i9, o[i9]) * (1 + half); sell = nav_at(i17, o[i17]) * (1 - half)
    etc = sell / buy - 1 - CFG.carry_per_day * 8.5 / 24 if buy > 0 else np.nan
    path = [o[j] / o[i9] - 1 for j in range(i9, i17 + 1)]
    rows.append(dict(date=str(d), dow=pd.Timestamp(d).dayofweek, weekend=(pd.Timestamp(d) - pd.Timestamp(dp)).days >= 3, gap=gap, intraday=intr,
                     max_up=hi[i9:i17].max() / o[i9] - 1, max_dn=lo[i9:i17].min() / o[i9] - 1, etc_short_net=etc, path=path, year=pd.Timestamp(d).year))
D = pd.DataFrame(rows); D["date"] = pd.to_datetime(D["date"])
# trailing volatility known the evening before: mean absolute overnight gap of the previous 10 trading days
D["vol10"] = D["gap"].abs().rolling(10).mean().shift(1); D["absgap_prev"] = D["gap"].abs().shift(1)
R["days"] = int(len(D))

# ---------------------------------------------------------------- 1. the rule as specified (reproduction)
t, eq = s1.evaluate(h, replace(CFG), start=None)
cl = t[t.status == "closed"].copy(); cl["net"] = cl.net_etc_ret_pct.astype(float); cl["r"] = cl.r_multiple.astype(float)
ci = boot_mean(cl.net); ci_r = boot_mean(cl.r); wins = int((cl.net > 0).sum())
R["s1"] = dict(signals=int(len(t)), trades=int(len(cl)), skips=int(t.status.str.endswith("skip").sum()), wins=wins, hit=wins / len(cl), hit_ci=wilson(wins, len(cl)),
               mean_net=float(cl.net.mean()), median_net=float(cl.net.median()), mean_ci=ci[:2], p_boot=ci[2], mean_r=float(cl.r.mean()), mean_r_ci=ci_r[:2],
               t_stat=float(cl.net.mean() / (cl.net.std(ddof=1) / math.sqrt(len(cl)))), worst=float(cl.net.min()), best=float(cl.net.max()), account_pct=float(100 * (eq / CFG.equity - 1)),
               trades_list=[dict(id=r.signal_id, date=r.trade_date, status=r.status, gap=float(r.overnight_gap_pct), since_settle=float(r.move_since_settle_pct),
                                 net=None if r.status != "closed" else float(r.net_etc_ret_pct), r=None if r.status != "closed" else float(r.r_multiple),
                                 max_up=None if r.status != "closed" else float(r.max_intraday_up_pct), pos=None if r.status != "closed" else float(r.position_pct),
                                 weekend=bool(D.loc[D.date == r.trade_date, "weekend"].iloc[0]) if (D.date == r.trade_date).any() else None) for r in t.itertuples()])
# leave-one-out and best-trade dependence
srt = cl.net.sort_values(ascending=False).to_numpy()
R["s1"]["without_best"] = float(srt[1:].mean()); R["s1"]["without_best2"] = float(srt[2:].mean()); R["s1"]["without_best3"] = float(srt[3:].mean())
# random-day benchmark: the same number of trades on random days, 3x short 09:00 to 17:00, same costs
pool = D.etc_short_net.dropna().to_numpy() * 100; sims = RNG.choice(pool, (40000, len(cl))).mean(1)
R["s1"]["random_days"] = dict(mean_all_days=float(pool.mean()), share_random_at_least_as_good=float((sims >= cl.net.mean()).mean()), p95=float(np.percentile(sims, 95)), p99=float(np.percentile(sims, 99)))

# ---------------------------------------------------------------- 2. does the fade exist in general? intraday move by size of the overnight gap
edges = [-1, -.05, -.03, -.02, -.01, 0, .01, .02, .03, .05, 1]; labels = ["<= -5", "-5 to -3", "-3 to -2", "-2 to -1", "-1 to 0", "0 to 1", "1 to 2", "2 to 3", "3 to 5", ">= 5"]
bk = []
for a, b, lab in zip(edges[:-1], edges[1:], labels):
    s = D[(D.gap >= a) & (D.gap < b)]; x = s.intraday * 100; ci = boot_mean(x) if len(s) > 1 else [None, None, None]; dn = int((x < 0).sum())
    bk.append(dict(bucket=lab, n=int(len(s)), mean=float(x.mean()) if len(s) else None, median=float(x.median()) if len(s) else None, ci=ci[:2], share_down=dn / len(s) if len(s) else None, share_down_ci=wilson(dn, len(s)),
                   mean_max_up=float(s.max_up.mean() * 100) if len(s) else None))
R["buckets"] = bk
x, y = D.gap.to_numpy() * 100, D.intraday.to_numpy() * 100
def ols(x, y):
    X = np.c_[np.ones(len(x)), x]; b, *_ = np.linalg.lstsq(X, y, rcond=None); res = y - X @ b; s2 = res @ res / (len(x) - 2); se = math.sqrt(s2 / ((x - x.mean()) ** 2).sum())
    return dict(n=int(len(x)), intercept=float(b[0]), slope=float(b[1]), t=float(b[1] / se), r2=float(1 - (res @ res) / ((y - y.mean()) ** 2).sum()))
R["regression"] = dict(all=ols(x, y), up_gaps_2plus=ols(x[x >= 2], y[x >= 2]), abs_gaps_2plus=ols(x[np.abs(x) >= 2], y[np.abs(x) >= 2]))
R["scatter"] = [[round(float(a), 3), round(float(b), 3), str(dd)[:10]] for a, b, dd in zip(x, y, D.date) if abs(a) >= 1.5]

# ---------------------------------------------------------------- 3. robustness: threshold, exit hour, stop, costs
def run(cfg, start=None, end=None):
    hh = h if end is None else h[h.index < end]; tt, e = s1.evaluate(hh, cfg, start=start); c_ = tt[tt.status == "closed"]; n_ = c_.net_etc_ret_pct.astype(float)
    return dict(trades=int(len(c_)), hit=float((n_ > 0).mean()) if len(c_) else None, mean_net=float(n_.mean()) if len(c_) else None, mean_r=float(c_.r_multiple.astype(float).mean()) if len(c_) else None,
                worst=float(n_.min()) if len(c_) else None, account=float(100 * (e / cfg.equity - 1)), ci=boot_mean(n_, 5000)[:2] if len(c_) > 1 else [None, None])
R["threshold"] = [dict(thr=th, **run(replace(CFG, min_gap=th / 100))) for th in (2, 2.5, 3, 3.5, 4, 4.5, 5, 5.5, 6, 7, 8)]
R["exit_hour"] = [dict(exit=e, **run(replace(CFG, exit_hhmm=e))) for e in ("11:00", "13:00", "15:00", "17:00", "19:00", "21:00")]
R["entry_hour"] = [dict(entry=e, **run(replace(CFG, entry_hhmm=e))) for e in ("08:00", "09:00", "10:00", "11:00")]
R["stop"] = [dict(stop=("none" if s_ is None else int(s_ * 100)), **run(replace(CFG, stop=s_, sizing_stop=s_ or .06))) for s_ in (None, .03, .04, .05, .06, .07)]
R["spread"] = [dict(spread=sp, **run(replace(CFG, spread_rt=sp / 100))) for sp in (0.0, .35, .6, 1.0, 1.5)]
R["filters"] = dict(no_restrike_skip=run(replace(CFG, restrike_skip=False)), no_cooldown=run(replace(CFG, cooldown=0)))
grid = []
for th in (3, 4, 5, 6, 7):
    for e in ("13:00", "15:00", "17:00", "19:00"):
        r_ = run(replace(CFG, min_gap=th / 100, exit_hhmm=e)); grid.append(dict(thr=th, exit=e, mean_net=r_["mean_net"], trades=r_["trades"], mean_r=r_["mean_r"]))
R["grid"] = grid; R["grid_positive_share"] = float(np.mean([g["mean_net"] > 0 for g in grid if g["mean_net"] is not None]))
# the product follows the second-month contract and has moved less than the front-month model: haircut scenarios on the gross move
gross = cl.net + 100 * CFG.spread_rt; R["basis_haircut"] = [dict(capture=k, mean_net=float((gross * k - 100 * CFG.spread_rt).mean()), hit=float(((gross * k - 100 * CFG.spread_rt) > 0).mean())) for k in (1.0, .9, .75, .6, .5)]

# ---------------------------------------------------------------- 4. sub-samples and out-of-sample
sub = {}
for name, m in (("weekend gap (Monday open)", cl.trade_date.isin(D[D.weekend].date.dt.strftime("%Y-%m-%d"))), ("weekday night", ~cl.trade_date.isin(D[D.weekend].date.dt.strftime("%Y-%m-%d")))):
    s = cl[m].net; sub[name] = dict(trades=int(len(s)), mean_net=float(s.mean()) if len(s) else None, hit=float((s > 0).mean()) if len(s) else None, ci=boot_mean(s, 5000)[:2] if len(s) > 1 else [None, None])
R["by_kind"] = sub
R["by_year"] = [dict(year=int(y_), trades=int(len(g)), mean_net=float(g.net.mean()), hit=float((g.net > 0).mean()), sum_r=float(g.r.sum())) for y_, g in cl.groupby(cl.trade_date.str[:4])]
mid = h.index[0] + (h.index[-1] - h.index[0]) / 2; R["halves"] = dict(split=str(mid)[:10])
h1, h2 = h[h.index < mid], h[h.index >= mid]
def run_on(hh, cfg):
    tt, e = s1.evaluate(hh, cfg); c_ = tt[tt.status == "closed"]; n_ = c_.net_etc_ret_pct.astype(float)
    return dict(trades=int(len(c_)), mean_net=float(n_.mean()) if len(c_) else None, hit=float((n_ > 0).mean()) if len(c_) else None, mean_r=float(c_.r_multiple.astype(float).mean()) if len(c_) else None)
R["halves"]["first"] = run_on(h1, CFG); R["halves"]["second"] = run_on(h2, CFG)
best = max(((th, run_on(h1, replace(CFG, min_gap=th / 100))) for th in (3, 3.5, 4, 4.5, 5, 5.5, 6, 7)), key=lambda z: (z[1]["mean_r"] or -9) if z[1]["trades"] >= 3 else -9)
R["halves"]["walk_forward"] = dict(threshold_chosen_on_first_half=best[0], first=best[1], second=run_on(h2, replace(CFG, min_gap=best[0] / 100)))

# ---------------------------------------------------------------- 5. the mirror image (overnight falls) as a consistency check
dn = D[D.gap <= -.05]; R["mirror"] = dict(n=int(len(dn)), mean_intraday=float(dn.intraday.mean() * 100) if len(dn) else None, share_up=float((dn.intraday > 0).mean()) if len(dn) else None, ci=boot_mean(dn.intraday * 100)[:2] if len(dn) > 1 else [None, None])

# ---------------------------------------------------------------- 6. path after entry on signal days versus all days
sig_dates = set(cl.trade_date); P = np.array([p[:9] for p, d_ in zip(D.path, D.date.dt.strftime("%Y-%m-%d")) if d_ in sig_dates and len(p) >= 9]) * 100
A = np.array([p[:9] for p in D.path if len(p) >= 9]) * 100
R["path"] = dict(hours=["09", "10", "11", "12", "13", "14", "15", "16", "17"], signal_mean=P.mean(0).round(3).tolist(), signal_lo=np.percentile(P, 25, 0).round(3).tolist(), signal_hi=np.percentile(P, 75, 0).round(3).tolist(),
                 signal_min=P.min(0).round(3).tolist(), signal_max=P.max(0).round(3).tolist(), all_mean=A.mean(0).round(3).tolist(), each=P.round(3).tolist(), ids=[d_ for d_ in D.date.dt.strftime("%Y-%m-%d") if d_ in sig_dates])

# ---------------------------------------------------------------- 7. how often does a signal occur? base rates by regime and weekday (known the evening before)
D["sig"] = D.gap >= CFG.min_gap; base = float(D.sig.mean()); R["rate"] = dict(overall=base, n=int(D.sig.sum()), days=int(len(D)), ci=wilson(int(D.sig.sum()), len(D)))
q = D.vol10.quantile([.5, .8, .9, .95]).to_dict(); R["rate"]["vol_quantiles"] = {str(k): float(v * 100) for k, v in q.items()}
reg = []
for lab, a, b in (("calm (lower half)", 0, q[.5]), ("raised (50th to 80th pct)", q[.5], q[.8]), ("high (80th to 95th pct)", q[.8], q[.95]), ("extreme (top 5 %)", q[.95], 9)):
    s = D[(D.vol10 >= a) & (D.vol10 < b)]; k_ = int(s.sig.sum()); reg.append(dict(regime=lab, days=int(len(s)), signals=k_, rate=k_ / len(s) if len(s) else None, ci=wilson(k_, len(s)), lo=float(a * 100), hi=float(min(b, 9) * 100)))
R["rate"]["by_regime"] = reg
R["rate"]["by_weekday"] = [dict(day=n_, days=int((D.dow == i).sum()), signals=int(D[D.dow == i].sig.sum()), rate=float(D[D.dow == i].sig.mean()), ci=wilson(int(D[D.dow == i].sig.sum()), int((D.dow == i).sum()))) for i, n_ in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri"))]
cross = []
for lab, a, b in (("calm or raised", 0, q[.8]), ("high or extreme", q[.8], 9)):
    for wk in (True, False):
        s = D[(D.vol10 >= a) & (D.vol10 < b) & (D.weekend == wk)]; k_ = int(s.sig.sum()); cross.append(dict(regime=lab, kind="Monday (weekend gap)" if wk else "Tuesday to Friday", days=int(len(s)), signals=k_, rate=k_ / len(s) if len(s) else None, ci=wilson(k_, len(s))))
R["rate"]["cross"] = cross
# clustering: after a signal, how often is there another within 5 and 10 trading days?
idx = np.where(D.sig)[0]; R["rate"]["cluster"] = dict(within5=float(np.mean([D.sig.iloc[i + 1:i + 6].any() for i in idx])), within10=float(np.mean([D.sig.iloc[i + 1:i + 11].any() for i in idx])), base5=float(1 - (1 - base) ** 5), base10=float(1 - (1 - base) ** 10))
# near misses the same morning: gaps of 3 to 5 %
R["rate"]["near"] = dict(gap3=int((D.gap >= .03).sum()), gap4=int((D.gap >= .04).sum()), gap5=int((D.gap >= .05).sum()))
# weekly EIA stock report: Wednesday 16:30 Berlin, inside an open trade. Size of the 16:00 candle on Wednesdays versus other days.
e16 = {}
for i, (d_, t_, w_) in enumerate(zip(ber.date, ber.strftime("%H:%M"), ber.dayofweek)):
    if t_ == "16:00": e16.setdefault(w_, []).append((hi[i] - lo[i]) / o[i] * 100)
R["eia"] = dict(wed_range=float(np.mean(e16[2])), other_range=float(np.mean(sum([e16[k] for k in (0, 1, 3, 4)], []))), wed_p90=float(np.percentile(e16[2], 90)), other_p90=float(np.percentile(sum([e16[k] for k in (0, 1, 3, 4)], []), 90)), n_wed=len(e16[2]))

# ---------------------------------------------------------------- 8. where things stand now
last = D.iloc[-1]; R["now"] = dict(last_candle=str(h.index[-1].tz_convert("Europe/Berlin"))[:16], last_day=str(last.date)[:10], last_gap=float(last.gap * 100), last_intraday=float(last.intraday * 100), vol10=float(D.gap.abs().tail(10).mean() * 100),
                last_close=float(c[-1]), regime=next((r_["regime"] for r_ in reg if r_["lo"] <= D.gap.abs().tail(10).mean() * 100 < r_["hi"]), None),
                gaps10=[dict(date=str(d_)[:10], gap=round(float(g) * 100, 2)) for d_, g in zip(D.date.tail(15), D.gap.tail(15))])
cur = D.gap.abs().tail(10).mean(); cr = next(r_ for r_ in reg if r_["lo"] <= cur * 100 < r_["hi"]); R["now"]["rate_regime"] = cr["rate"]; R["now"]["rate_regime_ci"] = cr["ci"]
R["history_gaps"] = [[str(d_)[:10], round(float(g) * 100, 2)] for d_, g in zip(D.date, D.gap)]
R["price_daily"] = [[str(d_)[:10], round(float(p), 2)] for d_, p in h["close"].resample("1D").last().dropna().items()]
# trigger level for the next session and multi-day probabilities at the current regime's rate
i17_last = max(b17.values()); R["now"]["ref_1700_date"] = str(ber[i17_last].date()); R["now"]["ref_1700_px"] = float(o[i17_last]); R["now"]["trigger_px"] = float(o[i17_last] * (1 + CFG.min_gap))
p = R["now"]["rate_regime"]; lo_, hi_ = R["now"]["rate_regime_ci"]
R["now"]["horizon"] = [dict(days=n_, p=1 - (1 - p) ** n_, lo=1 - (1 - lo_) ** n_, hi=1 - (1 - hi_) ** n_, p_base=1 - (1 - base) ** n_) for n_ in (1, 5, 10, 20)]
# state of the two filters at the end of the data
last_set = np.where(rs)[0][-1]; R["now"]["restrike_since_settle"] = bool(n_restr[-1] > n_restr[last_set] or hi[last_set + 1:].max(initial=0) / c[last_set] - 1 >= CFG.restrike)
R["now"]["move_since_settle"] = float(100 * (c[-1] / c[last_set] - 1)); last_trade = pd.Timestamp(cl.trade_date.iloc[-1]); R["now"]["last_trade"] = str(last_trade)[:10]
R["now"]["sessions_since_trade"] = int((D.date > last_trade).sum()); R["now"]["cooldown_clear"] = bool((D.date > last_trade).sum() >= CFG.cooldown)
nxt = pd.Timestamp(R["now"]["last_day"]) + pd.offsets.BDay(1); R["now"]["next_session"] = str(nxt)[:10]; R["now"]["next_is_monday"] = bool(nxt.dayofweek == 0)
hi_reg = D.gap.abs().tail(10).mean() >= q[.8]; cx = next(x_ for x_ in cross if x_["regime"].startswith("high" if hi_reg else "calm") and x_["kind"].startswith("Monday" if nxt.dayofweek == 0 else "Tuesday")); R["now"]["next_p"] = cx["rate"]; R["now"]["next_p_ci"] = cx["ci"]; R["now"]["next_cell"] = cx["regime"] + ", " + cx["kind"]
# confirmation: given a signal, how often did the fade happen? (all 5 % gaps incl. skipped ones for the Brent move; trades for the product)
g5 = D[D.sig]; kd = int((g5.intraday < 0).sum()); R["confirm"] = dict(brent_down=kd, brent_n=int(len(g5)), brent_rate=kd / len(g5), brent_ci=wilson(kd, len(g5)), brent_mean=float(g5.intraday.mean() * 100),
    trade_win=wins, trade_n=int(len(cl)), trade_rate=wins / len(cl), trade_ci=wilson(wins, len(cl)), posterior_mean=(wins + 1) / (len(cl) + 2), stop_hits=int((cl.exit_reason == "Notfall-Stop").sum()),
    worse_than_3pct_up=int((cl.max_intraday_up_pct.astype(float) >= 3).sum()), mean_max_up=float(cl.max_intraday_up_pct.astype(float).mean()))
json.dump(R, open(ROOT / "research" / "results.json", "w"), indent=1)
# ---------------------------------------------------------------- console summary
S = R["s1"]; print(f"data {R['data']['first']} to {R['data']['last']} | {R['days']} trading days")
print(f"S1: {S['trades']} trades, hit {S['hit']:.0%} (95 % CI {S['hit_ci'][0]:.0%} to {S['hit_ci'][1]:.0%}), mean net {S['mean_net']:.2f} % (CI {S['mean_ci'][0]:.2f} to {S['mean_ci'][1]:.2f}), bootstrap share <= 0: {S['p_boot']:.3f}, t {S['t_stat']:.2f}")
print(f"   without best 1/2/3 trades: {S['without_best']:.2f} / {S['without_best2']:.2f} / {S['without_best3']:.2f} | random days: all-day mean {S['random_days']['mean_all_days']:.3f} %, share of random draws as good: {S['random_days']['share_random_at_least_as_good']:.4f}")
print("buckets:"); [print(f"   {b['bucket']:>9}: n {b['n']:4d}  mean {b['mean']:+.2f}  CI [{b['ci'][0] if b['ci'][0] is None else round(b['ci'][0], 2)}, {b['ci'][1] if b['ci'][1] is None else round(b['ci'][1], 2)}]  down {b['share_down']:.0%}") for b in bk if b['n']]
print("regression", R["regression"]); print("threshold:"); [print("  ", x_) for x_ in R["threshold"]]; print("exit:"); [print("  ", x_) for x_ in R["exit_hour"]]
print("spread", [(x_["spread"], round(x_["mean_net"], 2)) for x_ in R["spread"]], "| haircut", [(x_["capture"], round(x_["mean_net"], 2), round(x_["hit"], 2)) for x_ in R["basis_haircut"]])
print("kind", R["by_kind"]); print("year", R["by_year"]); print("halves", R["halves"]); print("mirror", R["mirror"]); print("grid positive share", R["grid_positive_share"])
print("rate", {k: v for k, v in R["rate"].items() if k not in ("by_regime", "by_weekday", "cross")}); [print("  ", x_) for x_ in reg]; [print("  ", x_) for x_ in R["rate"]["by_weekday"]]; [print("  ", x_) for x_ in cross]
print("eia", R["eia"]); print("now", {k: v for k, v in R["now"].items() if k != "gaps10"})
