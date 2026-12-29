#!/usr/bin/env python3
"""
PWA veri dosyasını (data.json) Binance canlı verisiyle yeniler.

Kural seti (walk-forward doğrulamasından geçen sürüm):
  - Giriş yönü : 1h EMA50/EMA200 dizilimi + fiyatın EMA200 tarafında olması
  - Trend filtresi: 4h kapanış > 4h EMA200 ise sadece LONG, altında ise sadece SHORT
  - SL/TP      : 2.0 x ATR(14) -> TP1 = 1R, TP2 = 2R
  - "kurulum"  : yalnızca tetik (RSI 50 kesişimi) + filtre birlikte sağlanırsa dolar
"""
import sys, os, json, time, datetime as dt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from strategy import fetch_klines, rsi, atr

SEMBOLLER = [
    ("BTCUSDT", "1h"),
    ("ETHUSDT", "1h"),
    ("SOLUSDT", "1h"),
    ("BTCUSDT", "4h"),
]
ATR_MULT = 2.0
HERE = os.path.dirname(os.path.abspath(__file__))
CIKTI = os.path.join(HERE, "pwa", "data.json")


def trend_yonu(df):
    """EMA50/EMA200 dizilimi + fiyatın EMA200 tarafı."""
    son = df.iloc[-1]
    if son["close"] > son["ema200"] and son["ema50"] > son["ema200"]:
        return "YUKARI"
    if son["close"] < son["ema200"] and son["ema50"] < son["ema200"]:
        return "AŞAĞI"
    return "YÖNSÜZ"


def veri_uret(sembol, tf, bars=1500):
    df = fetch_klines(sembol, tf, bars)
    df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()
    df["ema200"] = df["close"].ewm(span=200, adjust=False).mean()
    df["rsi"] = rsi(df["close"])
    df["atr"] = atr(df)

    # 4h trend filtresi (1h grafikte de 4h veriden hesaplanır)
    d4 = df.set_index("time").resample("4h").agg({"close": "last"}).dropna()
    d4["ema200"] = d4["close"].ewm(span=200, adjust=False).mean()
    t4 = np.sign(d4["close"] - d4["ema200"])
    df["trend4h_say"] = t4.reindex(df["time"], method="ffill").values

    son = df.iloc[-1]
    onceki = df.iloc[-2]
    tetik_long = bool(son["rsi"] > 50 and onceki["rsi"] <= 50)
    tetik_short = bool(son["rsi"] < 50 and onceki["rsi"] >= 50)
    filtre_long = son["trend4h_say"] > 0
    filtre_short = son["trend4h_say"] < 0

    kurulum = None
    if tetik_long and filtre_long:
        yon, dist = "LONG", ATR_MULT * son["atr"]
    elif tetik_short and filtre_short:
        yon, dist = "SHORT", ATR_MULT * son["atr"]
    else:
        yon, dist = None, None

    if yon:
        g = float(son["close"])
        y = 1 if yon == "LONG" else -1
        kurulum = {
            "yön": yon,
            "giriş": round(g, 2),
            "sl": round(g - y * dist, 2),
            "tp1": round(g + y * dist, 2),
            "tp2": round(g + y * 2 * dist, 2),
        }

    degisim = 0.0
    if len(df) > 24:
        once24 = float(df["close"].iloc[-25])
        degisim = round(100 * (float(son["close"]) / once24 - 1), 2)

    return {
        "sembol": sembol,
        "tf": tf,
        "fiyat": round(float(son["close"]), 2),
        "degisim_24s_yuzde": degisim,
        "ema50": round(float(son["ema50"]), 2),
        "ema200": round(float(son["ema200"]), 2),
        "rsi": round(float(son["rsi"]), 1),
        "atr": round(float(son["atr"]), 2),
        "trend": trend_yonu(df),
        "trend4h": "YUKARI" if son["trend4h_say"] > 0 else "AŞAĞI",
        "kurulum": kurulum,
        "zaman": str(son["time"]),
        "kapanis": [round(float(x), 2) for x in df["close"].tail(120)],
    }


def main():
    kayitlar = []
    for sembol, tf in SEMBOLLER:
        try:
            kayitlar.append(veri_uret(sembol, tf))
            print(f"  ok  {sembol:9s} {tf:3s}  {kayitlar[-1]['fiyat']:>12,.2f}  "
                  f"kurulum={kayitlar[-1]['kurulum']['yön'] if kayitlar[-1]['kurulum'] else '-'}")
        except Exception as e:  # tek sembol hatası tüm dosyayı bozmasın
            print(f"  HATA {sembol} {tf}: {e}")
        time.sleep(0.2)

    if not kayitlar:
        raise SystemExit("Hiçbir sembol için veri alınamadı; data.json değiştirilmedi.")

    paket = {
        "guncelleme": dt.datetime.now(dt.timezone.utc).isoformat(),
        "veriler": kayitlar,
    }
    with open(CIKTI, "w", encoding="utf-8") as f:
        json.dump(paket, f, ensure_ascii=False, indent=2)
    print(f"\n{CIKTI} yazıldı ({len(kayitlar)} kayıt, {os.path.getsize(CIKTI)} bayt)")

    # basit doğrulama
    d = json.load(open(CIKTI, encoding="utf-8"))
    assert len(d["veriler"]) == len(kayitlar)
    for k in d["veriler"]:
        assert len(k["kapanis"]) == 120 and k["fiyat"] > 0
    print("doğrulama: OK")


if __name__ == "__main__":
    main()

