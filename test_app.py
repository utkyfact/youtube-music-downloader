"""app.py için otomatik testler.

Ağ erişimi gerektirmez; yt-dlp çağrısı taklit edilir.
Çalıştırmak için:  python -m unittest -v
"""

from __future__ import annotations

import shutil
import time
import unittest
import uuid
from unittest.mock import patch

import app as app_module


class NormalizeYoutubeUrlTests(unittest.TestCase):
    """Kullanıcı girdisi yt-dlp'ye gitmeden önce doğrulanmalı."""

    CANONICAL = 'https://www.youtube.com/watch?v=jNQXAC9IVRw'

    def test_kabul_edilen_bicimler(self):
        gecerli = [
            'https://www.youtube.com/watch?v=jNQXAC9IVRw',
            'http://youtube.com/watch?v=jNQXAC9IVRw',
            'https://m.youtube.com/watch?v=jNQXAC9IVRw',
            'https://music.youtube.com/watch?v=jNQXAC9IVRw',
            'https://youtu.be/jNQXAC9IVRw',
            'https://youtu.be/jNQXAC9IVRw?t=42',
            'https://www.youtube.com/shorts/jNQXAC9IVRw',
            'https://www.youtube.com/live/jNQXAC9IVRw',
            'https://www.youtube.com/embed/jNQXAC9IVRw',
            'www.youtube.com/watch?v=jNQXAC9IVRw',  # şemasız
            '  https://www.youtube.com/watch?v=jNQXAC9IVRw  ',  # boşluklu
            'https://www.youtube.com/watch?v=jNQXAC9IVRw&list=PL123&index=2',
        ]
        for url in gecerli:
            with self.subTest(url=url):
                self.assertEqual(app_module.normalize_youtube_url(url), self.CANONICAL)

    def test_reddedilen_bicimler(self):
        gecersiz = [
            '',
            '   ',
            'https://evil.com/watch?v=jNQXAC9IVRw',
            'https://youtube.com.evil.com/watch?v=jNQXAC9IVRw',
            'https://evil.com/?x=youtube.com/watch?v=jNQXAC9IVRw',
            'javascript:alert(1)',
            'file:///C:/Windows/System32',
            'https://www.youtube.com/watch?v=kisa',  # geçersiz kimlik
            'https://www.youtube.com/watch?v=cok-uzun-bir-kimlik-degeri',
            'https://www.youtube.com/watch',  # kimlik yok
            'https://www.youtube.com/@birkanal',  # kanal, video değil
            'https://www.youtube.com/playlist?list=PL123',  # yalnızca oynatma listesi
        ]
        for url in gecersiz:
            with self.subTest(url=url):
                self.assertIsNone(app_module.normalize_youtube_url(url))


class BuildYdlOptsTests(unittest.TestCase):
    def test_mp3_secenekleri(self):
        opts = app_module.build_ydl_opts(app_module.BASE_DIR, 'mp3')
        self.assertEqual(opts['format'], 'bestaudio/best')
        self.assertEqual(opts['postprocessors'][0]['key'], 'FFmpegExtractAudio')
        self.assertEqual(opts['postprocessors'][0]['preferredcodec'], 'mp3')
        self.assertTrue(opts['noplaylist'])

    def test_mp4_secenekleri(self):
        opts = app_module.build_ydl_opts(app_module.BASE_DIR, 'mp4')
        self.assertEqual(opts['merge_output_format'], 'mp4')
        self.assertNotIn('postprocessors', opts)

    def test_eski_istemci_hileleri_kalmadi(self):
        """Sabit player_client / sahte User-Agent artık kullanılmıyor."""
        opts = app_module.build_ydl_opts(app_module.BASE_DIR, 'mp3')
        self.assertNotIn('extractor_args', opts)
        self.assertNotIn('http_headers', opts)
        self.assertNotIn('sleep_interval', opts)

    def test_js_calisma_zamani_bildiriliyor(self):
        """yt-dlp varsayılanı yalnızca deno; kurulu olan açıkça verilmeli."""
        with patch.object(app_module.shutil, 'which', side_effect=lambda name: (
            r'C:\Program Files\nodejs\node.EXE' if name == 'node' else None
        )):
            opts = app_module.build_ydl_opts(app_module.BASE_DIR, 'mp3')
        self.assertEqual(list(opts['js_runtimes']), ['node'])
        self.assertTrue(opts['js_runtimes']['node']['path'].endswith('node.EXE'))


