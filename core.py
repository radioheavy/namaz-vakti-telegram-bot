#!/usr/bin/env python3
"""
Ortak çekirdek: config, bonnetid.no API erişimi, mesaj formatları, abone
yönetimi ve Telegram gönderimi. bot.py / notify.py / tgbot.py bunu kullanır.

Sadece Python standart kütüphanesi. Telegram Bot API v10.1, HTML parse_mode.
"""

import json
import os
import urllib.request
import urllib.error
from datetime import datetime, timedelta, date
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Europe/Oslo")
except Exception:  # pragma: no cover
    TZ = None

BASE_DIR = Path(__file__).resolve().parent
API_BASE = "https://api.bonnetid.no"
TG_API = "https://api.telegram.org"
DEFAULT_API_TOKEN = "92affaa6-0e9b-4402-8d8a-0fcd8d9e91ec"  # bonnetid.no public web token
SUBSCRIBERS_FILE = BASE_DIR / "subscribers.json"

# (API alanı, Türkçe etiket, emoji)  — Güneş dahil tam liste
PRAYERS = [
    ("fajr",           "İmsak / Sabah", "🌅"),
    ("shuruq_sunrise", "Güneş",         "☀️"),
    ("duhr",           "Öğle",          "🕛"),
    ("asr",            "İkindi",        "🌤️"),
    ("maghrib",        "Akşam",         "🌇"),
    ("isha",           "Yatsı",         "🌙"),
]
# Vakit ping'i atılacaklar (Güneş hariç gerçek 5 namaz)
PING_PRAYERS = [(f, l, e) for f, l, e in PRAYERS if f != "shuruq_sunrise"]

TR_MONTHS = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
             "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
TR_WEEKDAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma",
               "Cumartesi", "Pazar"]
TR_WEEKDAYS_SHORT = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


