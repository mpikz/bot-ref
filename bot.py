"""Pemantau link guest pass Claude -> notifikasi Telegram.

Cara pakai:
  python bot.py chatid   # cari CHAT_ID (kirim pesan ke botmu dulu)
  python bot.py tes      # kirim pesan percobaan
  python bot.py          # mulai memantau
"""

import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path

FOLDER = Path(__file__).parent
FILE_SEEN = FOLDER / "seen.txt"

POLA_LINK = re.compile(r"claude\.ai/referral/([A-Za-z0-9_-]{6,})", re.IGNORECASE)

URL_JETSTREAM = (
    "wss://jetstream2.us-east.bsky.network/subscribe"
    "?wantedCollections=app.bsky.feed.post"
)
URL_HN = "https://hn.algolia.com/api/v1/search_by_date"
JEDA_HN = 15  # detik
JEDA_TG = 3  # detik
URL_X = "https://api.x.com/2/tweets/search/recent"
JEDA_X = 10  # detik
URL_GITHUB = "https://api.github.com/search/issues"
JEDA_GITHUB = 30  # detik. Tanpa kunci, batasnya 10 pencarian per menit.
URL_YOUTUBE = "https://www.googleapis.com/youtube/v3"
JEDA_YOUTUBE = 900  # detik. Kuota gratis sekitar 100 pencarian per hari.


CARA_KLAIM = """⚡ Cara klaim (buruan, siapa cepat dia dapat):
1. Buka link di atas, lalu login akun Claude gratis yang belum pernah trial atau berlangganan.
2. Siapkan kartu untuk verifikasi: VCC atau Google Pay (lebih praktis).
3. Cek totalnya harus $0.00. Kalau bukan, jangan lanjut.
4. Klik tombol berlangganan.
5. Selesai, Claude Pro aktif 7 hari.

⚠️ Batalkan langganan sebelum hari ke-7 supaya tidak ditagih."""


# Kode undangan Muse: 6 huruf besar/angka tepat setelah kata "code" atau "kode".
POLA_MUSE = re.compile(r"(?i:\b(?:code|kode))[\s:=#*`>\-]{1,6}([A-Z0-9]{6})\b")
BUKAN_KODE = {"TOKENS", "INVITE", "BELOW", "CLAUDE", "GRATIS"}

CARA_MUSE = """⚡ Cara pakai:
1. Daftar akun Muse baru.
2. Buka Settings, lalu masukkan kode di atas.
3. Lakukan segera. Kabarnya hanya bisa dalam 48 jam setelah daftar."""


def cari_muse(teks):
    teks = teks or ""
    if "muse" not in teks.lower():
        return []
    kode = dict.fromkeys(POLA_MUSE.findall(teks))
    return [f"muse:{k}" for k in kode if k not in BUKAN_KODE]


def cari_ref(teks):
    return cari_link(teks) + cari_muse(teks)


def cari_link(teks):
    """Ambil semua link referral unik dari sebuah teks."""
    kode = dict.fromkeys(POLA_LINK.findall(teks or ""))
    return [f"https://claude.ai/referral/{k}" for k in kode]


def muat_env(path=FOLDER / ".env"):
    if not path.exists():
        return
    for baris in path.read_text(encoding="utf-8-sig").splitlines():
        baris = baris.strip()
        if baris and not baris.startswith("#") and "=" in baris:
            kunci, nilai = baris.split("=", 1)
            os.environ.setdefault(kunci.strip(), nilai.strip().strip("\"'"))


def wajib(nama):
    nilai = os.environ.get(nama)
    if not nilai:
        sys.exit(f"{nama} belum diisi di file .env")
    return nilai


