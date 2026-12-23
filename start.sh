#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "[X] Python 3.9+ not found: https://www.python.org/downloads/"; exit 1; }
command -v ffmpeg >/dev/null || { echo "[X] ffmpeg not found: https://ffmpeg.org/download.html (macOS: brew install ffmpeg · Ubuntu/Debian: sudo apt install ffmpeg)"; exit 1; }
echo "Starting Unmarked at http://127.0.0.1:8765 (Ctrl+C to stop)"
(python3 -c "import time,webbrowser;time.sleep(2);webbrowser.open('http://127.0.0.1:8765')" &)
exec python3 app.py