# ---------------------------------------------------------------- config
def load_env(path: Path = BASE_DIR / "config.env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def cfg(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def now_oslo() -> datetime:
    return datetime.now(TZ) if TZ else datetime.now()


# ---------------------------------------------------------------- HTML
def esc(s: object) -> str:
    """Telegram HTML parse_mode için < > & kaçışı."""
    return (str(s).replace("&", "&amp;")
                  .replace("<", "&lt;")
                  .replace(">", "&gt;"))


# ---------------------------------------------------------------- API
def fetch_month(year: int, month: int,
                location_id: str | None = None,
                api_token: str | None = None) -> list:
    location_id = location_id or cfg("LOCATION_ID", "261")
    api_token = api_token or cfg("BONNETID_API_TOKEN", DEFAULT_API_TOKEN)
    url = f"{API_BASE}/prayertimes/{location_id}/{year}/{month}/"
    req = urllib.request.Request(url, headers={
        "Api-Token": api_token, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def get_day(d: date) -> dict | None:
    """Verilen güne ait namaz vakti kaydını döndür (ay verisinden seçer)."""
    rows = fetch_month(d.year, d.month)
    key = d.strftime("%d-%m-%Y")
    for row in rows:
        if row.get("date") == key:
            return row
    return None


# ---------------------------------------------------------------- mesaj formatları
def format_day(row: dict, d: date, location_name: str | None = None,
               highlight: str | None = None) -> str:
    location_name = location_name or cfg("LOCATION_NAME", "Lødingen")
    weekday = TR_WEEKDAYS[d.weekday()]
    out = [f"🕌 <b>{esc(location_name)} Namaz Vakitleri</b>",
           f"📅 {d.day} {TR_MONTHS[d.month]} {d.year}, {weekday}"]
    if row.get("hijri_date"):
        out[-1] += f"  ·  Hicri: {esc(row['hijri_date'])}"
    out.append("")
    for field, label, emoji in PRAYERS:
        val = esc(row.get(field) or "—")
        if field == highlight:
            out.append(f"▶️ {emoji} <b>{label}: {val}</b>  ⬅️")
        else:
            out.append(f"{emoji} <b>{label}:</b> <code>{val}</code>")
    out.append("")
    out.append("<i>Kaynak: bonnetid.no (IRN)</i>")
    return "\n".join(out)


def format_week(start: date, location_name: str | None = None) -> str:
    location_name = location_name or cfg("LOCATION_NAME", "Lødingen")
    out = [f"🗓️ <b>{esc(location_name)} — 7 Günlük Vakitler</b>",
           "<i>Sabah · Öğle · İkindi · Akşam · Yatsı</i>", ""]
    # ayları cache'le
    cache: dict[tuple[int, int], list] = {}
    for i in range(7):
        d = start + timedelta(days=i)
        key = (d.year, d.month)
        if key not in cache:
            cache[key] = fetch_month(d.year, d.month)
        row = next((r for r in cache[key] if r.get("date") == d.strftime("%d-%m-%Y")), None)
        wd = TR_WEEKDAYS_SHORT[d.weekday()]
        if not row:
            out.append(f"<b>{d.day:02d}.{d.month:02d} {wd}</b>  —")
            continue
        vals = " · ".join(esc(row.get(f) or "—") for f in
                          ("fajr", "duhr", "asr", "maghrib", "isha"))
        out.append(f"<b>{d.day:02d}.{d.month:02d} {wd}</b>  <code>{vals}</code>")
    return "\n".join(out)


def _parse_hhmm(v: str):
    try:
        h, m = v.strip().split(":")
        return int(h), int(m)
    except Exception:
        return None


def current_block_field(row: dict, now: datetime | None = None) -> str:
    """Şu an içinde bulunduğumuz vaktin alan adı (en son başlamış vakit).
    Hiçbiri başlamadıysa (gece, İmsak öncesi) gece boyu süren Yatsı."""
    now = now or now_oslo()
    best, best_dt = None, None
    for field, _, _ in PRAYERS:
        hhmm = _parse_hhmm(row.get(field, ""))
        if not hhmm:
            continue
        dt = now.replace(hour=hhmm[0], minute=hhmm[1], second=0, microsecond=0)
        if dt <= now and (best_dt is None or dt > best_dt):
            best, best_dt = field, dt
    return best or "isha"


def next_prayer(now: datetime | None = None) -> tuple[str, str, str, timedelta] | None:
    """(etiket, emoji, saat, kalan süre) — bugünde kalan ilk vakit, yoksa
    yarının ilk vakti (İmsak)."""
    now = now or now_oslo()
    today = now.date()
    row = get_day(today)
    if row:
        for field, label, emoji in PING_PRAYERS:
            hhmm = _parse_hhmm(row.get(field, ""))
            if not hhmm:
                continue
            t = now.replace(hour=hhmm[0], minute=hhmm[1], second=0, microsecond=0)
            if t > now:
                return (label, emoji, row[field], t - now)
    # bugün bitti -> yarının İmsak'ı
    tomorrow = today + timedelta(days=1)
    row2 = get_day(tomorrow)
    if row2:
        hhmm = _parse_hhmm(row2.get("fajr", ""))
        if hhmm:
            t = (now + timedelta(days=1)).replace(
                hour=hhmm[0], minute=hhmm[1], second=0, microsecond=0)
            return ("İmsak / Sabah", "🌅", row2["fajr"], t - now)
    return None


def human_delta(td: timedelta) -> str:
    total = int(td.total_seconds())
    h, m = total // 3600, (total % 3600) // 60
    if h and m:
        return f"{h} saat {m} dk"
    if h:
        return f"{h} saat"
    return f"{m} dk"


# ---------------------------------------------------------------- aboneler
def load_subscribers() -> list[str]:
    if SUBSCRIBERS_FILE.exists():
        try:
            data = json.loads(SUBSCRIBERS_FILE.read_text(encoding="utf-8"))
            return [str(x) for x in data]
        except Exception:
            pass
    # ilk kez: config'teki seed id'lerle başla
    seed = [c.strip() for c in cfg("TELEGRAM_CHAT_ID", "").split(",") if c.strip()]
    if seed:
        save_subscribers(seed)
    return seed


def save_subscribers(ids: list[str]) -> None:
    SUBSCRIBERS_FILE.write_text(
        json.dumps(sorted(set(map(str, ids))), ensure_ascii=False, indent=2),
        encoding="utf-8")


def add_subscriber(chat_id) -> bool:
    ids = load_subscribers()
    if str(chat_id) in ids:
        return False
    ids.append(str(chat_id))
    save_subscribers(ids)
    return True


def remove_subscriber(chat_id) -> bool:
    ids = load_subscribers()
    if str(chat_id) not in ids:
        return False
    ids = [i for i in ids if i != str(chat_id)]
    save_subscribers(ids)
    return True


# ---------------------------------------------------------------- Telegram
def tg_call(method: str, params: dict, token: str | None = None,
            timeout: int = 35) -> dict:
    token = token or cfg("TELEGRAM_BOT_TOKEN")
    url = f"{TG_API}/bot{token}/{method}"
    data = json.dumps(params).encode("utf-8")
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            return json.loads(body)
        except Exception:
            return {"ok": False, "error_code": e.code, "description": body}


def send_message(chat_id, text: str, token: str | None = None,
                 reply_markup: dict | None = None) -> dict:
    params = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
              "disable_web_page_preview": True}
    if reply_markup:
        params["reply_markup"] = reply_markup
    return tg_call("sendMessage", params, token=token)


def send_rich(chat_id, html: str, token: str | None = None,
              reply_markup: dict | None = None) -> dict:
    """sendRichMessage (Bot API 10.x) — HTML içerikli zengin mesaj (tablo destekli)."""
    params = {"chat_id": chat_id, "rich_message": {"html": html}}
    if reply_markup:
        params["reply_markup"] = reply_markup
    return tg_call("sendRichMessage", params, token=token)


def deliver(chat_id, rich_html: str, fallback_text: str,
            token: str | None = None, reply_markup: dict | None = None) -> dict:
    """Önce zengin (tablolu) mesaj dener; desteklenmiyorsa düz HTML'e düşer."""
    r = send_rich(chat_id, rich_html, token=token, reply_markup=reply_markup)
    if r.get("ok"):
        return r
    # zengin mesaj başarısızsa (eski client / kapalı özellik) düz metne düş
    return send_message(chat_id, fallback_text, token=token, reply_markup=reply_markup)


def broadcast(text: str, token: str | None = None,
              rich_html: str | None = None) -> tuple[int, int]:
    """Tüm abonelere gönder. (başarılı, toplam) döndürür. 403 olanı listeden çıkarır."""
    ids = load_subscribers()
    ok = 0
    drop = []
    for cid in ids:
        if rich_html:
            resp = deliver(cid, rich_html, text, token=token)
        else:
            resp = send_message(cid, text, token=token)
        if resp.get("ok"):
            ok += 1
        elif resp.get("error_code") in (403, 400):
            # kullanıcı botu engellemiş / chat yok -> listeden çıkar
            drop.append(cid)
    if drop:
        save_subscribers([i for i in ids if i not in drop])
    return ok, len(ids)


# ---------------------------------------------------------------- tablo (rich) formatları
def table_day(row: dict, d: date, location_name: str | None = None,
              highlight: str | None = None) -> str:
    """Günlük vakitler için HTML tablo (sendRichMessage).
    highlight verilirse o vaktin satırı kalın (bold) gösterilir."""
    location_name = location_name or cfg("LOCATION_NAME", "Lødingen")
    weekday = TR_WEEKDAYS[d.weekday()]
    hijri = f" · Hicri {esc(row['hijri_date'])}" if row.get("hijri_date") else ""
    rows_html = ""
    for f, label, emoji in PRAYERS:
        name, val = f"{emoji} {label}", esc(row.get(f) or "—")
        if f == highlight:
            name, val = f"<b>{name}</b>", f"<b>{val}</b>"
        rows_html += (f'<tr><td align="left">{name}</td>'
                      f'<td align="center">{val}</td></tr>')
    return (f"<h3>🕌 {esc(location_name)} Namaz Vakitleri</h3>"
            f"<p>📅 {d.day} {TR_MONTHS[d.month]} {d.year}, {weekday}{hijri}</p>"
            f'<table><tr><th align="left">Vakit</th>'
            f'<th align="center">Saat</th></tr>{rows_html}</table>')


def table_week(start: date, location_name: str | None = None) -> str:
    """7 günlük vakitler için HTML tablo (gün × vakit)."""
    location_name = location_name or cfg("LOCATION_NAME", "Lødingen")
    cache: dict[tuple[int, int], list] = {}
    body = ""
    for i in range(7):
        d = start + timedelta(days=i)
        key = (d.year, d.month)
        if key not in cache:
            cache[key] = fetch_month(d.year, d.month)
        row = next((r for r in cache[key]
                    if r.get("date") == d.strftime("%d-%m-%Y")), None)
        wd = TR_WEEKDAYS_SHORT[d.weekday()]
        gun = f"{d.day:02d}.{d.month:02d} {wd}"
        bugun = (d == start)  # ilk gün = bugün -> kalın
        if not row:
            body += (f'<tr><td align="left">{gun}</td>'
                     + '<td align="center">—</td>' * 5 + "</tr>")
            continue
        cells = "".join(f'<td align="center">{esc(row.get(f) or "—")}</td>'
                        for f in ("fajr", "duhr", "asr", "maghrib", "isha"))
        gun_cell = f"<b>{gun}</b>" if bugun else gun
        if bugun:
            cells = "".join(f'<td align="center"><b>{esc(row.get(f) or "—")}</b></td>'
                            for f in ("fajr", "duhr", "asr", "maghrib", "isha"))
        body += f'<tr><td align="left">{gun_cell}</td>{cells}</tr>'
    return (f"<h3>🗓️ {esc(location_name)} — 7 Günlük Vakitler</h3>"
            f'<table><tr><th align="left">Gün</th><th align="center">Sabah</th>'
            f'<th align="center">Öğle</th><th align="center">İkindi</th>'
            f'<th align="center">Akşam</th><th align="center">Yatsı</th></tr>{body}</table>')
