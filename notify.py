#!/usr/bin/env python3
"""
Vakit bildirimleri (her dakika çalışır, cron/systemd):

  1) GİRDİ      : namaz vakti girdiği an "… vakti girdi" pingi
  2) ÇIKIYOR    : vakit çıkmadan N dk önce "… çıkmak üzere, son N dk" uyarısı

Vaktin çıkışı = bir sonraki vaktin başlangıcı:
  Sabah→Güneş, Öğle→İkindi, İkindi→Akşam, Akşam→Yatsı, Yatsı→(o gün) İmsak.

Aynı olayı iki kez atmamak için namaz_state.json ile takip eder.
Saat hesabı Europe/Oslo. N dakika config.env'deki REMINDER_BEFORE_END_MIN
ile ayarlanır (varsayılan 45; 0 yaparsan çıkış uyarısı kapanır).

Kullanım:
    python3 notify.py            # o dakika için gereken bildirimleri at
    python3 notify.py --test     # ne olacağını ekrana yaz
"""
import argparse
import json
import sys
from datetime import timedelta

import core
from core import load_env, cfg, now_oslo, get_day, broadcast, esc, BASE_DIR

STATE_FILE = BASE_DIR / "namaz_state.json"
GRACE_MINUTES = 4  # cron gecikirse olayı kaçırmama toleransı

# (alan, kısa etiket, emoji) — giriş pingi atılacak 5 vakit
PRAYERS = [
    ("fajr",    "Sabah",   "🌅"),
    ("duhr",    "Öğle",    "🕛"),
    ("asr",     "İkindi",  "🌤️"),
    ("maghrib", "Akşam",   "🌇"),
    ("isha",    "Yatsı",   "🌙"),
]
# Her vaktin çıkış (bitiş) saatini veren alan
END_FIELD = {
    "fajr":    "shuruq_sunrise",  # Sabah, Güneş'te çıkar
    "duhr":    "asr",             # Öğle, İkindi'de çıkar
    "asr":     "maghrib",         # İkindi, Akşam'da çıkar
    "maghrib": "isha",            # Akşam, Yatsı'da çıkar
    "isha":    "fajr",            # Yatsı, (o gün) İmsak'ta çıkar
}


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(s: dict) -> None:
    STATE_FILE.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")


def parse_hhmm(v: str):
    try:
        h, m = v.strip().split(":")
        return int(h), int(m)
    except Exception:
        return None


def at(now, hhmm):
    return now.replace(hour=hhmm[0], minute=hhmm[1], second=0, microsecond=0)


def build_events(row: dict, now, warn_min: int) -> list[dict]:
    """Bugün için tüm bildirim olaylarını (giriş + çıkış) zamanıyla üret."""
    loc = esc(cfg("LOCATION_NAME", "Lødingen"))
    events = []
    for field, label, emoji in PRAYERS:
        start = parse_hhmm(row.get(field, ""))
        if start:
            events.append({
                "id": f"giris:{field}",
                "when": at(now, start),
                "text": (f"{emoji} <b>{loc}</b> — <b>{label}</b> vakti girdi! 🕌\n"
                         f"🕐 <code>{esc(row[field])}</code>"),
            })
        # çıkış uyarısı
        if warn_min > 0:
            end = parse_hhmm(row.get(END_FIELD[field], ""))
            if end:
                end_dt = at(now, end)
                events.append({
                    "id": f"cikis:{field}",
                    "when": end_dt - timedelta(minutes=warn_min),
                    "text": (f"⏳ <b>{loc}</b> — <b>{label}</b> vakti çıkmak üzere!\n"
                             f"Son <b>{warn_min} dk</b> · çıkış: "
                             f"<code>{esc(row[END_FIELD[field]])}</code>"),
                })
    return events


def run_tick(now=None, test: bool = False, verbose: bool = False) -> list[str]:
    """Bir kontrol turu: zamanı gelen giriş/çıkış olaylarını gönder.
    Gönderilen (ya da test modunda gönderilecek) olay id'lerini döndürür."""
    try:
        warn_min = int(cfg("REMINDER_BEFORE_END_MIN", "45"))
    except ValueError:
        warn_min = 45

    now = now or now_oslo()
    today = now.date()
    row = get_day(today)
    if not row:
        if verbose:
            print(f"{today} için vakit yok.", file=sys.stderr)
        return []

    state = load_state()
    if state.get("date") != today.isoformat():
        state = {"date": today.isoformat(), "sent": [],
                 "daily_sent": state.get("daily_sent")}
        save_state(state)

    events = build_events(row, now, warn_min)
    due = [e for e in events
           if e["id"] not in state["sent"]
           and e["when"] <= now < e["when"] + timedelta(minutes=GRACE_MINUTES + 1)]
    due.sort(key=lambda e: e["when"])

    if not due:
        if verbose:
            up = sorted([(e["when"].strftime("%H:%M"), e["id"]) for e in events
                         if e["id"] not in state["sent"] and e["when"] > now])
            print(f"[{now.strftime('%H:%M')}] gönderilecek yok. Sıradaki: {up[0] if up else '—'}")
        return []

    fired = []
    for e in due:
        if test:
            print("GÖNDER:", e["id"], "|", e["text"].replace("\n", " | "))
            fired.append(e["id"])
            continue
        ok, total = broadcast(e["text"])
        if ok:
            state["sent"].append(e["id"])
            fired.append(e["id"])
            print(f"✓ {e['id']} -> {ok}/{total} abone")
    if not test:
        save_state(state)
    return fired


def main() -> int:
    load_env()
    p = argparse.ArgumentParser()
    p.add_argument("--test", action="store_true")
    args = p.parse_args()
    try:
        run_tick(test=args.test, verbose=True)
    except Exception as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
