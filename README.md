# UltraTube Studio Pro

**UltraTube Studio Pro** is a feature-rich, cyberpunk-themed desktop application for downloading, converting, transcribing, and analyzing YouTube content. Built with Python, `customtkinter`, and `yt-dlp`.

## Features

- **Downloader** — Single videos, playlists, channels, or batch URLs with format/resolution selection
- **Queue** — Priority-based download queue with auto-processing
- **History** — Searchable download history with CSV/XLSX/PDF export
- **Media Studio** — Convert between formats (MP3, WAV, FLAC, GIF), compress video, trim clips
- **Transcription** — Speech-to-text via faster-whisper or openai-whisper, exportable as TXT/SRT/VTT
- **AI Tools** — Generate summaries, key points, blog posts, LinkedIn posts, study notes, and MCQ quizzes locally
- **Analytics** — Dashboard with stats and charts (downloads/month, resolution distribution)
- **Cyberpunk UI** — Matrix rain animation, neon progress bars, dark aesthetic

## Requirements

- Python 3.9+
- [ffmpeg](https://ffmpeg.org/download.html) (required for video/audio merging and conversion)

## Installation

```bash
# Clone the repo
git clone <repo-url>
cd "YT Downaloder"

# Create virtual environment (optional but recommended)
python -m venv venv
source venv/bin/activate  # Linux/macOS
# .\venv\Scripts\activate  # Windows

# Install dependencies
pip install customtkinter Pillow requests yt-dlp

# Optional dependencies
pip install faster-whisper       # AI transcription
pip install matplotlib           # Analytics charts
pip install openpyxl             # Excel (XLSX) export
pip install reportlab            # PDF export
```

## Usage

```bash
python Code.py
```

## Screenshots

*(Insert screenshots here)*

## Project Structure

```
├── Code.py        # Main application (single-file ~3200 lines)
├── README.md
└── venv/          # Virtual environment
```

Data is stored in `~/.ultratube/` (SQLite database + JSON config).

## Dependencies

| Package | Required | Purpose |
|---|---|---|
| `customtkinter` | Yes | Modern themed UI widgets |
| `Pillow` | Yes | Thumbnail processing |
| `requests` | Yes | Thumbnail download |
| `yt-dlp` | Yes | YouTube download engine |
| `ffmpeg` | Yes* | Media merging/conversion |
| `faster-whisper` | No | AI transcription |
| `matplotlib` | No | Analytics charts |
| `openpyxl` | No | Excel export |
| `reportlab` | No | PDF export |

*\*ffmpeg must be installed on the system and available in PATH.*

## License

MIT
# FluxTube---Python-Project
