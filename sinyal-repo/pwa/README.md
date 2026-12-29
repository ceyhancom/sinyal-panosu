# Sinyal Panosu — kurulum notları

## Yerel deneme
```bash
cd pwa
python3 -m http.server 8080
# tarayıcı: http://localhost:8080
```

## Telefona kurulum (PWA)
1. Klasörü bir HTTPS adresine koy: GitHub Pages, Vercel veya Cloudflare Pages (ücretsiz).
2. Android Chrome'da aç → menü → **Ana ekrana ekle**.
3. Uygulama tam ekran açılır; `service worker` çevrimdışı kabuğu önbelleğe alır.

## Veriyi güncelleme
```bash
python3 build_data.py     # pwa/data.json dosyasını Binance verisiyle yeniler
```
Telefonlar `data.json` dosyasını her açılışta ağdan çeker, ağ yoksa önbellekten okur.
Otomatik güncelleme için bu komutu bir zamanlayıcıya (cron / GitHub Actions schedule) bağla
ve `data.json` dosyasını yayınlanan klasöre kopyala.

## Dosyalar
- `index.html` — arayüz (tek dosya, harici bağımlılık yok)
- `manifest.json` — PWA kimliği
- `sw.js` — service worker (shell cache + data network-first)
- `data.json` — canlı veri (build_data.py üretir)
- `icon-192.png`, `icon-512.png`

## Uyarı
Teknik gösterge; yatırım tavsiyesi değildir. Backtest sonuçları geçmişe dayanır, geleceği garanti etmez.
