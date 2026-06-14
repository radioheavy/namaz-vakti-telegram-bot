#!/usr/bin/env python3
"""
Telegram chat id bulma yardımcısı.

1) Telegram'da botuna bir mesaj gönder (ör. "merhaba"). Kanal için botu
   kanala admin yap ve kanala bir mesaj at.
2) Bu scripti çalıştır:  python3 get_chat_id.py
   (TELEGRAM_BOT_TOKEN config.env'de tanımlı olmalı.)
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

# config.env'den token oku
cfg = Path(__file__).resolve().parent / "config.env"
if cfg.exists():
    for line in cfg.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

token = os.environ.get("TELEGRAM_BOT_TOKEN")
if not token:
    print("HATA: TELEGRAM_BOT_TOKEN ayarlı değil (config.env).", file=sys.stderr)
    raise SystemExit(2)

url = f"https://api.telegram.org/bot{token}/getUpdates"
with urllib.request.urlopen(url, timeout=30) as r:
    data = json.loads(r.read().decode("utf-8"))

if not data.get("ok"):
    print("Telegram hatası:", data)
    raise SystemExit(1)

results = data.get("result", [])
if not results:
    print("Henüz güncelleme yok. Botuna bir mesaj gönder, sonra tekrar çalıştır.")
    raise SystemExit(0)

seen = {}
for upd in results:
    msg = upd.get("message") or upd.get("channel_post") or {}
    chat = msg.get("chat", {})
    if chat:
        seen[chat.get("id")] = chat.get("title") or chat.get("username") or chat.get("first_name", "")

print("Bulunan chat id'ler:")
for cid, name in seen.items():
    print(f"  {cid}   ({name})")
print("\nBunu config.env içindeki TELEGRAM_CHAT_ID alanına yaz.")
