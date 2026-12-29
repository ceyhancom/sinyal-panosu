#!/usr/bin/env python3
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd, numpy as np
from strategy import fetch_klines, rsi, atr

TREND_INTERVAL = "4h"

def load(symbol="BTCUSDT", interval="1h", bars=8000):
    df = fetch_klines(symbol, interval, bars)
    df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()
    df["ema200"] = df["close"].ewm(span=200, adjust=False).mean()
    df["rsi"] = rsi(df["close"]); df["atr"] = atr(df)
    d4 = df.set_index("time").resample("4h").agg({"close": "last"}).dropna()
    d4["ema200"] = d4["close"].ewm(span=200, adjust=False).mean()
    df["trend4h"] = np.sign(d4["close"] - d4["ema200"]).reindex(df["time"], method="ffill").values
    return df

def signals(df, kind="ema_rsi"):
    d = df.copy()
    if kind == "ema_rsi":
        d["long_sig"] = (d["close"] > d["ema200"]) & (d["ema50"] > d["ema200"]) & (d["rsi"] > 50) & (d["rsi"].shift() <= 50)
        d["short_sig"] = (d["close"] < d["ema200"]) & (d["ema50"] < d["ema200"]) & (d["rsi"] < 50) & (d["rsi"].shift() >= 50)
    else:  # donchian breakout
        d["hh"] = d["high"].rolling(20).max().shift()
        d["ll"] = d["low"].rolling(20).min().shift()
        d["long_sig"] = (d["close"] > d["hh"]) & (d["close"] > d["ema200"])
        d["short_sig"] = (d["close"] < d["ll"]) & (d["close"] < d["ema200"])
    d["long_sig"] &= d["trend4h"] > 0
    d["short_sig"] &= d["trend4h"] < 0
    return d

def bt(df, mult=2.0, tp2m=2.0, fee=0.0005, slip=0.0002):
    trades, pos = [], None
    for i in range(1, len(df)):
        r = df.iloc[i]
        if pos:
            d = pos["dir"]; exit_px = None
            if d == 1:
                if r["low"] <= pos["stop"]: exit_px = pos["stop"]
                elif pos["tp1_hit"] and r["high"] >= pos["tp2"]: exit_px = pos["tp2"]
                elif not pos["tp1_hit"] and r["high"] >= pos["tp1"]:
                    pos["tp1_hit"] = True; pos["stop"] = max(pos["stop"], pos["entry"])
            else:
                if r["high"] >= pos["stop"]: exit_px = pos["stop"]
                elif pos["tp1_hit"] and r["low"] <= pos["tp2"]: exit_px = pos["tp2"]
                elif not pos["tp1_hit"] and r["low"] <= pos["tp1"]:
                    pos["tp1_hit"] = True; pos["stop"] = min(pos["stop"], pos["entry"])
            if exit_px is None and ((d == 1 and r["short_sig"]) or (d == -1 and r["long_sig"])):
                exit_px = r["close"]
            if exit_px is not None:
                cost = (pos["entry"] + exit_px) * (fee + slip)
                pos["r"] = (d * (exit_px - pos["entry"]) - cost) / pos["risk_dist"]
                trades.append(pos); pos = None
        if pos is None and i < len(df) - 1:
            sig = 1 if r["long_sig"] else (-1 if r["short_sig"] else 0)
            if sig and not np.isnan(r["atr"]):
                e = df.iloc[i + 1]["open"]; dist = mult * r["atr"]
                pos = {"dir": sig, "entry": e, "stop": e - sig * dist, "tp1": e + sig * dist,
                       "tp2": e + sig * tp2m * dist, "risk_dist": dist, "tp1_hit": False}
    t = pd.DataFrame(trades)
    if t.empty: return {"trades": 0, "exp_r": 0, "pf": None, "win_rate": None}
    w, l = t[t.r > 0], t[t.r <= 0]
    return {"trades": len(t), "win_rate": round(100 * len(w) / len(t), 1),
            "pf": round(w.r.sum() / abs(l.r.sum()), 2) if len(l) else None,
            "exp_r": round(t.r.mean(), 3), "total_r": round(t.r.sum(), 1)}

df = load()
print("mum:", len(df), df.time.iloc[0], "->", df.time.iloc[-1])

# ---- Walk-forward: 1000 barlık ardışık pencereler (parametre sabit, tutarlılık testi)
for kind in ["ema_rsi", "donchian"]:
    d = signals(df, kind).dropna().reset_index(drop=True)
    folds = []
    step = 1000
    for start in range(0, len(d), step):
        seg = d.iloc[start:start + step].reset_index(drop=True)
        if len(seg) < 300: continue
        s = bt(seg)
        folds.append({"pencere": f"{seg.time.iloc[0].date()}→{seg.time.iloc[-1].date()}", **s})
    f = pd.DataFrame(folds)
    print(f"\n=== {kind} walk-forward (1000 barlık pencereler) ===")
    print(f.to_string(index=False))
    pos = (f["exp_r"] > 0).sum()
    print(f">>> pozitif pencere: {pos}/{len(f)} | ort. exp_r: {f['exp_r'].mean():.3f} (std {f['exp_r'].std():.3f})")
    f.to_csv(f"sinyal/out/wf_{kind}.csv", index=False)
