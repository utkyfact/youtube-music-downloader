# YouTube Müzik İndirici

YouTube bağlantısından **MP3** (ses) veya **MP4** (video) indiren, dosyayı doğrudan
tarayıcıya veren küçük bir Flask uygulaması.

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![yt-dlp](https://img.shields.io/badge/yt--dlp-2026.8.19%2B-FF0000)](https://github.com/yt-dlp/yt-dlp)
[![Lisans: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> 🇬🇧 English: **[README.md](README.md)**

> ⚠️ **Yalnızca kişisel ve eğitim amaçlı kullanım içindir.**
> YouTube'dan, YouTube'un kendi sunduğu özellikler dışında bir yolla içerik indirmek
> [Hizmet Şartları'na](https://www.youtube.com/t/terms) aykırıdır. Yalnızca indirme hakkına
> sahip olduğunuz içerikleri indirin, telif hakkı sahiplerinin haklarına saygı gösterin ve
> bu uygulamayı herkese açık bir servis olarak yayınlamayın. Kötüye kullanımdan geliştirici
> sorumlu değildir.

---

## Bu depo neden işinize yarayabilir?

İnternetteki YouTube indirici örneklerinin çoğu, artık **sessizce çalışmayı bırakmış**
hilelere dayanıyor: `player_client: ['tv', 'ios', 'mweb']` zorlaması, sahte `User-Agent`
listeleri ve "bot algılamasını atlatmak için" rastgele `sleep` çağrıları.

Bugün YouTube, format adreslerini ancak oynatıcının JavaScript'i gerçekten çalıştığında
veriyor. Yani yt-dlp'nin bir **JavaScript çalışma zamanına** ihtiyacı var
(Deno, Node.js, Bun veya QuickJS).

Bir tuzak daha var: **yt-dlp varsayılan olarak yalnızca Deno arıyor.** Node.js kurulu ama
Deno kurulu değilse yt-dlp Node'u kendiliğinden *bulamaz* — JS gerektirmeyen sınırlı bir
istemciye düşer ve videoların çoğu inmez. Bu uygulama `PATH` üzerinde bulduğu çalışma
zamanını yt-dlp'ye açıkça bildiriyor:

```python
'js_runtimes': {'node': {'path': 'C:\\Program Files\\nodejs\\node.EXE'}}
```

"Hiçbir şey inmiyor" ile "her şey çalışıyor" arasındaki fark bu tek satır.

## Özellikler

- 🎵 **MP3** (192 kbps, FFmpeg ile dönüştürülür) veya 🎬 **MP4** (en iyi kalite, birleştirilmiş)
- ⚡ JS çalışma zamanını otomatik bulma (Deno / Node.js / Bun / QuickJS)
- 🔒 Sıkı URL doğrulama — alan adı beyaz listesi + 11 karakterlik video kimliği denetimi
- 📥 Dosya sunucuda bırakılmaz, tarayıcıya gerçek indirme olarak gönderilir
- 🧹 Her indirme kendi klasöründe; 1 saatten eski klasörler otomatik silinir
- 💬 Ham yt-dlp hataları yerine anlaşılır Türkçe mesajlar
- ✅ Ağ erişimi gerektirmeyen 16 birim testi

## Gereksinimler

| Bileşen | Neden gerekli |
| --- | --- |
| Python 3.9+ | Uygulamayı çalıştırır |
| FFmpeg | MP3 dönüşümü ve MP4 ses/görüntü birleştirme |
| Node.js 18+ *(ya da Deno / Bun / QuickJS)* | YouTube oynatıcı doğrulamasını çözer — **zorunlu** |

JavaScript çalışma zamanı olmadan yt-dlp sınırlı bir istemciye düşer ve indirmelerin
çoğu başarısız olur.

## Kurulum

```bash
git clone https://github.com/utkyfact/youtube-music-downloader.git
cd youtube-music-downloader
pip install -r requirements.txt
```

**FFmpeg** — `ffmpeg.exe` dosyasını proje klasörüne koyun ya da sisteme kurun:

```bash
# Windows
winget install Gyan.FFmpeg
# macOS
brew install ffmpeg
# Debian / Ubuntu
sudo apt install ffmpeg
```

**Node.js** (JS çalışma zamanınız yoksa): <https://nodejs.org>
veya `winget install OpenJS.NodeJS`

> Not: `ffmpeg.exe` / `ffprobe.exe` `.gitignore`'da — her biri ~184 MB ve GitHub'ın
> dosya başına 100 MB sınırını aşıyor.

## Çalıştırma

```bash
python app.py
```

Ardından <http://127.0.0.1:5000> adresini açın; bağlantıyı yapıştırın, biçimi seçin, indirin.

İsteğe bağlı ortam değişkenleri:

```bash
HOST=127.0.0.1   # dinlenecek adres
PORT=5000        # port
DEBUG=1          # 0 yaparsanız Flask hata ayıklayıcısı kapanır
```

> ⚠️ Bu uygulama yerelde çalışmak için tasarlandı. `DEBUG=1` ile internete açmayın —
> Flask'ın hata ayıklayıcısı uzaktan kod çalıştırmaya izin verir.

## Testler

Ağ erişimi gerektirmez, yt-dlp çağrısı taklit edilir:

```bash
python -m unittest -v
```

## Uç noktalar

| Yol | Açıklama |
| --- | --- |
| `GET /` | Arayüz |
| `POST /download` | `url` + `format` (`mp3` / `mp4`) alır, JSON döndürür |
| `GET /file/<job_id>` | İndirilen dosyayı ek (attachment) olarak gönderir |
| `GET /test` | Sürüm ve bağımlılık durumu |

Örnek yanıt:

```json
{
  "status": "success",
  "title": "Me at the zoo",
  "filename": "Me at the zoo.mp3",
  "size": 457388,
  "download_url": "/file/51afede84827437294fb0c909cacd187",
  "message": "\"Me at the zoo\" hazır."
}
```

## Nasıl çalışıyor?

1. Girilen adres YouTube alan adı beyaz listesine ve 11 karakterlik video kimliği
   biçimine karşı doğrulanır, sonra `https://www.youtube.com/watch?v=<id>` biçimine
   çevrilir. Kullanıcı girdisi yt-dlp'ye denetlenmeden ulaşmaz.
2. `static/downloads/<job_id>/` altında (32 onaltılık karakter) bir iş klasörü açılır.
3. yt-dlp, bulunan JS çalışma zamanı ve FFmpeg ile bu klasöre indirir.
4. `/file/<job_id>` sonucu ek olarak gönderir. Kimlik biçimi (`^[0-9a-f]{32}$`)
   dizin dışına çıkma (path traversal) denemelerini engeller.
5. Bir saatten eski klasörler, yeni indirme başlarken silinir.

Oynatma listeleri kapalıdır (`noplaylist`) — tek bağlantı, tek dosya.

## Sık karşılaşılan sorunlar

| Mesaj | Ne yapmalı |
| --- | --- |
| *"Bir JavaScript çalışma zamanı gerekiyor"* | Node.js veya Deno kurun, `PATH`'te olduğundan emin olun |
| *"YouTube bot doğrulaması istedi"* | Bir süre bekleyin ya da tarayıcı çerezlerinizi yt-dlp'ye tanıtın |
| *"FFmpeg bulunamadı"* | FFmpeg kurun veya `ffmpeg.exe` dosyasını proje klasörüne koyun |
| İndirmeler birden bozuldu | `pip install -U yt-dlp yt-dlp-ejs` — YouTube sık değişir, eski sürümler çabuk bozulur |

Buradaki neredeyse her sorunun en etkili çözümü yt-dlp'yi güncel tutmaktır.

## Lisans

[MIT](LICENSE) © Utku Şen
