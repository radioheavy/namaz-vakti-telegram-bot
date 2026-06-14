#!/usr/bin/env python3
"""
bonnetid.no konumlarını listeler / arar. Kendi şehrinin LOCATION_ID'sini
bulmak için kullan.

    python3 list_locations.py            # tüm konumlar
    python3 list_locations.py oslo       # "oslo" içerenleri ara
"""
import sys
import core


def main() -> int:
    core.load_env()
    token = core.cfg("BONNETID_API_TOKEN", core.DEFAULT_API_TOKEN)
    import json
    import urllib.request
    req = urllib.request.Request(f"{core.API_BASE}/locations/",
                                 headers={"Api-Token": token, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        items = json.loads(r.read().decode("utf-8"))

    q = " ".join(sys.argv[1:]).lower().strip()
    hits = [x for x in items if not q or q in x.get("name", "").lower()
            or q in x.get("kommune", "").lower()]
    print(f"{'ID':>5}  {'İsim':22} {'Fylke'}")
    for x in sorted(hits, key=lambda x: x.get("name", "")):
        print(f"{x['pk']:>5}  {x['name']:22} {x.get('fylke','')}")
    print(f"\n{len(hits)} konum. config.env içindeki LOCATION_ID'ye id'yi yaz.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
