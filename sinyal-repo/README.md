# Sinyal Panosu

Kişisel kripto sinyal takip panosu. Binance public klines verisiyle çalışır,
GitHub Actions saatte bir veriyi tazeler ve GitHub Pages üzerinden yayınlar.

## Kural seti
- Tetik: RSI(14) 50 kesişimi (kapanmış mum)
- Trend filtresi: EMA50/EMA200 dizilimi + 4 saatlik trend (4h kapanış vs 4h EMA200)
- SL: 2,0 × ATR(14) · TP1 = 1R (stop girişe taşınır) · TP2 = 2R
- Backtest maliyetleri: komisyon %0,05 + slipaj %0,02

## Yapı
```
strategy.py       sinyal motoru + backtest
sweep.py          parametre taraması
walkforward.py    walk-forward doğrulama
build_data.py     pwa/data.json üretici (canlı Binance verisi)
pwa/              yayınlanan PWA (index.html, sw.js, manifest.json, ikonlar, data.json)
.github/workflows/update.yml   saatlik güncelleme + Pages dağıtımı
```

## Yerel çalıştırma
```powershell
pip install -r requirements.txt
python build_data.py
# pwa/index.html dosyasını tarayıcıda açın (veya: python -m http.server 8080 --directory pwa)
```

## GitHub Pages
1. Actions sekmesi → "Veriyi güncelle ve yayınla" → **Run workflow** (ilk çalıştırma).
2. Settings → Pages → Source: **GitHub Actions**.
3. Yayın adresi: `https://<kullanici>.github.io/<repo>/`
4. Telefonda Chrome ile aç → menü → **Ana ekrana ekle**.

## Uyarı
Teknik gösterge yazılımıdır; yatırım tavsiyesi değildir. Backtest sonuçları
geçmişe dayanır ve geleceği garanti etmez. Kaldıraç kullanmayın.