class Pengirim:
    """Kirim ke Telegram, tiap link hanya sekali (juga setelah restart)."""

    def __init__(self, sesi, token, chat_id, file_seen=FILE_SEEN):
        self.sesi = sesi
        self.url = f"https://api.telegram.org/bot{token}/sendMessage"
        self.chat_id = chat_id
        self.file_seen = file_seen
        self.terkirim = set()
        if file_seen.exists():
            self.terkirim = set(file_seen.read_text(encoding="utf-8").split())
        self.tugas = set()

    async def kirim(self, teks):
        for _ in range(3):
            try:
                async with self.sesi.post(
                    self.url, json={"chat_id": self.chat_id, "text": teks}, timeout=10
                ) as r:
                    data = await r.json()
                if data.get("ok"):
                    return True
                print("Telegram menolak:", data.get("description"))
                await asyncio.sleep(data.get("parameters", {}).get("retry_after", 1))
            except Exception as e:
                # Jangan cetak e: pesannya bisa berisi token bot.
                print("Gagal kirim:", type(e).__name__)
                await asyncio.sleep(1)
        return False

    async def _kirim_link(self, link):
        if link.startswith("muse:"):
            teks = f"🎁 Kode undangan Muse!\n\n{link[5:]}\n\n{CARA_MUSE}"
        else:
            teks = f"🎟 Guest pass Claude!\n\n{link}\n\n{CARA_KLAIM}"
        if await self.kirim(teks):
            with self.file_seen.open("a", encoding="utf-8") as f:
                f.write(link + "\n")
        else:
            self.terkirim.discard(link)

    def proses(self, teks, sumber, asal=""):
        """Tidak menunggu pengiriman, supaya pemantauan tidak tertahan."""
        for link in cari_ref(teks):
            if link in self.terkirim:
                continue
            self.terkirim.add(link)
            print(f"[{time.strftime('%H.%M.%S')}] {sumber}: {link}")
            tugas = asyncio.create_task(self._kirim_link(link))
            self.tugas.add(tugas)
            tugas.add_done_callback(self.tugas.discard)


async def pantau_bluesky(sesi, pengirim):
    while True:
        try:
            async with sesi.ws_connect(URL_JETSTREAM, heartbeat=30) as ws:
                print("Bluesky: tersambung")
                async for pesan in ws:
                    data = pesan.data
                    # Saring cepat sebelum parsing JSON.
                    if not isinstance(data, str) or not (
                        "claude.ai" in data.lower() or "muse" in data.lower()
                    ):
                        continue
                    event = json.loads(data)
                    commit = event.get("commit") or {}
                    if commit.get("operation") != "create":
                        continue
                    asal = f"https://bsky.app/profile/{event['did']}/post/{commit['rkey']}"
                    # Link bisa ada di teks, facet, atau embed, jadi cek seluruh record.
                    record = json.dumps(commit.get("record"), ensure_ascii=False)
                    pengirim.proses(record.replace("\\n", " "), "Bluesky", asal)
        except Exception as e:
            print("Bluesky error:", type(e).__name__)
        print("Bluesky: menyambung ulang...")
        await asyncio.sleep(3)


async def pantau_hn(sesi, pengirim):
    mulai = int(time.time()) - 300
    params = {
        "query": "claude.ai/referral",
        "tags": "(story,comment)",
        "numericFilters": f"created_at_i>{mulai}",
    }
    print(f"Hacker News: dicek tiap {JEDA_HN} detik")
    while True:
        try:
            async with sesi.get(URL_HN, params=params, timeout=10) as r:
                r.raise_for_status()
                for h in (await r.json())["hits"]:
                    teks = " ".join(
                        str(h.get(k) or "")
                        for k in ("url", "title", "story_text", "comment_text")
                    ).replace("&#x2F;", "/")
                    asal = f"https://news.ycombinator.com/item?id={h['objectID']}"
                    pengirim.proses(teks, "Hacker News", asal)
        except Exception as e:
            print("Hacker News error:", type(e).__name__)
        await asyncio.sleep(JEDA_HN)


async def pantau_x(sesi, pengirim):
    """X (Twitter) lewat API resmi. Berbayar per postingan yang dibaca. Opsional."""
    token = os.environ.get("X_BEARER_TOKEN")
    if not token:
        print("X: dilewati, X_BEARER_TOKEN kosong")
        return

    params = {
        "query": 'url:"claude.ai/referral" -is:retweet',
        "tweet.fields": "entities,note_tweet",
        "max_results": "10",
        # Hanya 5 menit ke belakang, supaya tidak bayar untuk postingan lama.
        "start_time": time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 300)
        ),
    }
    print(f"X: dicek tiap {JEDA_X} detik")
    while True:
        jeda = JEDA_X
        try:
            async with sesi.get(
                URL_X,
                params=params,
                headers={"Authorization": f"Bearer {token}"},
                timeout=10,
            ) as r:
                if r.status in (401, 402, 403):
                    print(f"X: ditolak ({r.status}), cek token dan saldo kredit. X dimatikan.")
                    return
                if r.status == 429:
                    jeda = 60
                r.raise_for_status()
                data = await r.json()
            for t in data.get("data", []):
                asal = f"https://x.com/i/status/{t['id']}"
                pengirim.proses(teks_tweet(t), "X", asal)
            terbaru = data.get("meta", {}).get("newest_id")
            if terbaru:  # berikutnya cukup minta yang lebih baru dari ini
                params["since_id"] = terbaru
                params.pop("start_time", None)
        except Exception as e:
            print("X error:", type(e).__name__)
        await asyncio.sleep(jeda)


