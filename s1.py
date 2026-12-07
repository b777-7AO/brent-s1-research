#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
S1 Overnight-Spike-Fade V2 - Shadow- & Alert-Skript fuer Oil Sentinel (nur Protokoll, KEINE Orders)

Regel
  Signal     : Brent steigt von 17:00 Berlin (Vortag) bis 09:00 Berlin (heute) um >= +5,0 %.
  Einstieg   : 3x Short ETC XS3306517098 um 09:00 Berlin (Xetra-Eroeffnung).
  Ausstieg   : 17:00 Berlin am selben Tag, vorher Notfall-Stop, wenn Brent >= Einstieg x (1 + stop).
  Skip       : (a) seit dem letzten Settlement (19:30 London) gab es bis 09:00 einen Restrike
                   (Brent >= +20 % ueber dem Settlement-Referenzkurs), z. B. 09.03.2026
               (b) Live: beobachteter ETC-Spread > 0,6 % (--spread). Historisch nicht pruefbar.
  Cooldown   : 3 Handelstage nach einem Einstieg.
  Position   : so gross, dass der Notfall-Stop (+6 % Brent) inkl. Kosten 2,5 % Kontorisiko kostet (= 1 R),
               hoechstens 25 % des Kontos.
               Verlust am Stop = L_eff x Stop + Spread, mit
               L_eff = 3 * (P_0900 / P_Settlement) / NAV_0900   (NAV seit Settlement normiert auf 1)

Aufruf
  python s1_overnight_spike_fade_v2.py --selftest
  python s1_overnight_spike_fade_v2.py --backtest                                    # nutzt Standard-CSV
  python s1_overnight_spike_fade_v2.py --check                                       # Morgen-Check (ab 09:15)
  python s1_overnight_spike_fade_v2.py --check --spread 0.0045                        # mit beobachtetem Spread

