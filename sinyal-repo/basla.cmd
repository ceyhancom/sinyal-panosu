@echo off
chcp 65001 >nul
title Sinyal Panosu
cd /d "%~dp0pwa"

echo Yerel sunucu 8080 portunda baslatiliyor...
echo Tarayici acilacak. Kapatmak icin bu pencereyi kapatin.
echo.

start "" "http://localhost:8080/index.html"
python -m http.server 8080

if errorlevel 1 (
  echo.
  echo HATA: Python bulunamadi ya da 8080 portu dolu.
  echo 8081 ile denemek icin: python -m http.server 8081
  pause
)