def teks_tweet(t):
    """Teks tweet ditambah URL asli (di teks, link disingkat jadi t.co)."""
    bagian = []
    for isi in (t, t.get("note_tweet") or {}):  # note_tweet = tweet panjang
        bagian.append(isi.get("text") or "")
        for u in (isi.get("entities") or {}).get("urls", []):
            bagian.append(u.get("unwound_url") or u.get("expanded_url") or "")
    return " ".join(bagian)


async def pantau_youtube(sesi, pengirim):
    """Deskripsi video baru, lewat YouTube Data API (gratis). Opsional."""
    kunci = os.environ.get("YOUTUBE_API_KEY")
    if not kunci:
        print("YouTube: dilewati, YOUTUBE_API_KEY kosong")
        return

    async def ambil(jenis, params):
        # Kunci ditaruh di header supaya tidak ikut tercatat di URL.
        async with sesi.get(
            f"{URL_YOUTUBE}/{jenis}",
            params=params,
            headers={"X-goog-api-key": kunci},
            timeout=10,
        ) as r:
            r.raise_for_status()
            return (await r.json()).get("items", [])

    print(f"YouTube: dicek tiap {JEDA_YOUTUBE // 60} menit")
    while True:
        try:
            sejak = time.gmtime(time.time() - 3 * 3600)
            hasil = await ambil(
                "search",
                {
                    "part": "id",
                    "q": '"claude.ai/referral"',
                    "type": "video",
                    "order": "date",
                    "maxResults": "25",
                    "publishedAfter": time.strftime("%Y-%m-%dT%H:%M:%SZ", sejak),
                },
            )
            if hasil:
                # Hasil pencarian memotong deskripsi, jadi ambil versi lengkapnya.
                ids = ",".join(h["id"]["videoId"] for h in hasil)
                for v in await ambil("videos", {"part": "snippet", "id": ids}):
                    s = v["snippet"]
                    asal = f"https://youtu.be/{v['id']}"
                    teks = f"{s.get('title', '')} {s.get('description', '')}"
                    pengirim.proses(teks, "YouTube", asal)
        except Exception as e:
            # 403 biasanya kuota harian habis atau kunci salah.
            print("YouTube error:", getattr(e, "status", type(e).__name__))
        await asyncio.sleep(JEDA_YOUTUBE)


async def pantau_github(sesi, pengirim):
    """Issue dan pull request baru di GitHub. Gratis, tanpa kunci."""
    print(f"GitHub: dicek tiap {JEDA_GITHUB} detik")
    while True:
        jeda = JEDA_GITHUB
        try:
            sejak = time.gmtime(time.time() - 3 * 3600)
            params = {
                "q": '"claude.ai/referral" created:>'
                + time.strftime("%Y-%m-%dT%H:%M:%SZ", sejak),
                "sort": "created",
                "order": "desc",
            }
            async with sesi.get(URL_GITHUB, params=params, timeout=10) as r:
                if r.status in (403, 429):  # batas permintaan, tunggu dulu
                    jeda = 120
                r.raise_for_status()
                for item in (await r.json())["items"]:
                    teks = f"{item.get('title') or ''} {item.get('body') or ''}"
                    pengirim.proses(teks, "GitHub", item["html_url"])
        except Exception as e:
            print("GitHub error:", getattr(e, "status", type(e).__name__))
        await asyncio.sleep(jeda)


async def pantau_telegram(pengirim):
    """Grup/channel yang diikuti akun Telegram-mu. Opsional."""
    api_id = os.environ.get("TG_API_ID")
    api_hash = os.environ.get("TG_API_HASH")
    if not (api_id and api_hash):
        print("Telegram (grup/channel): dilewati, TG_API_ID/TG_API_HASH kosong")
        return

    from telethon import TelegramClient, events

    chat_bot = os.environ["BOT_TOKEN"].split(":")[0]
    klien = TelegramClient(str(FOLDER / "akun"), int(api_id), api_hash)

    @klien.on(events.NewMessage)
    async def pesan_baru(event):
        if str(event.chat_id) == chat_bot:  # abaikan notifikasi dari bot sendiri
            return
        if cari_ref(teks_pesan(event.message)):
            proses_pesan(event.message, await event.get_chat(), pengirim)

    await klien.start()  # login sekali, diketik di terminal
    print("Telegram (grup/channel): memantau")

    # Kiriman otomatis dari Telegram bisa telat, jadi channel penting dicek sendiri.
    dicari = {
        n.strip().lstrip("@").lower()
        for n in os.environ.get("TG_CEK", "").split(",")
        if n.strip()
    }
    tugas = []
    if dicari:
        async for d in klien.iter_dialogs():
            nama = {d.name.lower(), (getattr(d.entity, "username", None) or "").lower()}
            if nama & dicari:
                dicari -= nama
                tugas.append(cek_berkala(klien, d.entity, pengirim))
        for n in dicari:
            print(f"TG_CEK: '{n}' tidak ada di daftar chat-mu")
    await asyncio.gather(klien.run_until_disconnected(), *tugas)


