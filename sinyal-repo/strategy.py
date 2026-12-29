#!/usr/bin/env python3
"""
Sinyal motoru + backtest (kripto, Binance public data).
Kurallar:
  - Trend filtresi : EMA200 yönü + EMA50/EMA200 dizilimi
  - Tetik          : RSI(14) 50 seviyesini yukarı/aşağı kesmesi
  - SL             : giriş -/+ 1.5 * ATR(14)
  - TP1 = 1R (sonrasında stop girişe çekilir), TP2 = 2R
  - Ters sinyal    : pozisyonu kapatır
  - Maliyet        : komisyon %0.05 + slipaj %0.02 (her iki yönde)
  - Aynı mumda hem SL hem TP görülürse: SL önce sayılır (muhafazakâr)
"""
import argparse, json, math, time, urllib.request
import numpy as np
import pandas as pd

BASE = "https://data-api.binance.vision/api/v3/klines"

# ---------- veri ----------
def fetch_klines(symbol="BTCUSDT", interval="1h", total=8000):
    out, end = [], None
    while len(out) < total:
        limit = min(1000, total - len(out))
        url = f"{BASE}?symbol={symbol}&interval={interval}&limit={limit}"
        if end:
            url += f"&endTime={end}"
        with urllib.request.urlopen(url, timeout=30) as r:
            batch = json.loads(r.read().decode())
        if not batch:
            break
        out = batch + out
        end = batch[0][0] - 1
        time.sleep(0.15)
    df = pd.DataFrame(out, columns=[
        "open_time", "open", "high", "low", "close", "volume", "close_time",
        "qav", "trades", "tbbav", "tbqav", "ignore"])
    df["time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = df[c].astype(float)
    return df[["time", "open", "high", "low", "close", "volume"]].drop_duplicates("time").reset_index(drop=True)

# ---------- göstergeler ----------
def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))

def atr(df, n=14):
    pc = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()

def add_indicators(df):
    df = df.copy()
    df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()
    df["ema200"] = df["close"].ewm(span=200, adjust=False).mean()
    df["rsi"] = rsi(df["close"])
    df["atr"] = atr(df)
    df["long_sig"] = (df["close"] > df["ema200"]) & (df["ema50"] > df["ema200"]) & \
                     (df["rsi"] > 50) & (df["rsi"].shift() <= 50)
    df["short_sig"] = (df["close"] < df["ema200"]) & (df["ema50"] < df["ema200"]) & \
                      (df["rsi"] < 50) & (df["rsi"].shift() >= 50)
    return df

# ---------- backtest ----------
def backtest(df, risk_pct=1.0, fee=0.0005, slip=0.0002):
    trades, pos, equity, eq_curve = [], None, 100.0, []
    for i in range(1, len(df)):
        r = df.iloc[i]
        if pos:
            d = pos["dir"]
            stop, tp1, tp2 = pos["stop"], pos["tp1"], pos["tp2"]
            exit_px = exit_reason = None
            if d == 1:
                if r["low"] <= stop:
                    exit_px, exit_reason = stop, ("SL" if not pos["tp1_hit"] else "BE")
                elif r["high"] >= tp2 and pos["tp1_hit"]:
                    exit_px, exit_reason = tp2, "TP2"
                elif r["high"] >= tp1 and not pos["tp1_hit"]:
                    pos["tp1_hit"] = True
                    pos["stop"] = max(pos["stop"], pos["entry"])
                    pos["tp1_px"] = tp1
            else:
                if r["high"] >= stop:
                    exit_px, exit_reason = stop, ("SL" if not pos["tp1_hit"] else "BE")
                elif r["low"] <= tp2 and pos["tp1_hit"]:
                    exit_px, exit_reason = tp2, "TP2"
                elif r["low"] <= tp1 and not pos["tp1_hit"]:
                    pos["tp1_hit"] = True
                    pos["stop"] = min(pos["stop"], pos["entry"])
                    pos["tp1_px"] = tp1
            if exit_px is None and ((d == 1 and r["short_sig"]) or (d == -1 and r["long_sig"])):
                exit_px, exit_reason = r["close"], "TERS"
            if exit_px is not None:
                gross = d * (exit_px - pos["entry"])
                cost = (pos["entry"] + exit_px) * (fee + slip)
                r_mult = (gross - cost) / pos["risk_dist"]
                pnl = equity * risk_pct / 100 * r_mult
                equity += pnl
                pos.update(exit_time=r["time"], exit=exit_px, reason=exit_reason,
                           r=r_mult, pnl=pnl, equity=equity)
                trades.append(pos)
                pos = None
                eq_curve.append({"time": r["time"], "equity": equity})
        # yeni giriş (mum kapanışında sinyal, sonraki mumun açılışında giriş)
        if pos is None and i < len(df) - 1:
            sig = 1 if r["long_sig"] else (-1 if r["short_sig"] else 0)
            if sig and not math.isnan(r["atr"]):
                nxt = df.iloc[i + 1]
                entry = nxt["open"]
                dist = 1.5 * r["atr"]
                pos = {"dir": sig, "entry_time": nxt["time"], "entry": entry,
                       "stop": entry - sig * dist, "tp1": entry + sig * dist,
                       "tp2": entry + sig * 2 * dist, "risk_dist": dist,
                       "tp1_hit": False, "atr": r["atr"]}
    return pd.DataFrame(trades), pd.DataFrame(eq_curve)