class CleanupTests(unittest.TestCase):
    def setUp(self):
        app_module.DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self.eski = app_module.DOWNLOAD_DIR / uuid.uuid4().hex
        self.yeni = app_module.DOWNLOAD_DIR / uuid.uuid4().hex
        self.yabanci = app_module.DOWNLOAD_DIR / 'elle-olusturulmus-klasor'
        for klasor in (self.eski, self.yeni, self.yabanci):
            klasor.mkdir(exist_ok=True)

    def tearDown(self):
        for klasor in (self.eski, self.yeni, self.yabanci):
            shutil.rmtree(klasor, ignore_errors=True)

    def test_sadece_suresi_dolmus_is_klasorleri_silinir(self):
        gelecek = time.time() + app_module.JOB_TTL_SECONDS + 60
        # 'yeni' klasörünün zaman damgasını ileri alarak taze tut.
        import os
        os.utime(self.yeni, (gelecek, gelecek))

        app_module.cleanup_old_jobs(now=gelecek)

        self.assertFalse(self.eski.exists(), 'süresi dolan klasör silinmeliydi')
        self.assertTrue(self.yeni.exists(), 'taze klasör korunmalıydı')
        self.assertTrue(self.yabanci.exists(), 'iş klasörü olmayan dizine dokunulmamalı')


class DownloadEndpointTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config['TESTING'] = True
        self.client = app_module.app.test_client()

    def test_bos_url(self):
        cevap = self.client.post('/download', data={'url': '   ', 'format': 'mp3'})
        self.assertEqual(cevap.status_code, 400)
        self.assertEqual(cevap.get_json()['status'], 'error')

    def test_youtube_disi_url(self):
        cevap = self.client.post('/download', data={'url': 'https://evil.com/x', 'format': 'mp3'})
        self.assertEqual(cevap.status_code, 400)
        self.assertIn('YouTube', cevap.get_json()['message'])

    def test_gecersiz_bicim(self):
        cevap = self.client.post('/download', data={
            'url': 'https://youtu.be/jNQXAC9IVRw', 'format': 'exe'})
        self.assertEqual(cevap.status_code, 400)

    def test_basarili_indirme_yaniti(self):
        sahte = (True, {
            'job_id': 'a' * 32,
            'title': 'Me at the zoo',
            'filename': 'Me at the zoo.mp3',
            'size': 1024 * 512,
        })
        with patch.object(app_module, 'download_media', return_value=sahte) as sahte_indir:
            cevap = self.client.post('/download', data={
                'url': 'https://youtu.be/jNQXAC9IVRw', 'format': 'mp3'})

        # Kanonik URL'ye çevrilmiş hâliyle çağrılmalı.
        sahte_indir.assert_called_once_with(
            'https://www.youtube.com/watch?v=jNQXAC9IVRw', format_type='mp3')

        veri = cevap.get_json()
        self.assertEqual(cevap.status_code, 200)
        self.assertEqual(veri['status'], 'success')
        self.assertEqual(veri['title'], 'Me at the zoo')
        self.assertEqual(veri['download_url'], '/file/' + 'a' * 32)

    def test_basarisiz_indirme_yaniti(self):
        with patch.object(app_module, 'download_media', return_value=(False, {'message': 'olmadı'})):
            cevap = self.client.post('/download', data={
                'url': 'https://youtu.be/jNQXAC9IVRw', 'format': 'mp3'})
        self.assertEqual(cevap.status_code, 502)
        self.assertEqual(cevap.get_json()['message'], 'olmadı')


class ServeFileTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config['TESTING'] = True
        self.client = app_module.app.test_client()
        self.job_id = uuid.uuid4().hex
        self.job_dir = app_module.DOWNLOAD_DIR / self.job_id
        self.job_dir.mkdir(parents=True, exist_ok=True)
        (self.job_dir / 'sarki.mp3').write_bytes(b'ID3' + b'\x00' * 200)

    def tearDown(self):
        shutil.rmtree(self.job_dir, ignore_errors=True)

    def test_dosya_ek_olarak_gonderilir(self):
        cevap = self.client.get(f'/file/{self.job_id}')
        self.assertEqual(cevap.status_code, 200)
        self.assertIn('attachment', cevap.headers['Content-Disposition'])
        self.assertIn('sarki.mp3', cevap.headers['Content-Disposition'])

    def test_gecersiz_kimlik_404(self):
        for kotu in ('..', '../app.py', 'ELLE', 'a' * 31, self.job_id.upper()):
            with self.subTest(job_id=kotu):
                self.assertEqual(self.client.get(f'/file/{kotu}').status_code, 404)

    def test_bilinmeyen_is_404(self):
        self.assertEqual(self.client.get(f'/file/{uuid.uuid4().hex}').status_code, 404)


class HealthTests(unittest.TestCase):
    def test_durum_bilgisi(self):
        app_module.app.config['TESTING'] = True
        veri = app_module.app.test_client().get('/test').get_json()
        self.assertEqual(veri['status'], 'OK')
        self.assertIn('yt_dlp', veri)
        self.assertIsInstance(veri['js_runtimes'], list)


if __name__ == '__main__':
    unittest.main(verbosity=2)
