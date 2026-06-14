#!/usr/bin/env python3
"""
Lødingen namaz vakitleri — interaktif Telegram komut botu.

Telegram Bot API v10.1, long polling (getUpdates), HTML parse_mode.
Sadece Python stdlib. Sürekli çalışır (systemd / nohup ile).

Komutlar:
    /start      Botu başlat, bildirimlere abone ol
    /bugun      Bugünün vakitleri (tek mesaj)
    /yarin      Yarının vakitleri
    /sonraki    Sıradaki vakit ve kalan süre
    /hafta      7 günlük vakit listesi
    /abone      Otomatik bildirimleri aç
    /aboneiptal Otomatik bildirimleri kapat
    /yardim     Yardım

Çalıştırma:
    python3 tgbot.py
"""

import sys
import time
import traceback
from datetime import timedelta

import core
import notify
import bot as daily
from core import (
    load_env, cfg, now_oslo, send_message, tg_call,
    format_day, format_week, next_prayer, human_delta, esc,
    add_subscriber, remove_subscriber, load_subscribers, get_day,
)

COMMANDS = [
    {"command": "bugun",      "description": "Bugünün namaz vakitleri"},
    {"command": "yarin",      "description": "Yarının namaz vakitleri"},
    {"command": "sonraki",    "description": "Sıradaki vakit ve kalan süre"},
    {"command": "hafta",      "description": "7 günlük vakit listesi"},
    {"command": "abone",      "description": "Otomatik bildirimleri aç"},
    {"command": "aboneiptal", "description": "Otomatik bildirimleri kapat"},
    {"command": "yardim",     "description": "Yardım / komutlar"},
]

MENU_KEYBOARD = {"inline_keyboard": [
    [{"text": "📅 Bugün", "callback_data": "bugun"},
     {"text": "🌒 Yarın", "callback_data": "yarin"}],
    [{"text": "⏭️ Sıradaki", "callback_data": "sonraki"},
     {"text": "🗓️ Hafta", "callback_data": "hafta"}],
]}


def help_text() -> str:
    loc = esc(cfg("LOCATION_NAME", "Lødingen"))
    lines = [f"🕌 <b>{loc} Namaz Vakti Botu</b>", "",
             "Kullanılabilir komutlar:",
             "/bugun — Bugünün vakitleri",
             "/yarin — Yarının vakitleri",
             "/sonraki — Sıradaki vakit + kalan süre",
             "/hafta — 7 günlük liste",
             "/abone — Otomatik bildirimleri aç",
             "/aboneiptal — Bildirimleri kapat",
             "/yardim — Bu mesaj", "",
             "<i>Kaynak: bonnetid.no (IRN)</i>"]
    return "\n".join(lines)


def day_reply(offset_days: int) -> tuple[str, str | None]:
    """(fallback_text, rich_html) döndürür. Bugün ise aktif vakit kalın."""
    now = now_oslo()
    d = now.date() + timedelta(days=offset_days)
    row = get_day(d)
    if not row:
        return f"⚠️ {d.strftime('%d-%m-%Y')} için vakit bulunamadı.", None
    hl = core.current_block_field(row, now) if offset_days == 0 else None
    return (format_day(row, d, highlight=hl),
            core.table_day(row, d, highlight=hl))


def sonraki_message() -> str:
    nxt = next_prayer()
    if not nxt:
        return "⚠️ Sıradaki vakit hesaplanamadı."
    label, emoji, t, td = nxt
    loc = esc(cfg("LOCATION_NAME", "Lødingen"))
    return (f"⏭️ <b>{loc} — Sıradaki Vakit</b>\n\n"
            f"{emoji} <b>{label}:</b> <code>{esc(t)}</code>\n"
            f"⏳ Kalan süre: <b>{human_delta(td)}</b>")


