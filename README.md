# bot-ref

Bot Telegram yang memantau link guest pass Claude (`claude.ai/referral/...`) dan kode undangan Muse, lalu mengirimnya ke chat Telegram-mu. Tiap link atau kode hanya dikirim sekali.

Bot hanya memberi notifikasi. Klaim tetap dilakukan sendiri.

## Sumber

| Sumber | Dicek | Yang dicari | Perlu |
|---|---|---|---|
| Grup/channel Telegram | langsung, plus tiap 3 detik untuk `TG_CEK` | Claude, Muse | `TG_API_ID`, `TG_API_HASH` |
| Bluesky | langsung | Claude, Muse | - |
| Hacker News | 15 detik | Claude | - |
| GitHub | 30 detik | Claude | - |
| X | 10 detik | Claude | `X_BEARER_TOKEN` (berbayar) |
| YouTube | 15 menit | Claude | `YOUTUBE_API_KEY` |

## Pasang

Butuh Python 3.

```powershell
pip install -r requirements.txt
```

```powershell
Copy-Item .env.example .env
```

1. Buat bot lewat `@BotFather`, lalu isi `BOT_TOKEN` di `.env`.
2. Kirim `/start` ke botmu, jalankan `python bot.py chatid`, lalu isi `CHAT_ID`.
3. Coba dengan `python bot.py tes`.
4. Jalankan dengan `python bot.py`.

Untuk memantau Telegram, ambil `api_id` dan `api_hash` di https://my.telegram.org. Saat pertama jalan, bot meminta nomor HP dan kode login.

`TG_CEK` berisi nama atau `@username` channel yang dicek tiap beberapa detik, dipisah koma.

Kirim `/start` ke bot untuk memastikan bot masih hidup. Jalankan **satu** bot saja: dua sekaligus menyebabkan error `database is locked`.

## Jalan 24 jam

Panduan pemasangan di server Ubuntu ada di [HOSTING.md](HOSTING.md).

## Uji

```powershell
python -m unittest test_bot
```

## Jangan dibagikan

`.env` berisi token bot, dan `akun.session` sama dengan akses penuh ke akun Telegram-mu. Keduanya sudah dikecualikan lewat `.gitignore`.

## Catatan klaim

- Guest pass Claude hanya untuk akun yang belum pernah trial atau berlangganan.
- Batalkan sebelum hari ke-7 supaya tidak ditagih.
