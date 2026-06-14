#!/usr/bin/env python3
"""
Günlük özet: Lødingen'in günün tüm namaz vakitlerini tek mesaj olarak
tüm abonelere gönderir. (Her sabah 1 kez çalıştırılmak üzere.)

Kullanım:
    python3 bot.py            # bugünün vakitlerini abonelere gönder
    python3 bot.py --test     # mesajı sadece ekrana yaz
    python3 bot.py --date 14-06-2026
"""
import argparse
import sys
from datetime import datetime

import core
from core import load_env, now_oslo, get_day, format_day, broadcast


def run_daily(d=None, test: bool = False) -> bool:
    """Verilen günün (varsayılan bugün) özetini abonelere gönder."""
    d = d or now_oslo().date()
    row = get_day(d)
    if not row:
        print(f"{d.strftime('%d-%m-%Y')} için vakit yok.", file=sys.stderr)
        return False
    hl = core.current_block_field(row) if d == now_oslo().date() else None
    text = format_day(row, d, highlight=hl)
    rich = core.table_day(row, d, highlight=hl)
    if test:
        print(text)
        return True
    ok, total = broadcast(text, rich_html=rich)
    print(f"Günlük özet ✓ {ok}/{total} abone ({d.strftime('%d-%m-%Y')})")
    return bool(ok)


def main() -> int:
    load_env()
    p = argparse.ArgumentParser(description="Lødingen günlük namaz vakti özeti")
    p.add_argument("--test", action="store_true", help="Göndermeden ekrana yaz")
    p.add_argument("--date", help="Gün (DD-MM-YYYY), varsayılan bugün")
    args = p.parse_args()

    d = datetime.strptime(args.date, "%d-%m-%Y").date() if args.date else now_oslo().date()

    try:
        ok = run_daily(d, test=args.test)
    except Exception as e:
        print(f"API'ye ulaşılamadı: {e}", file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