Datenquelle --check: Dukascopy (laufender Monat), sonst yfinance BZ=F 15m (pip install yfinance).
Yahoo-Futures sind ca. 10 Minuten verzoegert: Check fruehestens 09:12 Berlin starten.
Forschungscode, keine Anlageberatung.
"""
from __future__ import annotations

import argparse
import lzma
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

ISIN = "XS3306517098"
HERE = Path(__file__).resolve().parent
DEFAULT_CSV = HERE / "data" / "brent_1h.csv"
DEFAULT_LOG = HERE / "data" / "s1_shadow_log.csv"
DEFAULT_CACHE = HERE / "data" / "dukascopy_1h"
LOG_COLS = ["signal_id", "source", "data_source", "status", "prev_date", "trade_date", "prev_1700_px", "open_0900_px",
            "overnight_gap_pct", "settle_px", "move_since_settle_pct", "l_eff", "position_pct", "position_eur",
            "stop_px", "exit_px", "exit_reason", "max_intraday_up_pct", "net_etc_ret_pct", "pnl_eur", "r_multiple", "note"]


# =============================================================================== Konfiguration
@dataclass(frozen=True)
class Cfg:
    min_gap: float = 0.050
    cooldown: int = 3
    prev_hhmm: str = "17:00"
    entry_hhmm: str = "09:00"
    exit_hhmm: str = "17:00"
    stop: float | None = 0.06       # Notfall-Stop auf Brent ueber Einstieg; None = kein Stop
    sizing_stop: float = 0.06       # Stop-Abstand fuer die Positionsgroesse (bei stop=None trotzdem 6 %)
    stop_slippage: float = 0.001    # zusaetzlicher Abschlag bei Stop-Ausfuehrung (ETC)
    restrike: float = 0.20
    max_spread: float = 0.006
    spread_rt: float = 0.0035
    commission: float = 1.0
    carry_per_day: float = 0.00011
    equity: float = 10_000.0
    risk: float = 0.025             # 1 R
    max_weight: float = 0.25
    dynamic_size: bool = True
    restrike_skip: bool = True


# =============================================================================== Daten
DUKA_URL = "https://datafeed.dukascopy.com/datafeed/BRENTCMDUSD/{y}/{m:02d}/BID_candles_hour_1.bi5"
DUKA_DT = np.dtype([("t", ">u4"), ("o", ">u4"), ("c", ">u4"), ("l", ">u4"), ("h", ">u4"), ("v", ">f4")])


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df[["open", "high", "low", "close"]].astype(float)
    df = df[~df.index.duplicated(keep="last")].sort_index().dropna()
    return df[(df > 0).all(axis=1)]


def load_csv(path: str | Path) -> pd.DataFrame:
    p = Path(path)
    if not p.exists():
        sys.exit(f"CSV-Datei nicht gefunden: {p}")
    raw = pd.read_csv(p)
    raw.columns = [str(c).strip().lower() for c in raw.columns]
    tcol = next(c for c in raw.columns if c in ("time", "datetime", "date", "timestamp"))
    raw.index = pd.to_datetime(raw[tcol], utc=True)
    return clean(raw)


def _fetch(url: str, tries: int = 6):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
        except Exception:
            pass
        time.sleep(1.5 * (k + 1))
    return None


def load_dukascopy_recent(cache: Path, months: int = 2) -> pd.DataFrame | None:
    """Letzte Monate von Dukascopy (abgeschlossene aus dem Cache, laufender Monat frisch)."""
    cache.mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    frames = []
    for p in pd.period_range(now - pd.DateOffset(months=months), now, freq="M"):
        f = cache / f"brent_1h_{p.year}_{p.month:02d}.bi5"
        complete = p.end_time < now
        raw = f.read_bytes() if (f.exists() and complete) else _fetch(DUKA_URL.format(y=p.year, m=p.month - 1))
        if not raw:
            continue
        if complete and not f.exists():
            f.write_bytes(raw)
        a = np.frombuffer(lzma.decompress(raw), dtype=DUKA_DT)
        frames.append(pd.DataFrame({"open": a["o"] / 1000, "high": a["h"] / 1000, "low": a["l"] / 1000,
                                    "close": a["c"] / 1000, "vol": a["v"].astype(float)},
                                   index=p.start_time + pd.to_timedelta(a["t"].astype("int64"), unit="s")))
    if not frames:
        return None
    df = pd.concat(frames).sort_index()
    df = df[df["vol"] > 0].drop(columns="vol")
    df.index = df.index.tz_localize("UTC")
    return clean(df)


def load_yfinance(interval: str = "15m", period: str = "5d") -> pd.DataFrame | None:
    try:
        import yfinance as yf
    except ImportError:
        print("  yfinance fehlt: pip install yfinance")
        return None
    try:
        raw = yf.Ticker("BZ=F").history(interval=interval, period=period, auto_adjust=False, actions=False)
    except Exception as e:
        print(f"  yfinance-Fehler: {e}")
        return None
    if raw is None or raw.empty:
        return None
    raw = raw.rename(columns=str.lower)
    raw.index = pd.DatetimeIndex(raw.index).tz_convert("UTC")
    return clean(raw)


# =============================================================================== 3x-Short-ETC-Pfad
def reset_flags(index: pd.DatetimeIndex) -> np.ndarray:
    """Kerze, die 19:30 London enthaelt (Settlement / taeglicher Hebel-Reset)."""
    lon = index.tz_convert("Europe/London")
    m = np.asarray(lon.hour * 60 + lon.minute)
    step = int(round(pd.Series(index).diff().median().total_seconds() / 60)) if len(index) > 1 else 60
    return (m <= 19 * 60 + 30) & (m + step > 19 * 60 + 30) & np.asarray(lon.dayofweek < 5)


def etc_nav_path(o, h, l, c, reset, lev: float = -3.0, restrike: float = 0.20):
    """nav_ref/px_ref je Kerze (NAV-Wert fuer Kurs P: nav_ref*max(0,1+lev*(P/px_ref-1))),
    plus kumulierte Zahl der Restrikes bis einschliesslich Kerze i."""
    n = len(c)
    nav_ref, px_ref, n_restr = np.empty(n), np.empty(n), np.zeros(n, int)
    nav, ref, cnt = 1.0, o[0], 0
    for i in range(n):
        worst = l[i] if lev > 0 else h[i]
        while nav > 0 and (worst / ref - 1) * np.sign(lev) <= -restrike:
            nav *= max(0.0, 1 - abs(lev) * restrike)
            ref *= (1 - restrike) if lev > 0 else (1 + restrike)
            cnt += 1
        nav_ref[i], px_ref[i], n_restr[i] = nav, ref, cnt
        if reset[i]:
            nav, ref = nav * max(0.0, 1 + lev * (c[i] / ref - 1)), c[i]
    return nav_ref, px_ref, n_restr


def effective_leverage(p_entry: float, p_settle: float, lev: float = -3.0) -> float:
    """|L_eff| = 3 * (P / P_settle) / NAV(P), NAV seit Settlement normiert auf 1 (Spezifikation)."""
    nav = 1 + lev * (p_entry / p_settle - 1)
    return float("inf") if nav <= 0 else abs(lev) * (p_entry / p_settle) / nav


def position_weight(l_eff: float, cfg: Cfg) -> float:
    """Kontoanteil, bei dem der Notfall-Stop (sizing_stop) inkl. Spread genau cfg.risk kostet."""
    if not cfg.dynamic_size:
        return cfg.max_weight
    loss_at_stop = l_eff * cfg.sizing_stop + cfg.spread_rt + cfg.stop_slippage
    return min(cfg.max_weight, cfg.risk / loss_at_stop)


# =============================================================================== Backtest
def map_berlin_bars(h1: pd.DataFrame, cfg: Cfg):
    ber = h1.index.tz_convert("Europe/Berlin")
    hm = ber.strftime("%H:%M")
    b9, b17, bx = {}, {}, {}
    for i, (d, t, w) in enumerate(zip(ber.date, hm, ber.dayofweek)):
        if w >= 5:
            continue
        if t == cfg.entry_hhmm:
            b9.setdefault(d, i)
        if t == cfg.prev_hhmm:
            b17.setdefault(d, i)
        if t == cfg.exit_hhmm:
            bx.setdefault(d, i)
    return b9, b17, bx


def evaluate(h1: pd.DataFrame, cfg: Cfg, start=None, spread_obs: float | None = None):
    o, hi, lo, c = (h1[k].to_numpy() for k in ("open", "high", "low", "close"))
    rs = reset_flags(h1.index)
    nav_ref, px_ref, n_restr = etc_nav_path(o, hi, lo, c, rs, -3.0, cfg.restrike)
    nav_at = lambda i, px: nav_ref[i] * max(0.0, 1 - 3.0 * (px / px_ref[i] - 1))
    reset_idx = np.where(rs)[0]
    b9, b17, bx = map_berlin_bars(h1, cfg)   # bx: exit candle (exit_hhmm was ignored before 07.12.2026: the 17:00 map was reused)
    dates = sorted(b9)
    equity, rows, last = cfg.equity, [], -999
    for k in range(1, len(dates)):
        d, dp = dates[k], dates[k - 1]
        if start is not None and pd.Timestamp(d) < start:
            continue
        if dp not in b17:
            continue
        i0, i_in = b17[dp], b9[d]
        assert i0 < i_in
        gap = o[i_in] / o[i0] - 1
        if gap < cfg.min_gap:
            continue
        prev_resets = reset_idx[reset_idx < i_in]
        i_set = prev_resets[-1] if len(prev_resets) else 0
        settle_px = c[i_set]
        move = o[i_in] / settle_px - 1
        restruck = n_restr[i_in - 1] > n_restr[i_set] or move >= cfg.restrike
        l_eff = 3 * (o[i_in] / px_ref[i_in]) * nav_ref[i_in] / max(nav_at(i_in, o[i_in]), 1e-12)
        base = dict(signal_id=f"S1-{d:%Y%m%d}", prev_date=str(dp), trade_date=str(d), prev_1700_px=round(o[i0], 3),
                    open_0900_px=round(o[i_in], 3), overnight_gap_pct=round(100 * gap, 2), settle_px=round(settle_px, 3),
                    move_since_settle_pct=round(100 * move, 2), l_eff=round(l_eff, 2))
        if k - last < cfg.cooldown:
            rows.append(dict(base, status="cooldown_skip", note=f"Cooldown < {cfg.cooldown} Handelstage"))
            continue
        if cfg.restrike_skip and restruck:
            rows.append(dict(base, status="restrike_skip", note="Restrike seit dem letzten Settlement - kein Einstieg"))
            continue
        if spread_obs is not None and spread_obs > cfg.max_spread:
            rows.append(dict(base, status="spread_skip", note=f"Spread {spread_obs:.2%} > {cfg.max_spread:.1%}"))
            continue
        w = position_weight(l_eff, cfg)
        size = w * equity
        i_out = bx.get(d)
        if i_out is None or i_out <= i_in:
            rows.append(dict(base, status="open", position_pct=round(100 * w, 1), position_eur=round(size, 2),
                             stop_px=round(o[i_in] * (1 + cfg.stop), 3) if cfg.stop else "",
                             note="Shadow-Position laeuft"))
            last = k
            continue
        # Ausstieg: Notfall-Stop ueber die Highs der Kerzen 09:00 ... 16:00, sonst 17:00-Kurs
        px_out, why, j_out, slip = o[i_out], cfg.exit_hhmm, i_out, 0.0
        if cfg.stop is not None:
            stop_px = o[i_in] * (1 + cfg.stop)
            for j in range(i_in, i_out):
                if hi[j] >= stop_px:
                    px_out, why, j_out, slip = max(stop_px, o[j]), "Notfall-Stop", j, cfg.stop_slippage
                    break
        half = cfg.spread_rt / 2
        buy = nav_at(i_in, o[i_in]) * (1 + half)
        sell = nav_at(j_out, px_out) * (1 - half - slip)
        hrs = (h1.index[j_out] - h1.index[i_in]).total_seconds() / 3600 + 0.5
        etc_ret = sell / buy - 1 - cfg.carry_per_day * hrs / 24
        pnl = size * etc_ret - 2 * cfg.commission
        r_unit = cfg.risk * equity
        equity += pnl
        rows.append(dict(base, status="closed", position_pct=round(100 * w, 1), position_eur=round(size, 2),
                         stop_px=round(o[i_in] * (1 + cfg.stop), 3) if cfg.stop else "", exit_px=round(px_out, 3),
                         exit_reason=why, max_intraday_up_pct=round(100 * (hi[i_in:i_out].max() / o[i_in] - 1), 2),
                         net_etc_ret_pct=round(100 * etc_ret, 2), pnl_eur=round(pnl, 2), r_multiple=round(pnl / r_unit, 3)))
        last = k
    return pd.DataFrame(rows, columns=[c for c in LOG_COLS if c not in ("source", "data_source")]), equity


def summary(name: str, t: pd.DataFrame, equity: float, cfg: Cfg) -> dict:
    cl = t[t.status == "closed"]
    r = cl.net_etc_ret_pct.astype(float) if len(cl) else pd.Series(dtype=float)
    pnl = cl.pnl_eur.astype(float) if len(cl) else pd.Series(dtype=float)
    eq = cfg.equity + pnl.cumsum()
    dd = ((eq - np.maximum.accumulate(np.r_[cfg.equity, eq.values])[1:]) / np.maximum.accumulate(np.r_[cfg.equity, eq.values])[1:]).min() if len(eq) else 0
    return dict(Variante=name, Trades=len(cl), Skips=int(t.status.str.endswith("skip").sum()),
                Treffer=f"{(r > 0).mean():.0%}" if len(r) else "-", **{"O ETC %": round(r.mean(), 2) if len(r) else None},
                **{"Schlechtester ETC %": round(r.min(), 2) if len(r) else None},
                **{"O R": round(cl.r_multiple.astype(float).mean(), 3) if len(cl) else None},
                **{"Schlechtester R": round(cl.r_multiple.astype(float).min(), 2) if len(cl) else None},
                Stops=int((cl.exit_reason == "Notfall-Stop").sum()) if len(cl) else 0,
                **{"O Position %": round(cl.position_pct.astype(float).mean(), 1) if len(cl) else None},
                **{"Konto %": round(100 * (equity / cfg.equity - 1), 1)}, **{"Max DD %": round(100 * dd, 2)})


# =============================================================================== Log
def write_log(rows: pd.DataFrame, path: Path, source: str, data_source: str) -> pd.DataFrame:
    rows = rows.copy()
    rows["source"], rows["data_source"] = source, data_source
    old = pd.read_csv(path, dtype=str) if path.exists() else pd.DataFrame(columns=LOG_COLS)
    new = pd.concat([old, rows.astype(str).replace("nan", "")], ignore_index=True)
    new = new.drop_duplicates(subset=["signal_id", "source"], keep="last")[LOG_COLS].sort_values("trade_date")
    path.parent.mkdir(parents=True, exist_ok=True)
    new.to_csv(path, index=False)
    return new


# =============================================================================== Unit-Tests
def _day(prices: dict, start="2025-05-05 06:00", end="2025-05-07 20:00", step="h") -> pd.DataFrame:
    """Synthetische Kerzen (Berlin-Zeiten -> UTC); prices = {Berlin-Zeitpunkt: Kurs ab dann}."""
    idx = pd.date_range(start, end, freq=step, tz="Europe/Berlin").tz_convert("UTC")
    px = pd.Series(80.0, index=idx)
    for t, p in sorted(prices.items()):
        px[idx >= pd.Timestamp(t, tz="Europe/Berlin")] = p
    return pd.DataFrame({"open": px, "high": px, "low": px, "close": px})


def selftest(verbose: bool = True) -> bool:
    ok = []

    def check(name, cond):
        ok.append(bool(cond))
        if verbose:
            print(f"  [{'OK ' if cond else 'FEHLER'}] {name}")

    # 1. Effektiver Hebel: Formel der Spezifikation = Ableitung des NAV
    l = effective_leverage(105.0, 100.0)
    nav = lambda p: 1 - 3 * (p / 100.0 - 1)
    num = -(nav(105.0 * 1.0001) / nav(105.0) - 1) / 0.0001
    check(f"L_eff bei +5 % seit Settlement = 3*1,05/0,85 = {l:.3f} (numerisch {num:.3f})",
          abs(l - 3 * 1.05 / 0.85) < 1e-12 and abs(l - num) < 1e-3)
    check("L_eff = 3 genau am Settlement-Kurs", abs(effective_leverage(100.0, 100.0) - 3) < 1e-12)

    # 2. Positionsgroesse: Verlust am +6 %-Stop = 2,5 % Konto (oder Deckel 25 %)
    cfg = Cfg()
    w = position_weight(l, cfg)
    loss = w * (l * 0.06 + cfg.spread_rt + cfg.stop_slippage)
    check(f"Position {w:.1%} -> Verlust am Stop {loss:.3%} des Kontos (= 1 R)", abs(loss - 0.025) < 1e-12)
    check("Deckel 25 % bei kleinem Hebel", position_weight(0.1, cfg) == 0.25)

    # 3. Notfall-Stop: +6 % Spike -> Ausstieg am Stop, Verlust ~ 1 R
    df = _day({"2025-05-06 09:00": 84.8, "2025-05-06 12:00": 84.8 * 1.061, "2025-05-06 13:00": 82.0})
    t, _ = evaluate(df, Cfg())
    cl = t[t.status == "closed"]
    check("Notfall-Stop +6 % greift (Ausstieg 'Notfall-Stop')", len(cl) == 1 and cl.iloc[0].exit_reason == "Notfall-Stop")
    check(f"Verlust am Stop ~ -1 R (ist {float(cl.iloc[0].r_multiple):+.2f} R)", len(cl) == 1 and -1.15 < float(cl.iloc[0].r_multiple) < -0.85)
    t2, _ = evaluate(df, Cfg(stop=None))
    check("Ohne Stop wird bis 17:00 gehalten", (t2[t2.status == "closed"].exit_reason == "17:00").all())
    t2b, _ = evaluate(df, Cfg(stop=None, exit_hhmm="13:00"))
    check("exit_hhmm wird beachtet (Ausstieg 13:00 statt 17:00)", (t2b[t2b.status == "closed"].exit_reason == "13:00").all())

    # 4. Restrike-Skip: Settlement 80, Nacht-Hoch +27 % (wie 09.03.2026) -> kein Einstieg
    df3 = _day({"2025-05-06 02:00": 101.6, "2025-05-06 06:00": 90.0})
    t3, _ = evaluate(df3, Cfg())
    check("Naechtlicher Restrike (+27 % ueber Settlement) -> restrike_skip",
          len(t3) == 1 and t3.iloc[0].status == "restrike_skip")
    t4, _ = evaluate(df3, Cfg(restrike_skip=False))
    check("Ohne Filter wuerde derselbe Tag gehandelt", (t4.status == "closed").sum() == 1)

    # 5. Spread-Filter (live)
    t5, _ = evaluate(_day({"2025-05-06 09:00": 84.8}), Cfg(), spread_obs=0.008)
    check("Spread 0,8 % > 0,6 % -> spread_skip", len(t5) == 1 and t5.iloc[0].status == "spread_skip")

    # 6. No-Lookahead: Abschneiden nach 09:00 aendert Signal und Einstiegsdaten nicht
    full = _day({"2025-05-06 09:00": 84.8, "2025-05-06 14:00": 83.0})
    cut = full[full.index < pd.Timestamp("2025-05-06 09:30", tz="Europe/Berlin")]
    a, _ = evaluate(full, Cfg())
    b, _ = evaluate(cut, Cfg())
    same = ["signal_id", "overnight_gap_pct", "l_eff", "position_pct"]
    check("Signal, L_eff und Position identisch mit/ohne Zukunftsdaten (Status open vs. closed)",
          len(a) == len(b) == 1 and a[same].astype(str).equals(b[same].astype(str)) and b.iloc[0].status == "open")

    # 7. yfinance-Pfad (15m-Kerzen, simuliert): richtige Kurse fuer 17:00 Vortag und 09:00 heute
    yfd = _day({"2025-05-05 17:00": 81.0, "2025-05-06 09:00": 86.0}, end="2025-05-06 09:15", step="15min")
    p_prev, p_now, p_set, _ = live_prices(yfd, Cfg())
    check(f"15m-Daten: 17:00 Vortag {p_prev:.1f}, 09:00 heute {p_now:.1f}, Settlement {p_set:.1f}",
          p_prev == 81.0 and p_now == 86.0 and p_set == 81.0)

    if verbose:
        print(f"  => {sum(ok)}/{len(ok)} Tests bestanden")
    return all(ok)


# =============================================================================== Live-Check
def live_prices(df: pd.DataFrame, cfg: Cfg):
    """Kurse fuer den Morgen-Check aus beliebigem Intervall (1h oder 15m): Eroeffnung der Kerze um
    17:00 Berlin am letzten Vortag, um 09:00 heute, Schluss am letzten Settlement (19:30 London)."""
    ber = df.index.tz_convert("Europe/Berlin")
    days = sorted({d for d, w in zip(ber.date, ber.dayofweek) if w < 5})
    today = days[-1]
    pick = lambda d, hhmm: np.where((ber.date == d) & (ber.strftime("%H:%M") == hhmm))[0]
    i9 = pick(today, cfg.entry_hhmm)
    prev = [d for d in days[:-1] if len(pick(d, cfg.prev_hhmm))]
    if not len(i9) or not prev:
        return None, None, None, None
    i17 = pick(prev[-1], cfg.prev_hhmm)
    rs = np.where(reset_flags(df.index))[0]
    rs = rs[rs < i9[0]]
    i_set = rs[-1] if len(rs) else i17[0]
    max_since = df["high"].to_numpy()[i_set + 1:i9[0]].max() if i9[0] > i_set + 1 else df["close"].iloc[i_set]
    return float(df["open"].iloc[i17[0]]), float(df["open"].iloc[i9[0]]), float(df["close"].iloc[i_set]), float(max_since)


# =============================================================================== CLI
def main() -> None:
    ap = argparse.ArgumentParser(description="S1 Overnight-Spike-Fade V2 - Shadow-Logging (keine Orders)")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--backtest", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--selftest", action="store_true")
    ap.add_argument("--csv", default=None, help=f"Pfad zur CSV-Datei (Standard bei --backtest: {DEFAULT_CSV})")
    ap.add_argument("--years", type=float, default=5.0)
    ap.add_argument("--stop", type=float, default=0.06, help="Notfall-Stop (0 = kein Stop)")
    ap.add_argument("--spread", type=float, help="beobachteter ETC-Spread fuer --check, z. B. 0.0045")
    ap.add_argument("--equity", type=float, default=10_000.0)
    ap.add_argument("--log", default=str(DEFAULT_LOG))
    ap.add_argument("--cache", default=str(DEFAULT_CACHE))
    a = ap.parse_args()

    print("Unit-Tests:")
    if not selftest():
        sys.exit("Unit-Tests fehlgeschlagen - Abbruch.")
    if a.selftest:
        return
    cfg = Cfg(stop=a.stop or None, equity=a.equity)

    if a.backtest:
        csv_path = Path(a.csv) if a.csv else DEFAULT_CSV
        h1 = load_csv(csv_path)
        start = h1.index[-1].tz_localize(None).normalize() - pd.Timedelta(days=365.25 * a.years)
        variants = [("V1: fix 25 %, kein Stop, kein Skip", Cfg(stop=None, dynamic_size=False, restrike_skip=False)),
                    ("V2 ohne Stop", replace(cfg, stop=None)),
                    ("V2 Stop +5 %", replace(cfg, stop=0.05, sizing_stop=0.05)),
                    ("V2 Stop +6 % (Standard)", replace(cfg, stop=0.06, sizing_stop=0.06)),
                    ("V2 Stop +7 %", replace(cfg, stop=0.07, sizing_stop=0.07))]
        rows, main_t = [], None
        for name, c in variants:
            t, eq = evaluate(h1, c, start=pd.Timestamp(start))
            rows.append(summary(name, t, eq, c))
            if name.startswith("V2 Stop +6"):
                main_t = t
        print(f"\nDaten: {csv_path.name} | {h1.index[0]:%Y-%m-%d} bis {h1.index[-1]:%Y-%m-%d} | {len(h1):,} 1h-Kerzen")
        print("\n=== Vergleich der Varianten (1 R = 2,5 % Konto; V2-Position: Stop-Verlust = 1 R, max. 25 %) ===")
        print(pd.DataFrame(rows).to_string(index=False))
        show = ["signal_id", "status", "overnight_gap_pct", "move_since_settle_pct", "l_eff", "position_pct",
                "exit_reason", "max_intraday_up_pct", "net_etc_ret_pct", "r_multiple"]
        print("\n=== Trefferliste V2 Stop +6 % ===\n" + main_t[show].to_string(index=False))
        log = write_log(main_t, Path(a.log), f"backtest-v2-stop{int(100 * (cfg.stop or 0))}", f"CSV {csv_path.name}")
        print(f"\nLog: {a.log} ({len(log)} Zeilen)")
        return

    # --check
    h1, src = None, ""
    if a.csv:
        csv_path = Path(a.csv)
        h1, src = load_csv(csv_path), f"CSV {csv_path.name}"
    else:
        d = load_dukascopy_recent(Path(a.cache))
        today = pd.Timestamp.now(tz="Europe/Berlin").date()
        if d is not None and (d.index.tz_convert("Europe/Berlin").date == today).any() and \
                live_prices(d, cfg)[1] is not None and d.index[-1].tz_convert("Europe/Berlin").date() == today:
            h1, src = d, "Dukascopy 1h (laufender Monat)"
        else:
            print("Dukascopy liefert keine heutige 09:00-Kerze -> yfinance BZ=F 15m")
            h1, src = load_yfinance(), "yfinance BZ=F 15m (ca. 10 min verzoegert)"
    if h1 is None or h1.empty:
        sys.exit("Keine Live-Daten verfuegbar.")
    p_prev, p_now, p_set, max_since = live_prices(h1, cfg)
    if p_now is None:
        sys.exit(f"Keine 09:00-Kerze fuer heute in {src}. Check nach 09:12 Berlin wiederholen.")
    gap, move = p_now / p_prev - 1, p_now / p_set - 1
    l_eff = effective_leverage(p_now, p_set)
    restruck = (max_since / p_set - 1) >= cfg.restrike
    w = position_weight(l_eff, cfg)
    print(f"\nMorgen-Check ({src}): 17:00 Vortag {p_prev:.2f} | 09:00 heute {p_now:.2f} | Gap {gap:+.2%} "
          f"(Schwelle +{cfg.min_gap:.0%}) | seit Settlement {move:+.2%} | L_eff {l_eff:.2f}")
    today = pd.Timestamp.now(tz="Europe/Berlin")
    base = dict(signal_id=f"S1-{today:%Y%m%d}", trade_date=f"{today:%Y-%m-%d}", prev_1700_px=round(p_prev, 3),
                open_0900_px=round(p_now, 3), overnight_gap_pct=round(100 * gap, 2), settle_px=round(p_set, 3),
                move_since_settle_pct=round(100 * move, 2), l_eff=round(l_eff, 2))
    if gap < cfg.min_gap:
        print("Kein S1-Signal heute.")
        return
    if restruck:
        row, msg = dict(base, status="restrike_skip"), "Spike, aber Restrike seit Settlement -> KEIN Einstieg"
    elif a.spread is not None and a.spread > cfg.max_spread:
        row, msg = dict(base, status="spread_skip"), f"Spike, aber Spread {a.spread:.2%} > 0,6 % -> KEIN Einstieg"
    else:
        stop_px = p_now * (1 + (cfg.stop or cfg.sizing_stop))
        msg = (f"S1 SHADOW-SIGNAL | Gap {gap:+.2%} | {ISIN} 3x Short ab 09:15 per Limit | Position {w:.1%} des Kontos "
               f"(L_eff {l_eff:.2f}) | Notfall-Stop Brent {stop_px:.2f} | Ausstieg 17:00 | NUR PROTOKOLL, KEINE ORDER")
        row = dict(base, status="open", position_pct=round(100 * w, 1), position_eur=round(w * cfg.equity, 2),
                   stop_px=round(stop_px, 3))
    print(msg)
    write_log(pd.DataFrame([dict(row, note=msg)]), Path(a.log), "live", src)
    print(f"Log aktualisiert: {a.log}")


if __name__ == "__main__":
    main()