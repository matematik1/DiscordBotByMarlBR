#!/bin/sh
# Стискання GIF без помітної втрати якості (потрібен gifsicle: pip install gifsicle-bin).
# Запуск з кореня проєкту: sh tools/optimize_gifs.sh
find assets video -name '*.gif' | while read -r f; do
  gifsicle -O3 --lossy=80 "$f" -o "$f.tmp" 2>/dev/null && mv "$f.tmp" "$f"
done
