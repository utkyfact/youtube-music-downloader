"""YouTube müzik/video indirici - Flask arayüzü.

Güncel yt-dlp akışına göre yazıldı: YouTube artık oynatıcı imzalarını çözmek
için bir JavaScript çalışma zamanı (Deno / Node / Bun / QuickJS) bekliyor.
Eski sürümdeki 'player_client' zorlaması, sahte User-Agent listesi ve rastgele
bekleme hileleri artık gereksiz - hatta yt-dlp'nin kendi istemci seçimini
bozduğu için zararlı. Bunun yerine sistemde kurulu çalışma zamanı otomatik
bulunup yt-dlp'ye bildiriliyor.
"""

from __future__ import annotations

import os
import re
import shutil
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yt_dlp
from flask import Flask, abort, jsonify, render_template, request, send_file, url_for

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = BASE_DIR / 'static' / 'downloads'

# İndirilen dosyalar iş (job) klasörlerinde tutulur; bu süreden eski olanlar
# yeni bir indirme başlarken silinir.
JOB_TTL_SECONDS = 60 * 60
JOB_ID_PATTERN = re.compile(r'^[0-9a-f]{32}$')
VIDEO_ID_PATTERN = re.compile(r'^[A-Za-z0-9_-]{11}$')

# yt-dlp'nin desteklediği çalışma zamanları ve PATH'te aranacak dosya adları.
JS_RUNTIME_EXECUTABLES = {
    'deno': ('deno',),
    'node': ('node',),
    'bun': ('bun',),
    'quickjs': ('qjs', 'quickjs'),
}

ALLOWED_HOSTS = {
    'youtube.com',
    'www.youtube.com',
    'm.youtube.com',
    'music.youtube.com',
    'youtube-nocookie.com',
    'www.youtube-nocookie.com',
    'youtu.be',
    'www.youtu.be',
}

# youtu.be/<id> dışında video kimliğinin yol üzerinde geldiği biçimler.
PATH_PREFIXES = ('/shorts/', '/live/', '/embed/', '/v/')


def find_ffmpeg() -> str | None:
    """ffmpeg'in bulunduğu dizini döndürür (PATH'te ise None)."""
    if shutil.which('ffmpeg'):
        return None

    candidates = [
        BASE_DIR / 'ffmpeg.exe',
        Path.home() / 'AppData' / 'Local' / 'Microsoft' / 'WinGet' / 'Links' / 'ffmpeg.exe',
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate.parent)
    return None


def detect_js_runtimes() -> dict[str, dict]:
    """Sistemde kurulu JS çalışma zamanlarını yt-dlp biçiminde döndürür.

    yt-dlp varsayılan olarak yalnızca 'deno' arar. Bu makinede Node kuruluysa
    yt-dlp'nin onu kendiliğinden kullanmasının yolu yok; bulunanları açıkça
    bildirmek gerekiyor.
    """
    runtimes: dict[str, dict] = {}
    for name, executables in JS_RUNTIME_EXECUTABLES.items():
        for executable in executables:
            path = shutil.which(executable)
            if path:
                runtimes[name] = {'path': path}
                break
    return runtimes


def normalize_youtube_url(raw: str) -> str | None:
    """Girilen adresi doğrular ve tek videoluk kanonik URL'ye çevirir.

    Yalnızca YouTube alan adlarına izin verilir; kimlik biçimi de denetlenir,
    böylece kullanıcı girdisi doğrudan yt-dlp'ye aktarılmaz.
    """
    if not raw:
        return None

    raw = raw.strip()
    if '://' not in raw:
        raw = f'https://{raw}'

    try:
        parsed = urlparse(raw)
    except ValueError:
        return None

    if parsed.scheme not in ('http', 'https'):
        return None

    host = (parsed.hostname or '').lower()
    if host not in ALLOWED_HOSTS:
        return None

    video_id = None
    path = parsed.path or ''

    if host in ('youtu.be', 'www.youtu.be'):
        video_id = path.lstrip('/').split('/', 1)[0]
    elif path == '/watch':
        video_id = (parse_qs(parsed.query).get('v') or [''])[0]
    else:
        for prefix in PATH_PREFIXES:
            if path.startswith(prefix):
                video_id = path[len(prefix):].split('/', 1)[0]
                break

    if not video_id or not VIDEO_ID_PATTERN.match(video_id):
        return None

    return f'https://www.youtube.com/watch?v={video_id}'