def teks_pesan(pesan):
    """Teks pesan ditambah link tersembunyi di balik teks dan tombol."""
    bagian = [pesan.raw_text or ""]
    bagian += [getattr(e, "url", "") or "" for e in pesan.entities or []]
    for baris in pesan.buttons or []:
        bagian += [t.url or "" for t in baris]
    return " ".join(bagian)


def proses_pesan(pesan, chat, pengirim):
    nama = getattr(chat, "title", None) or "chat pribadi"
    username = getattr(chat, "username", None)
    asal = f"https://t.me/{username}/{pesan.id}" if username else ""
    pengirim.proses(teks_pesan(pesan), f"Telegram: {nama}", asal)


async def cek_berkala(klien, chat, pengirim):
    """Ambil pesan baru tiap beberapa detik."""
    terakhir = None
    print(f"Telegram: {chat.title} dicek tiap {JEDA_TG} detik")
    while True:
        try:
            if terakhir is None:  # awal: hanya pesan 5 menit terakhir
                pesan = [
                    m
                    for m in await klien.get_messages(chat, limit=10)
                    if time.time() - m.date.timestamp() < 300
                ]
                terbaru = await klien.get_messages(chat, limit=1)
                terakhir = terbaru[0].id if terbaru else 0
            else:
                pesan = await klien.get_messages(chat, limit=50, min_id=terakhir)
            for m in reversed(pesan):
                terakhir = max(terakhir, m.id)
                proses_pesan(m, chat, pengirim)
        except Exception as e:
            print("Telegram cek error:", type(e).__name__)
        await asyncio.sleep(JEDA_TG)


async def balas_start(sesi, token, pengirim):
    """Balas /start dari pemilik bot, sebagai tanda bot masih hidup."""
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    offset = 0
    while True:
        try:
            async with sesi.get(
                url, params={"offset": offset, "timeout": 30}, timeout=40
            ) as r:
                data = await r.json()
            if not data.get("ok"):
                await asyncio.sleep(5)
                continue
            for u in data["result"]:
                offset = u["update_id"] + 1
                pesan = u.get("message") or {}
                if (
                    str(pesan.get("chat", {}).get("id")) == pengirim.chat_id
                    and pesan.get("text", "").startswith("/start")
                ):
                    await pengirim.kirim("Bot aktif dan sedang memantau 👀")
        except Exception as e:
            # Jangan cetak e: pesannya bisa berisi token bot.
            print("Cek /start error:", type(e).__name__)
            await asyncio.sleep(5)


async def main(perintah):
    import aiohttp

    muat_env()
    token = wajib("BOT_TOKEN")

    async with aiohttp.ClientSession() as sesi:
        if perintah == "chatid":
            async with sesi.get(f"https://api.telegram.org/bot{token}/getUpdates") as r:
                data = await r.json()
            if not data.get("ok"):
                sys.exit(f"Telegram menolak: {data.get('description')}")
            chat = {
                u["message"]["chat"]["id"]: u["message"]["chat"].get("first_name")
                or u["message"]["chat"].get("title")
                for u in data["result"]
                if "message" in u
            }
            if not chat:
                print("Belum ada pesan. Kirim /start ke botmu, lalu jalankan lagi.")
            for chat_id, nama in chat.items():
                print(f"CHAT_ID={chat_id}  ({nama})")
            return

        pengirim = Pengirim(sesi, token, wajib("CHAT_ID"))

        if perintah == "tes":
            ok = await pengirim.kirim("Tes: bot pemantau sudah tersambung ✅")
            print("Terkirim" if ok else "Gagal")
            return

        await pengirim.kirim("Bot pemantau guest pass mulai jalan 👀")
        await asyncio.gather(
            balas_start(sesi, token, pengirim),
            pantau_bluesky(sesi, pengirim),
            pantau_hn(sesi, pengirim),
            pantau_x(sesi, pengirim),
            pantau_youtube(sesi, pengirim),
            pantau_github(sesi, pengirim),
            pantau_telegram(pengirim),
        )


if __name__ == "__main__":
    try:
        asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else ""))
    except KeyboardInterrupt:
        print("\nBerhenti.")
