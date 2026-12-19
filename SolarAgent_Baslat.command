#!/bin/zsh
# Tek tıkla SolarAgent AI Web Sunucusu Başlatıcı (macOS)
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" || exit 1

if lsof -Pi :8000 -sTCP:LISTEN -t >/dev/null 2>&1 ; then
  echo "☀️  SolarAgent AI zaten çalışıyor -> http://127.0.0.1:8000 açılıyor..."
  open "http://127.0.0.1:8000"
  exit 0
fi

echo "☀️  SolarAgent AI v4.0 başlatılıyor (Kapatmak için bu pencereyi kapatın veya Ctrl+C basın)..."
"$DIR/.venv/bin/python" "$DIR/run_web.py"
