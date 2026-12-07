"""Morning check on current prices. The study data (Dukascopy) can lag by days, so the current state is read from
Yahoo's Brent front-month future BZ=F (hourly, about 10 minutes delayed). Writes research/live.json."""
import json, subprocess, sys, datetime
from pathlib import Path
import pandas as pd
import s1
HERE = Path(__file__).resolve().parent
URL = "https://query1.finance.yahoo.com/v8/finance/chart/BZ=F?interval=1h&range=10d"

def fetch():
    r = subprocess.run(["curl", "-s", "-f", "-A", "Mozilla/5.0", "--max-time", "30", URL], capture_output=True)
    if r.returncode: return None, None
    res = json.loads(r.stdout)["chart"]["result"][0]; q = res["indicators"]["quote"][0]
    df = pd.DataFrame({k: q[k] for k in ("open", "high", "low", "close")}, index=pd.to_datetime(res["timestamp"], unit="s", utc=True)).dropna()
    df.index = df.index.floor("h"); df = df[~df.index.duplicated(keep="last")]
    return s1.clean(df), res["meta"].get("regularMarketPrice")

def main():
    df, px = fetch(); cfg = s1.Cfg(); now = pd.Timestamp.now(tz="Europe/Berlin")
    out = dict(checked=now.strftime("%Y-%m-%d %H:%M"), source="Yahoo BZ=F, hourly, about 10 minutes delayed", ok=False)
    if df is not None and len(df):
        ber = df.index.tz_convert("Europe/Berlin"); out.update(ok=True, last_price=float(px or df["close"].iloc[-1]), last_candle=ber[-1].strftime("%Y-%m-%d %H:%M"))
        p_prev, p_now, p_set, max_since = s1.live_prices(df, cfg)
        days = sorted({d for d, w in zip(ber.date, ber.dayofweek) if w < 5}); today = days[-1]
        i17 = [i for i, (d, t) in enumerate(zip(ber.date, ber.strftime("%H:%M"))) if t == cfg.prev_hhmm and pd.Timestamp(d).dayofweek < 5]
        if i17:
            ref = float(df["open"].iloc[i17[-1]]); out.update(ref_date=str(ber[i17[-1]].date()), ref_px=ref, trigger_px=ref * (1 + cfg.min_gap))
        if p_now is not None:
            gap = p_now / p_prev - 1
            # Guard against a broken reference price: if the 17:00 candle itself moved more than 3 % (as on 04.12.2026, when the
            # source switched contracts inside that hour), the gap is also measured from that candle's close. A signal counts as
            # confirmed only if both readings reach the threshold.
            prev_days = [d for d in days if d < today]; i_ref = next((i for i in reversed(range(len(ber))) if ber[i].date() == prev_days[-1] and ber[i].strftime("%H:%M") == cfg.prev_hhmm), None) if prev_days else None
            ref_close = float(df["close"].iloc[i_ref]) if i_ref is not None else p_prev
            ref_range = float(df["high"].iloc[i_ref] / df["low"].iloc[i_ref] - 1) if i_ref is not None else 0.0
            unstable = ref_range > 0.03; gap2 = p_now / ref_close - 1; restruck = bool((max_since / p_set - 1) >= cfg.restrike)
            raw = bool(gap >= cfg.min_gap and not restruck); confirmed = bool(raw and (not unstable or gap2 >= cfg.min_gap))
            out.update(session=str(today), prev_1700=p_prev, open_0900=p_now, gap_pct=100 * gap, settle=p_set, since_settle_pct=100 * (p_now / p_set - 1), restrike=restruck,
                       ref_candle_range_pct=100 * ref_range, ref_unstable=bool(unstable), gap_from_ref_close_pct=100 * gap2, raw_signal=raw, signal=confirmed,
                       status="signal" if confirmed else ("unconfirmed" if raw else ("restrike" if restruck and gap >= cfg.min_gap else "none")),
                       best_gap_pct=100 * (gap2 if unstable else gap))
        else:
            out.update(session=str(today), note="no 09:00 candle yet for this session")
    json.dump(out, open(HERE / "research" / "live.json", "w"), indent=1); print(json.dumps(out)); return out

if __name__ == "__main__":
    main()
