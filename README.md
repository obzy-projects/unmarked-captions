<div align="center">

<img src="docs/logo.svg" alt="Unmarked" width="360">

# Unmarked

**Captions without the tax. No credits, no watermark, no login. Runs on your machine.**

Animated word-by-word captions for short-form video that **react to your voice** — loud words grow, whispers shrink, pauses leave space.

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](#get-it)
[![No watermark](https://img.shields.io/badge/watermark-none-brightgreen.svg)](#why)
[![Runs locally](https://img.shields.io/badge/runs-100%25%20local-orange.svg)](#why)

<img src="docs/screenshots/hero.png" alt="Unmarked studio hero with live caption playground" width="900">

*55 animated styles. Every one free. The export button just exports.*

</div>

---

## Why

Caption tools learned the same trick: meter your minutes, stamp a watermark on the free tier, lock the good templates, and save the paywall for the export button — after you've done the work. Creators call it the **watermark tax**.

Unmarked is the clean-room answer. It runs entirely on your computer, so your videos never upload anywhere. There are no credits to expire, no account to make, and no watermark to remove. The code is MIT-licensed and free forever.

> One popular caption app offers 100+ templates — and exactly **1** of them on the free tier. Unmarked has 55 styles, and **all 55 are free**.
> *(Competitor figures checked Dec 2026; prices and tiers change.)*

## Get it

**Easiest:** download the latest zip from [**Releases**](https://github.com/obzy-projects/unmarked-captions/releases), unzip it, and run the launcher for your system (below).

**Or clone:**

```bash
git clone https://github.com/obzy-projects/unmarked-captions.git
cd unmarked-captions
```

Requirements: **Python 3.9+** and [**ffmpeg**](https://ffmpeg.org/download.html). The app server is pure Python standard library — no `pip install` needed for the app itself.

### Windows

1. Install [Python](https://www.python.org/downloads/) — tick **"Add python.exe to PATH"**.
2. Install ffmpeg: open a terminal and run `winget install Gyan.FFmpeg`, then close the terminal.
3. Double-click **`start.bat`**. Press Enter when it offers to install the free local transcription engine.
4. Your browser opens at <http://127.0.0.1:8765>. Keep the black window open while you use Unmarked.

### macOS

```bash
brew install python ffmpeg   # if you don't have them
./start.sh
```

### Linux

```bash
sudo apt install python3 ffmpeg   # Debian/Ubuntu; use your distro's package manager
./start.sh
```

Then open <http://127.0.0.1:8765>.

### Transcription (pick one)

**Automatic, local (recommended):** click **Install transcription engine** in the app (or press Enter when `start.bat` offers). It installs [faster-whisper](https://github.com/SYSTRAN/faster-whisper) into the app's own Python, verifies it, and works without a restart. First run downloads a small speech model (~140 MB for `base`); after that it works offline. Trade speed for accuracy with `UNMARKED_MODEL=tiny|base|small|medium` (default `base`). `openai-whisper` works too.

Manual equivalent:

```bash
pip install faster-whisper "av<19"
```

*(The `av<19` pin matters: faster-whisper 1.2.1 breaks with PyAV 19+, verified Dec 2026.)*

**SRT import:** already have subtitles? Upload the `.srt` with your video and skip transcription entirely.

## What's inside

- **Words react to voice** *(signature)* — per-word loudness is measured from your clip's own audio; loud words grow, whispers shrink, pauses leave visible space. In the preview **and** the burned export. Toggle it off any time.
- **55 animated styles, every one free** — Most Used first (Viral Yellow, Word Pop Build, One Word Viral, Marker Block, Beast Pop, Karaoke Fill, Money Green, Clean Podcast…), plus Bold, Karaoke, Glow, Minimal, Boxed, Retro, Playful and Creator groups. No locked templates.
- **Live style playground** — looping vertical clip, style buttons underneath; tap one and the captions restyle instantly.
- **Type your own line** — no upload; type a sentence and watch the marker follow it word by word. CAPS shout and grow, lowercase whispers shrink.
- **Before/after slider** — drag across the clip: plain vs captioned.
- **8 one-click looks** — Viral, Clean, Podcast, Karaoke, Big Bold, Subtitle, Kids/Story, News. One tap sets style + font + layout + emoji/emphasis/voice-react. Manual editing stays underneath.
- **Clickable transcript** — click a word to jump there; the spoken word lights up in marker yellow. Edit text, timing, emphasis and emoji inline; edits auto-save and multi-word edits split into timed words.
- **Drag on the video** — move captions anywhere, pull the corner to resize, recolour the highlight, with safe-zone overlays for Reels / Shorts / TikTok.
- **12 bundled fonts** (Montserrat, Poppins, Anton, Archivo Black, Bebas Neue, Oswald, Bangers, Luckiest Guy, Space Grotesk, DM Sans, Archivo, Inter — all free-licensed, licences in `fonts/licenses/`) with a live-preview font picker. Custom font upload is free too.
- **Keyword emphasis + auto-emoji**, local and free, with per-word overrides.
- **Presets / brand kits, free** — save style + layout + position, export/import as JSON. The thing other tools put behind a Pro plan.
- **Export:** burned-in **MP4** at native resolution with a quality selector (High default / Balanced / Small file) + **SRT** + **VTT** + animated **ASS** for editors and streaming tools.
- **Preview = export.** Reveal mode, outline, spacing and highlight are matched between the browser preview and the burned video. Exactly one highlighted word at a time.

<img src="docs/screenshots/studio.png" alt="Unmarked studio with one-click presets and editable transcript" width="900">

<img src="docs/screenshots/styles.png" alt="All 55 Unmarked caption styles" width="900">

## Unmarked vs the paid tools

|  | Unmarked | Submagic | OpusClip | Captions |
|---|---|---|---|---|
| Price | **Free, open source** | $19/mo | $15/mo | $29.99/mo |
| Watermark | **Never** | Free tier | Free tier | Free tier |
| Credits / minute caps | **None** | Per video | Per minute | Credits |
| Styles unlocked | **55 / 55** | Paid tiers | Paid tiers | 1 free of 100+ |
| Login required | **No** | Yes | Yes | Yes |
| Runs offline / on your machine | **Yes** | No | No | No |
| Voice-reactive words | **Yes** | No | No | No |

*Competitor prices/tiers checked Dec 2026 and change often — check before quoting. Clean-room comparison of public pricing pages; not affiliated with any company named.*

## How it works

```
video ──► local Whisper (or your SRT) ──► word timestamps
      ──► style engine (ASS transforms) ──► ffmpeg ──► captioned MP4
```

Everything happens on your machine. The only network call Unmarked ever makes is the one-time speech-model download by Whisper itself.

## Honest limitations

We'd rather tell you now than have you find out at export — that's the whole point of this tool.

- Jobs live in memory — restarting the server forgets uploads.
- SRT word timing is distributed evenly within each cue (SRT has no per-word data).
- Keyword emphasis and auto-emoji are rule-based, not AI: fast, private, free and overridable per word, but they won't catch every nuance a cloud model would.
- Burned-in emoji renders as monochrome glyphs (libass can't render colour emoji fonts); the preview shows colour.
- SRT/VTT exports are clean plain text (no emoji/emphasis markup).
- One video at a time; no batch queue yet.
- Transcription runs on CPU (int8) even on GPU machines — fast enough for short-form, slower on long videos. GPU support isn't wired up yet.
- Local only by design — no hosted version yet. You need Python + ffmpeg, and the demo clip in the playground is a sample gradient, not a talking head.
- Export **High** quality roughly doubles encode time vs the old fast preset. Balanced/Small are one click away.

## Roadmap

- [ ] Batch queue (folder of clips, one preset)
- [ ] Low-confidence word flags (click to fix)
- [ ] Custom dictionary (names, jargon, brand words)
- [ ] One-click Windows / Mac installer, Android build
- [ ] Optional hosted version for people who don't want to self-host (the code stays free)

Issues and PRs welcome — especially new styles. See [CONTRIBUTING.md](CONTRIBUTING.md).

## More from obzy-projects

Unmarked is the first drop from [**obzy-projects**](https://github.com/obzy-projects) — *building free tools that should've been free all along.* **More open source projects coming soon.** Star the repo and follow the account so you don't miss the next one.

## License

MIT — see [LICENSE](LICENSE). Bundled fonts are SIL OFL 1.1 (Luckiest Guy: Apache 2.0), licences in `fonts/licenses/`.

Clean-room implementation, built from scratch. Not affiliated with CapCut, Submagic, OpusClip, VEED, Descript, or Captions. All trademarks belong to their owners.
