"""Extend data/brent_1h.csv with the newest Brent candles from the public Dukascopy feed (BRENTCMDUSD, bid).
The feed's one-minute day files are aggregated to hourly candles; the last stored day is fetched again as a check."""
import lzma, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd
import s1
HERE = Path(__file__).resolve().parent; CSV = HERE / "data" / "brent_1h.csv"
URL = "https://datafeed.dukascopy.com/datafeed/BRENTCMDUSD/{y}/{m:02d}/{d:02d}/BID_candles_min_1.bi5"

def day(ts: pd.Timestamp):
    r = subprocess.run(["curl", "-s", "-f", "-A", "Mozilla/5.0", "--max-time", "40", URL.format(y=ts.year, m=ts.month - 1, d=ts.day)], capture_output=True)
    if r.returncode or not r.stdout: return None
    a = np.frombuffer(lzma.decompress(r.stdout), dtype=s1.DUKA_DT)
    df = pd.DataFrame({"open": a["o"] / 1000, "high": a["h"] / 1000, "low": a["l"] / 1000, "close": a["c"] / 1000, "vol": a["v"].astype(float)},
                      index=ts.normalize() + pd.to_timedelta(a["t"].astype("int64"), unit="s"))
    df = df[df["vol"] > 0]
    if df.empty: return None
    return df.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()

old = s1.load_csv(CSV); last = old.index[-1].tz_localize(None); today = pd.Timestamp.now(tz="UTC").tz_localize(None)
frames = [f for f in (day(d) for d in pd.date_range(last.normalize(), today.normalize(), freq="D")) if f is not None]
if not frames: sys.exit("The feed returned no data; file left unchanged.")
new = pd.concat(frames); new.index = new.index.tz_localize("UTC")
both = old.index.intersection(new.index)
if len(both):
    d = (old.loc[both] / new.loc[both] - 1).abs().max().max(); print(f"check on {len(both)} stored candles of the last stored day: largest difference {d:.4%}")
    if d > 0.002: sys.exit("Fetched candles do not match the stored ones; file left unchanged.")
add = new[new.index > old.index[-1]]
# the current hour is still forming: keep only completed candles
add = add[add.index + pd.Timedelta(hours=1) <= pd.Timestamp.now(tz="UTC")]
if len(add):
    out = pd.concat([old, add]); out.index = out.index.tz_localize(None); out.index.name = "time"; out.round(3).to_csv(CSV)
print(f"added {len(add)} candles; data now ends {(add.index[-1] if len(add) else old.index[-1])}")
