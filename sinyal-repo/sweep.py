#!/usr/bin/env python3
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
"""Parametre taraması: temel stratejinin varyantlarını karşılaştır."""
import itertools, json
import pandas as pd, numpy as np
from strategy import fetch_klines, rsi, atr, backtest, stats

def prep(df, rsi_th=50):
    df = df.copy()
    df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()
    df["ema200"] = df["close"].ewm(span=200, adjust=False).mean()
    df["rsi"] = rsi(df["close"]); df["atr"] = atr(df)
    up = df["close"] > df["ema200"]
    df["long_sig"] = up & (df["ema50"] > df["ema200"]) & (df["rsi"] > rsi_th) & (df["rsi"].shift() <= rsi_th)
    df["short_sig"] = (~up) & (df["ema50"] < df["ema200"]) & (df["rsi"] < 100 - rsi_th) & (df["rsi"].shift() >= 100 - rsi_th)
    return df

def bt(df, mult=1.5, tp2_mult=2.0):
    """backtest'i ATR çarpanı ve TP2 çarpanı parametrik çalıştır."""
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
                cost = (pos["entry"] + exit_px) * 0.0007
                pos["r"] = (d * (exit_px - pos["entry"]) - cost) / pos["risk_dist"]
                trades.append(pos); pos = None
        if pos is None and i < len(df) - 1:
            sig = 1 if r["long_sig"] else (-1 if r["short_sig"] else 0)
            if sig and not np.isnan(r["atr"]):
                e = df.iloc[i + 1]["open"]; dist = mult * r["atr"]
                pos = {"dir": sig, "entry": e, "stop": e - sig * dist, "tp1": e + sig * dist,
                       "tp2": e + sig * tp2_mult * dist, "risk_dist": dist, "tp1_hit": False}
    t = pd.DataFrame(trades)
    if t.empty: return {"trades": 0}
    w, l = t[t.r > 0], t[t.r <= 0]
    return {"trades": len(t), "win_rate": round(100 * len(w) / len(t), 1),
            "pf": round(w.r.sum() / abs(l.r.sum()), 2) if len(l) else None,
            "exp_r": round(t.r.mean(), 3), "total_r": round(t.r.sum(), 1)}

df0 = fetch_klines("BTCUSDT", "1h", 8000).dropna().reset_index(drop=True)
rows = []
for th, mult, tp2 in itertools.product([50, 55, 60], [1.0, 1.5, 2.0], [1.5, 2.0, 3.0]):
    df = prep(df0, th).dropna().reset_index(drop=True)
    s = bt(df, mult, tp2)
    rows.append({"rsi_esik": th, "atr_sl": mult, "tp2": tp2, **s})
out = pd.DataFrame(rows).sort_values("exp_r", ascending=False)
out.to_csv("sinyal/out/sweep.csv", index=False)
print(out.head(12).to_string(index=False))
print("\nEn iyi 5 ortalaması:", round(out.head(5).exp_r.mean(), 3), " | En kötü 5:", round(out.tail(5).exp_r.mean(), 3))
print("Pozitif beklenti sayısı:", int((out.exp_r > 0).sum()), "/", len(out))
