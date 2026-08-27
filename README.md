# YouTube Music Downloader

A small Flask web app that downloads a YouTube video as **MP3** (audio) or **MP4** (video)
and hands the file straight to your browser.

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![yt-dlp](https://img.shields.io/badge/yt--dlp-2026.8.19%2B-FF0000)](https://github.com/yt-dlp/yt-dlp)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> 🇹🇷 Türkçe açıklama için: **[README.tr.md](README.tr.md)**
> The web interface itself is in Turkish.

> ⚠️ **Personal and educational use only.**
> Downloading from YouTube by any means other than the features YouTube itself provides is
> against its [Terms of Service](https://www.youtube.com/t/terms). Only download content you
> have the right to download, respect the rights of copyright holders, and do not run this as
> a public-facing service. The author accepts no responsibility for misuse.

---

## Why this repo might be useful to you

Most YouTube-downloader tutorials you'll find still use tricks that **silently stopped
working**: forcing `player_client: ['tv', 'ios', 'mweb']`, rotating fake `User-Agent`
headers, and random `sleep` calls to "avoid bot detection".

Today YouTube only hands out format URLs after the player's JavaScript has actually run.
So yt-dlp needs a **JavaScript runtime** (Deno, Node.js, Bun or QuickJS).

There is one more trap: **yt-dlp only looks for Deno by default.** If you have Node.js
installed but no Deno, yt-dlp will *not* find it on its own — it falls back to a limited
JS-less client and most videos fail. This app detects whatever runtime you have on `PATH`
and passes it to yt-dlp explicitly:

```python
'js_runtimes': {'node': {'path': 'C:\\Program Files\\nodejs\\node.EXE'}}
```

That single line is the difference between "nothing downloads" and "everything works".

## Features

- 🎵 **MP3** (192 kbps, converted with FFmpeg) or 🎬 **MP4** (best quality, merged streams)
- ⚡ Automatic JS runtime detection (Deno / Node.js / Bun / QuickJS)
- 🔒 Strict URL validation — domain allow-list + 11-character video ID check
- 📥 The file is sent to the browser as a real download, not left on the server
- 🧹 Each download gets its own job folder; folders older than 1 hour are auto-deleted
- 🇹🇷 Human-readable error messages instead of raw yt-dlp stack traces
- ✅ 16 unit tests that need no network access

## Requirements

| Component | Why it's needed |
| --- | --- |
| Python 3.9+ | Runs the app |
| FFmpeg | MP3 conversion and MP4 audio/video merging |
| Node.js 18+ *(or Deno / Bun / QuickJS)* | Solves the YouTube player challenge — **mandatory** |

Without a JavaScript runtime yt-dlp falls back to a limited client and most downloads fail.

## Installation

```bash
git clone https://github.com/utkyfact/youtube-music-downloader.git
cd youtube-music-downloader
pip install -r requirements.txt
```

**FFmpeg** — put `ffmpeg.exe` in the project folder or install it system-wide:

```bash
# Windows
winget install Gyan.FFmpeg
# macOS
brew install ffmpeg
# Debian / Ubuntu
sudo apt install ffmpeg
```

**Node.js** (if you don't already have a JS runtime): <https://nodejs.org>
or `winget install OpenJS.NodeJS`

> Note: `ffmpeg.exe` / `ffprobe.exe` are gitignored — they are ~184 MB each and exceed
> GitHub's 100 MB per-file limit.

## Usage

```bash
python app.py
```

Then open <http://127.0.0.1:5000>, paste a link, pick a format, hit download.

Optional environment variables:

```bash
HOST=127.0.0.1   # bind address
PORT=5000        # port
DEBUG=1          # set to 0 to disable Flask's debugger
```

> ⚠️ This app is meant to run locally. Don't expose it to the internet with `DEBUG=1` —
> Flask's debugger allows arbitrary code execution.

## Tests

No network access required; the yt-dlp call is mocked.

```bash
python -m unittest -v
```

## API

| Route | Description |
| --- | --- |
| `GET /` | Web interface |
| `POST /download` | Takes `url` + `format` (`mp3` / `mp4`), returns JSON |
| `GET /file/<job_id>` | Sends the downloaded file as an attachment |
| `GET /test` | Version and dependency status |

Example response:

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

## How it works

1. The submitted address is validated against a YouTube domain allow-list and an
   11-character video ID pattern, then normalised to `https://www.youtube.com/watch?v=<id>`.
   User input never reaches yt-dlp unchecked.
2. A job folder is created at `static/downloads/<job_id>/` (32 hex chars).
3. yt-dlp downloads into that folder, using the detected JS runtime and FFmpeg.
4. `/file/<job_id>` serves the result as an attachment. The job ID pattern
   (`^[0-9a-f]{32}$`) blocks path traversal.
5. Folders older than one hour are removed when the next download starts.

Playlists are disabled (`noplaylist`) — one link, one file.

## Troubleshooting

| Message | What to do |
| --- | --- |
| *"A JavaScript runtime is required"* | Install Node.js or Deno and make sure it's on `PATH` |
| *"YouTube asked for bot verification"* | Wait a while, or pass your browser cookies to yt-dlp |
| *"FFmpeg not found"* | Install FFmpeg or drop `ffmpeg.exe` into the project folder |
| Downloads suddenly break | `pip install -U yt-dlp yt-dlp-ejs` — YouTube changes often, old versions break fast |

Keeping yt-dlp up to date is the single most effective fix for almost every problem here.

## License

[MIT](LICENSE) © Utku Şen