def stats(tr, start_equity=100.0):
    if tr.empty:
        return {"trades": 0}
    wins = tr[tr["r"] > 0]
    losses = tr[tr["r"] <= 0]
    eq = tr["equity"].values
    peak = np.maximum.accumulate(np.concatenate([[start_equity], eq]))
    dd = (peak - np.concatenate([[start_equity], eq])) / peak
    return {
        "trades": int(len(tr)),
        "win_rate": round(100 * len(wins) / len(tr), 1),
        "profit_factor": round(wins["r"].sum() / abs(losses["r"].sum()), 2) if not losses.empty else None,
        "expectancy_r": round(tr["r"].mean(), 3),
        "total_r": round(tr["r"].sum(), 2),
        "avg_win_r": round(wins["r"].mean(), 2) if not wins.empty else 0,
        "avg_loss_r": round(losses["r"].mean(), 2) if not losses.empty else 0,
        "max_drawdown_pct": round(100 * dd.max(), 2),
        "return_pct": round(100 * (eq[-1] / start_equity - 1), 1),
        "reasons": tr["reason"].value_counts().to_dict(),
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--interval", default="1h")
    ap.add_argument("--bars", type=int, default=8000)
    ap.add_argument("--risk", type=float, default=1.0)
    ap.add_argument("--out", default="sinyal/out")
    a = ap.parse_args()

    df = add_indicators(fetch_klines(a.symbol, a.interval, a.bars))
    df = df.dropna().reset_index(drop=True)
    print(f"veri: {len(df)} mum  {df['time'].iloc[0]} -> {df['time'].iloc[-1]}")

    full_tr, _ = backtest(df, a.risk)
    split = int(len(df) * 0.7)
    is_tr, _ = backtest(df.iloc[:split].reset_index(drop=True), a.risk)
    oos_tr, _ = backtest(df.iloc[split:].reset_index(drop=True), a.risk)

    report = {
        "symbol": a.symbol, "interval": a.interval, "bars": len(df),
        "from": str(df["time"].iloc[0]), "to": str(df["time"].iloc[-1]),
        "tum": stats(full_tr), "in_sample": stats(is_tr), "out_of_sample": stats(oos_tr),
        "son_sinyaller": df.tail(200)[df.tail(200)["long_sig"] | df.tail(200)["short_sig"]]
                         [["time", "close", "long_sig", "short_sig"]].tail(8).astype(str).to_dict("records"),
    }
    import os
    os.makedirs(a.out, exist_ok=True)
    json.dump(report, open(f"{a.out}/report.json", "w"), ensure_ascii=False, indent=2)
    full_tr.to_csv(f"{a.out}/trades.csv", index=False)
    print(json.dumps(report, ensure_ascii=False, indent=2)[:2500])

if __name__ == "__main__":
    main()
