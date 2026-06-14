# 🕌 Namaz Vakti Telegram Botu

[bonnetid.no](https://bonnetid.no) (IRN) API'sini kullanarak Norveç'teki bir
konumun (varsayılan **Lødingen**) namaz vakitlerini Telegram'a gönderen,
komutlara cevap veren bir bot. Saf Python **standart kütüphane** — harici
bağımlılık yok.

## ✨ Özellikler

- **Komutlar:** `/bugun`, `/yarin`, `/sonraki`, `/hafta`, `/abone`, `/aboneiptal`, `/yardim`
- **Native tablolar** — günlük ve haftalık vakitler Telegram'ın yeni
  *Rich Messages* (`sendRichMessage`) tablo formatında; desteklemeyen
  istemcilerde otomatik düz metne düşer
- **Aktif vakit vurgusu** — `/bugun`'de içinde bulunulan vakit **kalın**
- **Anlık bildirimler** (abonelere otomatik):
  - 🕌 *Vakit girdi* — namaz vakti girdiği an
  - ⏳ *Çıkmak üzere* — vakit çıkmadan N dk önce (varsayılan 30)
- **Günlük özet** — her sabah belirlenen saatte tüm vakitler tek mesaj
- **Kendi kendine abonelik** — kullanıcı `/start` deyince listeye eklenir;
  botu engelleyen otomatik çıkarılır
- **Tek process** — komutlar, bildirimler ve günlük özet hepsi `tgbot.py`
  içinde; ayrı cron'a gerek yok
- Saat hesabı **Europe/Oslo**

## 🚀 Kurulum

### 1. Bot oluştur
Telegram'da [@BotFather](https://t.me/BotFather) → `/newbot` → **bot token** al.

### 2. Yapılandır
```bash
cp config.env.example config.env
# config.env içine TELEGRAM_BOT_TOKEN'ı yaz
```

Başka bir konum için id'yi bul:
```bash
python3 list_locations.py oslo
# çıkan id'yi config.env > LOCATION_ID / LOCATION_NAME alanlarına yaz
```

### 3. Çalıştır
```bash
python3 tgbot.py
```
Telegram'da bota `/start` yaz — abone olursun ve komutlar açılır.

> Not: Bir bot, kendisine önce mesaj yazmamış (Start'a basmamış) kullanıcıya
> mesaj gönderemez. Bu Telegram'ın kuralıdır.

## 🔁 Sürekli çalıştırma (systemd, kullanıcı servisi)

`~/.config/systemd/user/namaz-tgbot.service`:
```ini
[Unit]
Description=Namaz Vakti Telegram Botu
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=%h/namaz
ExecStart=/usr/bin/python3 -u %h/namaz/tgbot.py
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
```
(`%h` = ev dizini; depoyu `~/namaz` altına koyduğunu varsayar.)

```bash
systemctl --user daemon-reload
systemctl --user enable --now namaz-tgbot
loginctl enable-linger            # oturum kapansa / makine açılınca da çalışsın

# yönetim
systemctl --user status namaz-tgbot
journalctl --user -u namaz-tgbot -f      # canlı log
systemctl --user restart namaz-tgbot     # kod/config değişince
```

## ⚙️ Ayarlar (`config.env`)

| Anahtar | Açıklama |
|---|---|
| `TELEGRAM_BOT_TOKEN` | BotFather token (zorunlu) |
| `TELEGRAM_CHAT_ID` | Başlangıç abone(ler)i, virgülle; boş bırakılabilir |
| `LOCATION_ID` / `LOCATION_NAME` | bonnetid konumu (varsayılan Lødingen / 261) |
| `REMINDER_BEFORE_END_MIN` | Çıkış uyarısı kaç dk önce (0 = kapalı) |
| `DAILY_SUMMARY_TIME` | Günlük özet saati (HH:MM, Oslo) |
| `BONNETID_API_TOKEN` | İsteğe bağlı; boşsa public web token kullanılır |

## 📁 Dosyalar

| Dosya | Görev |
|---|---|
| `tgbot.py` | Ana bot: komutlar + bildirimler + günlük özet (long polling) |
| `core.py` | Ortak çekirdek: API, mesaj/tablo formatları, abone yönetimi, Telegram |
| `bot.py` | Günlük özeti tek seferlik gönderir (`--test`, `--date` destekli) |
| `notify.py` | Giriş/çıkış bildirim kontrolü (tek tur, `--test`) |
| `get_chat_id.py` | Chat id bulma yardımcısı |
| `list_locations.py` | bonnetid konum/id listesi-arama |

Çalışma anında üretilen ve **commit edilmeyen** dosyalar: `config.env`,
`subscribers.json`, `namaz_state.json`.

## 📜 Lisans

[MIT](LICENSE). Namaz vakti verisi: [bonnetid.no](https://bonnetid.no) (IRN).
Bu proje bonnetid.no / IRN ile resmi bir bağlantıya sahip değildir.
