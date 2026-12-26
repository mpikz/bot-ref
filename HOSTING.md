# Pasang bot di server (Ubuntu)

Ganti `KUNCI` dengan lokasi file kunci SSH dan `IP` dengan alamat IP server.

## 1. Kirim file dari PC (PowerShell)

```powershell
ssh -i "KUNCI" ubuntu@IP "mkdir -p bot"
```

```powershell
cd "C:\bot ref"; scp -i "KUNCI" bot.py requirements.txt .env bot.service ubuntu@IP:bot/
```

File `akun.session` tidak usah dikirim. Login Telegram dilakukan ulang di server.

## 2. Masuk ke server

```powershell
ssh -i "KUNCI" ubuntu@IP
```

## 3. Di server: pasang dan login sekali

```bash
sudo apt update && sudo apt install -y python3-venv
cd ~/bot
python3 -m venv venv
venv/bin/pip install -r requirements.txt
chmod 600 .env
venv/bin/python bot.py
```

Matikan dulu bot di PC (`Ctrl+C`), lalu masukkan nomor HP dan kode Telegram.
Setelah muncul `Telegram (grup/channel): memantau`, tekan `Ctrl+C`.

## 4. Di server: jalankan 24 jam

```bash
chmod 600 ~/bot/akun.session
sudo cp ~/bot/bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now bot
```

Bot sekarang otomatis hidup lagi kalau error atau server restart.

## Perintah sehari-hari

| Keperluan | Perintah |
|---|---|
| Lihat status | `systemctl status bot` |
| Lihat log | `journalctl -u bot -f` |
| Restart (setelah ubah `.env` atau `bot.py`) | `sudo systemctl restart bot` |
| Matikan | `sudo systemctl disable --now bot` |