def cleanup_old_jobs(now: float | None = None) -> None:
    """TTL'i geçmiş indirme klasörlerini siler."""
    if not DOWNLOAD_DIR.is_dir():
        return

    now = time.time() if now is None else now
    for job_dir in DOWNLOAD_DIR.iterdir():
        if not job_dir.is_dir() or not JOB_ID_PATTERN.match(job_dir.name):
            continue
        try:
            if now - job_dir.stat().st_mtime > JOB_TTL_SECONDS:
                shutil.rmtree(job_dir, ignore_errors=True)
        except OSError:
            continue


def build_ydl_opts(job_dir: Path, format_type: str) -> dict:
    """Seçilen biçime göre yt-dlp ayarlarını hazırlar."""
    opts: dict = {
        'outtmpl': str(job_dir / '%(title).150B.%(ext)s'),
        'noplaylist': True,
        'quiet': True,
        'noprogress': True,
        'retries': 5,
        'fragment_retries': 5,
        'extractor_retries': 3,
        # Kurulu çalışma zamanını bildir; hiçbiri yoksa yt-dlp JS gerektirmeyen
        # istemciye düşer ve bunu kendisi uyarı olarak bildirir.
        'js_runtimes': detect_js_runtimes(),
    }

    if format_type == 'mp4':
        opts.update({
            'format': 'bestvideo*[ext=mp4]+bestaudio[ext=m4a]/bestvideo*+bestaudio/best',
            'merge_output_format': 'mp4',
        })
    else:
        opts.update({
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
        })

    ffmpeg_location = find_ffmpeg()
    if ffmpeg_location:
        opts['ffmpeg_location'] = ffmpeg_location

    return opts


def humanize_error(message: str) -> str:
    """yt-dlp hatasını kullanıcıya anlamlı bir cümleye çevirir."""
    lowered = message.lower()

    if 'not a bot' in lowered or 'sign in to confirm' in lowered:
        return ('YouTube bot doğrulaması istedi. Bir süre sonra tekrar deneyin '
                'ya da tarayıcı çerezlerinizi yt-dlp\'ye tanıtın.')
    if 'javascript runtime' in lowered or 'js runtime' in lowered or 'jsc' in lowered:
        return ('Bu video için bir JavaScript çalışma zamanı gerekiyor. Node.js '
                'veya Deno kurun (kuruluysa PATH\'te olduğundan emin olun).')
    if 'video unavailable' in lowered:
        return 'Video erişilebilir değil. Bağlantıyı kontrol edin.'
    if 'private video' in lowered:
        return 'Bu video özel, indirilemez.'
    if 'members-only' in lowered or 'members only' in lowered:
        return 'Bu video yalnızca kanal üyelerine açık.'
    if 'age' in lowered and 'restrict' in lowered:
        return 'Yaş sınırlı video; oturum açmadan indirilemiyor.'
    if 'ffmpeg' in lowered:
        return 'FFmpeg bulunamadı ya da çalıştırılamadı. MP3 dönüşümü için FFmpeg gerekiyor.'

    return f'İndirme hatası: {message}'