def handle_command(text: str, chat_id) -> tuple[str, str | None, dict | None]:
    """Komutu işle, (fallback_text, rich_html, reply_markup) döndür."""
    cmd = text.strip().split()[0].lstrip("/").split("@")[0].lower()

    if cmd in ("start", "basla"):
        added = add_subscriber(chat_id)
        durum = ("✅ Otomatik bildirimlere abone oldun! Her gün vakitler ve "
                 "her namaz vaktinde anlık hatırlatma alacaksın."
                 if added else "ℹ️ Zaten abonesin.")
        return (f"👋 <b>Hoş geldin!</b>\n\n{durum}\n\n{help_text()}",
                None, MENU_KEYBOARD)
    if cmd in ("bugun", "bugün"):
        fb, rich = day_reply(0)
        return fb, rich, MENU_KEYBOARD
    if cmd in ("yarin", "yarın"):
        fb, rich = day_reply(1)
        return fb, rich, MENU_KEYBOARD
    if cmd == "sonraki":
        return sonraki_message(), None, MENU_KEYBOARD
    if cmd == "hafta":
        today = now_oslo().date()
        return format_week(today), core.table_week(today), MENU_KEYBOARD
    if cmd == "abone":
        added = add_subscriber(chat_id)
        return ("✅ Abone oldun." if added else "ℹ️ Zaten abonesin."), None, MENU_KEYBOARD
    if cmd in ("aboneiptal", "iptal"):
        removed = remove_subscriber(chat_id)
        return ("🚫 Aboneliğin iptal edildi." if removed
                else "ℹ️ Zaten abone değilsin."), None, None
    if cmd in ("yardim", "yardım", "help"):
        return help_text(), None, MENU_KEYBOARD
    return ("❓ Bilinmeyen komut. /yardim yazabilirsin.", None, MENU_KEYBOARD)


def reply_to(chat_id, fallback: str, rich: str | None, markup: dict | None) -> None:
    if rich:
        core.deliver(chat_id, rich, fallback, reply_markup=markup)
    else:
        send_message(chat_id, fallback, reply_markup=markup)


def process_update(upd: dict) -> None:
    # 1) normal mesaj / komut
    msg = upd.get("message")
    if msg and "text" in msg:
        chat_id = msg["chat"]["id"]
        text = msg["text"]
        if text.startswith("/"):
            reply_to(chat_id, *handle_command(text, chat_id))
        return

    # 2) inline buton (callback)
    cb = upd.get("callback_query")
    if cb:
        data = cb.get("data", "")
        chat_id = cb["message"]["chat"]["id"]
        # butona basıldı bildirimi (yükleniyor animasyonunu kapatır)
        tg_call("answerCallbackQuery", {"callback_query_id": cb["id"]})
        reply_to(chat_id, *handle_command(data, chat_id))


def run_background_tasks() -> None:
    """Her döngüde: giriş/çıkış uyarıları + günlük özet (zamanı gelmişse)."""
    now = now_oslo()
    # 1) giriş / çıkış bildirimleri
    notify.run_tick(now=now)
    # 2) günlük özet (gün içinde bir kez, DAILY_SUMMARY_TIME'dan sonra)
    daily_time = cfg("DAILY_SUMMARY_TIME", "04:00")
    try:
        dh, dm = map(int, daily_time.split(":"))
    except ValueError:
        return
    target = now.replace(hour=dh, minute=dm, second=0, microsecond=0)
    # sadece hedef saat ile +2 saat arasında gönder (gün ortası restart spam'ini önler)
    if not (target <= now < target + timedelta(hours=2)):
        return
    state = notify.load_state()
    if state.get("daily_sent") == now.date().isoformat():
        return
    if daily.run_daily(now.date()):
        state["daily_sent"] = now.date().isoformat()
        notify.save_state(state)


def main() -> int:
    load_env()
    token = cfg("TELEGRAM_BOT_TOKEN")
    if not token:
        print("HATA: TELEGRAM_BOT_TOKEN yok (config.env).", file=sys.stderr)
        return 2

    # komut menüsünü kaydet
    r = tg_call("setMyCommands", {"commands": COMMANDS})
    print("setMyCommands:", "ok" if r.get("ok") else r)

    me = tg_call("getMe", {})
    if me.get("ok"):
        print(f"Bot başladı: @{me['result'].get('username')} — "
              f"{len(load_subscribers())} abone")

    offset = None
    while True:
        try:
            params = {"timeout": 30, "allowed_updates": ["message", "callback_query"]}
            if offset is not None:
                params["offset"] = offset
            resp = tg_call("getUpdates", params, timeout=40)
            if not resp.get("ok"):
                print("getUpdates hata:", resp, file=sys.stderr)
                time.sleep(3)
                continue
            for upd in resp["result"]:
                offset = upd["update_id"] + 1  # offset'i daima ilerlet
                try:
                    process_update(upd)
                except Exception:
                    traceback.print_exc()
            # her tur sonunda arka plan görevleri (~30 sn'de bir)
            try:
                run_background_tasks()
            except Exception:
                traceback.print_exc()
        except KeyboardInterrupt:
            print("\nDurduruldu.")
            return 0
        except Exception:
            traceback.print_exc()
            time.sleep(3)


if __name__ == "__main__":
    raise SystemExit(main())
