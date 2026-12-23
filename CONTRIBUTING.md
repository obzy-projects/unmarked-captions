# Contributing to Unmarked

Thanks for helping make captions free. Issues and pull requests are welcome.

## Ground rules

- **Clean-room only.** Original code, original style names, no copied assets, templates, text or trademarks from paid caption tools. Studying what a format *does* is fine; copying how a company *made* it is not.
- **Free means free.** No feature may be gated behind payment, credits, login or a watermark. Ever.
- **Preview = export.** Any caption change must match in the browser preview and the burned MP4/ASS. Check both.
- **Exactly one highlighted word** at a time (Karaoke Fill's filled spoken words are the designed exception).
- Keep it local: no uploads, no telemetry, no accounts.

## Run it locally

Requirements: Python 3.9+ and ffmpeg.

```bash
python3 app.py
# open http://127.0.0.1:8765
```

The server is pure Python standard library. For automatic transcription, click **Install transcription engine** in the app, or `pip install faster-whisper "av<19"`.

## Adding a style

A style is a parameter set in the style engine in `app.py`, not a new code path. Pick a generic descriptive name, set its reveal mode (word-by-word pop vs full-page highlight), words-per-line, font, colours, outline and animation, then verify:

1. Preview: no clipping, no double highlight, no flash of the full sentence.
2. Export: burn an MP4 and frame-check it against the preview.
3. Long sentence + one huge word: auto-fit must never clip.

## Reporting bugs

Use the bug report template. Include your OS, browser, the style/font used, and a screenshot or short clip if the bug is visual. Never attach private videos you don't want public.