def download_media(url: str, format_type: str = 'mp3') -> tuple[bool, dict]:
    """Videoyu indirir; (başarılı mı, sonuç) çifti döndürür."""
    cleanup_old_jobs()

    job_id = uuid.uuid4().hex
    job_dir = DOWNLOAD_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    try:
        with yt_dlp.YoutubeDL(build_ydl_opts(job_dir, format_type)) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        return False, {'message': humanize_error(str(exc))}
    except Exception as exc:  # noqa: BLE001 - kullanıcıya tek bir mesaj dönüyoruz
        shutil.rmtree(job_dir, ignore_errors=True)
        return False, {'message': f'Beklenmedik hata: {exc}'}

    files = [item for item in job_dir.iterdir() if item.is_file()]
    if not files:
        shutil.rmtree(job_dir, ignore_errors=True)
        return False, {'message': 'İndirme tamamlandı ama dosya oluşmadı.'}

    # Birleştirme/dönüştürme sonrasında en büyük dosya nihai çıktıdır.
    final_file = max(files, key=lambda item: item.stat().st_size)

    return True, {
        'job_id': job_id,
        'title': (info or {}).get('title') or final_file.stem,
        'filename': final_file.name,
        'size': final_file.stat().st_size,
    }


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/download', methods=['POST'])
def download():
    raw_url = request.form.get('url', '')
    format_type = request.form.get('format', 'mp3')

    if format_type not in ('mp3', 'mp4'):
        return jsonify({'status': 'error', 'message': 'Geçersiz biçim seçildi.'}), 400

    if not raw_url.strip():
        return jsonify({'status': 'error', 'message': 'URL boş olamaz!'}), 400

    url = normalize_youtube_url(raw_url)
    if not url:
        return jsonify({'status': 'error', 'message': 'Geçerli bir YouTube video bağlantısı girin!'}), 400

    app.logger.info('İndirme başlatılıyor: %s (%s)', url, format_type)
    ok, result = download_media(url, format_type=format_type)

    if not ok:
        return jsonify({'status': 'error', 'message': result['message']}), 502

    return jsonify({
        'status': 'success',
        'title': result['title'],
        'filename': result['filename'],
        'size': result['size'],
        'download_url': url_for('serve_file', job_id=result['job_id']),
        'message': f'"{result["title"]}" hazır.',
    })


@app.route('/file/<job_id>')
def serve_file(job_id: str):
    """İndirilen dosyayı tarayıcıya gönderir."""
    if not JOB_ID_PATTERN.match(job_id):
        abort(404)

    job_dir = DOWNLOAD_DIR / job_id
    if not job_dir.is_dir():
        abort(404)

    files = [item for item in job_dir.iterdir() if item.is_file()]
    if not files:
        abort(404)

    final_file = max(files, key=lambda item: item.stat().st_size)
    return send_file(final_file, as_attachment=True, download_name=final_file.name)


@app.route('/test')
def test():
    """Sunucunun ve bağımlılıkların durumunu bildirir."""
    return jsonify({
        'status': 'OK',
        'yt_dlp': yt_dlp.version.__version__,
        'js_runtimes': sorted(detect_js_runtimes()),
        'ffmpeg': bool(shutil.which('ffmpeg') or find_ffmpeg()),
    })


if __name__ == '__main__':
    print('YouTube Müzik İndirici başlatılıyor...')
    print(f'yt-dlp sürümü: {yt_dlp.version.__version__}')

    runtimes = detect_js_runtimes()
    if runtimes:
        print(f'JavaScript çalışma zamanı: {", ".join(sorted(runtimes))}')
    else:
        print('UYARI: Deno/Node/Bun/QuickJS bulunamadı. YouTube indirmeleri '
              'çoğu videoda başarısız olacak. Node.js ya da Deno kurun.')

    if shutil.which('ffmpeg') or find_ffmpeg():
        print('FFmpeg bulundu.')
    else:
        print("UYARI: 'ffmpeg' bulunamadı! MP3 dönüşümü ve MP4 birleştirme çalışmaz.")

    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', '5000'))
    debug = os.environ.get('DEBUG', '1').lower() not in ('0', 'false', 'no')

    print(f'Tarayıcınızda http://{host}:{port} adresine gidin')
    app.run(debug=debug, host=host, port=port)
