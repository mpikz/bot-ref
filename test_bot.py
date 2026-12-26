import asyncio
import tempfile
import unittest
from pathlib import Path

import bot

LINK = "https://claude.ai/referral/AbC123_xy-9"


class UjiCariLink(unittest.TestCase):
    def test_link_di_tengah_kalimat(self):
        self.assertEqual(bot.cari_link(f"nih gratis: {LINK}. sikat"), [LINK])

    def test_tanpa_https_dan_dengan_query(self):
        self.assertEqual(bot.cari_link("claude.ai/referral/AbC123_xy-9?s=1"), [LINK])

    def test_format_pesan_klaim(self):
        link = "https://claude.ai/referral/WJdK5qYUDA"
        self.assertEqual(bot.cari_link(f"🎁 KLAIM : {link}"), [link])

    def test_duplikat_jadi_satu(self):
        self.assertEqual(bot.cari_link(f"{LINK} {LINK}"), [LINK])

    def test_bukan_link_referral(self):
        self.assertEqual(bot.cari_link("https://claude.ai/new"), [])
        self.assertEqual(bot.cari_link("claude.ai/referral/..."), [])
        self.assertEqual(bot.cari_link(None), [])


class UjiTweet(unittest.TestCase):
    def test_link_disingkat_diambil_dari_entities(self):
        tweet = {
            "text": "gratis nih https://t.co/abc",
            "entities": {"urls": [{"expanded_url": LINK}]},
        }
        self.assertEqual(bot.cari_link(bot.teks_tweet(tweet)), [LINK])

    def test_tweet_panjang(self):
        tweet = {"text": "gratis...", "note_tweet": {"text": f"gratis {LINK}"}}
        self.assertEqual(bot.cari_link(bot.teks_tweet(tweet)), [LINK])


class UjiMuse(unittest.TestCase):
    def test_kode_ditemukan(self):
        for teks in ("Muse invite code: AB12CD", "kode undangan muse\nkode : AB12CD"):
            self.assertEqual(bot.cari_muse(teks), ["muse:AB12CD"])

    def test_bukan_kode(self):
        self.assertEqual(bot.cari_muse("invite code: AB12CD"), [])  # bukan soal Muse
        self.assertEqual(bot.cari_muse("Muse Invite Code (e.g. UVI0QD)"), [])
        self.assertEqual(bot.cari_muse("Muse invite code below"), [])


class UjiPengirim(unittest.TestCase):
    def jalankan(self, berhasil):
        terkirim = []

        async def skenario(file_seen):
            p = bot.Pengirim(None, "1:x", "1", file_seen)

            async def kirim_palsu(teks):
                terkirim.append(teks)
                return berhasil

            p.kirim = kirim_palsu
            p.proses(LINK, "uji")
            p.proses(LINK, "uji")
            await asyncio.gather(*p.tugas)
            return p

        with tempfile.TemporaryDirectory() as d:
            file_seen = Path(d) / "seen.txt"
            p = asyncio.run(skenario(file_seen))
            tersimpan = file_seen.read_text() if file_seen.exists() else ""
        return terkirim, p, tersimpan

    def test_hanya_kirim_sekali_dan_disimpan(self):
        terkirim, _, tersimpan = self.jalankan(True)
        self.assertEqual(len(terkirim), 1)
        self.assertIn(LINK, tersimpan)

    def test_gagal_kirim_bisa_dicoba_lagi(self):
        _, p, tersimpan = self.jalankan(False)
        self.assertNotIn(LINK, p.terkirim)
        self.assertEqual(tersimpan, "")


if __name__ == "__main__":
    unittest.main()
