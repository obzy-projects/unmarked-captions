#!/usr/bin/env python3
"""Unmarked — captions without the tax. (v4)

Local-first caption tool. Python standard library only for the server;
ffmpeg/libass does the burn-in. Transcription is optional and local:
faster-whisper or openai-whisper if installed, otherwise import an SRT.

v4: most-used paid formats free, porcelain theme; 55 original animated styles, 12 bundled OFL fonts, smooth captions, (all free), animated style picker,
words-per-line / lines-per-page, drag positioning + safe-zone overlays,
local keyword emphasis + auto-emoji (rule-based, no APIs), free preset
saving, custom-font upload, MP4 + SRT + VTT + ASS export.

Clean-room: every style name, design and line of code here is original.
No accounts, no cloud, no credits, no watermark.
"""
import importlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, unquote, parse_qs

ROOT = Path(__file__).resolve().parent
UPLOADS = ROOT / "uploads"
OUTPUTS = ROOT / "outputs"
FONTS = ROOT / "fonts"
SAMPLES = ROOT / "samples"
for _d in (UPLOADS, OUTPUTS, FONTS):
    _d.mkdir(exist_ok=True)
MAX_BYTES = 500 * 1024 * 1024
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
FONT_EXTS = {".ttf", ".otf"}
JOBS = {}  # id -> {video: Path, words: [{start,end,text,emph?,emoji?}], source: str}
LOCK = threading.Lock()
VERSION = "5.3"
BUILD_DATE = "23 Dec 2026"

STOPWORDS = set("the a an and or but if then else of at by for with about into "
                "through after over between out against during without before "
                "under around among is are was were be been being have has had "
                "do does did will would shall should can could may might must "
                "i you he she it we they this that these those my your his her "
                "its our their me him us them what which who whom when where why how "
                "all any both each few more most other some such no nor not only "
                "own same so than too very just".split())

# Local keyword-emphasis vocabulary (rule-based; no external API).
POWER_WORDS = set(
    "free never always secret stop warning danger dangerous deadly money rich "
    "poor win winner lose loser fail failure success successful best worst "
    "first last only everyone nobody truth lie lies real fake insane crazy "
    "shocking amazing incredible impossible proven guaranteed instant fast "
    "easy hard important remember watch listen look wait now today forever "
    "death die kill survive survival panic fire love hate fear power strong "
    "weak huge massive zero million billion thousand hundred percent viral "
    "famous perfect wrong right mistake problem solution change grow growth "
    "learn build break save earn buy sell price cost cheap expensive tax "
    "watermark credits creator creators captions caption machine hidden "
    "exposed banned illegal genius stupid brilliant terrible awesome epic "
    "ultimate essential critical urgent finally suddenly actually literally "
    "exactly nobody everybody somebody anything everything nothing".split())

# Local auto-emoji dictionary (keyword -> emoji). No external API.
EMOJI = {
    "fire": "🔥", "hot": "🔥", "money": "💰", "cash": "💵", "rich": "🤑",
    "free": "🆓", "warning": "⚠️", "danger": "☠️", "dangerous": "☠️",
    "death": "💀", "die": "💀", "dead": "💀", "panic": "😱", "fear": "😨",
    "water": "💧", "sea": "🌊", "ocean": "🌊", "snow": "❄️", "ice": "🧊",
    "sun": "☀️", "moon": "🌙", "star": "⭐", "love": "❤️", "heart": "❤️",
    "happy": "😊", "sad": "😢", "angry": "😡", "laugh": "😂", "funny": "😂",
    "win": "🏆", "winner": "🏆", "success": "🚀", "grow": "📈", "growth": "📈",
    "idea": "💡", "brain": "🧠", "eye": "👀", "watch": "👀", "look": "👀",
    "listen": "👂", "music": "🎵", "guitar": "🎸", "sing": "🎤", "song": "🎵",
    "video": "🎬", "camera": "📸", "phone": "📱", "computer": "💻",
    "machine": "🤖", "robot": "🤖", "code": "💻", "time": "⏰", "fast": "⚡",
    "slow": "🐢", "strong": "💪", "power": "⚡", "food": "🍔", "coffee": "☕",
    "dog": "🐶", "cat": "🐱", "king": "👑", "queen": "👑", "crown": "👑",
    "secret": "🤫", "truth": "✅", "lie": "🤥", "tax": "🧾",
    "watermark": "🚫", "caption": "💬", "captions": "💬", "creator": "🎥",
    "creators": "🎥", "viral": "🔥", "million": "💸", "magic": "✨",
    "check": "✅", "wrong": "❌", "stop": "🛑", "wait": "✋", "think": "🤔",
    "learn": "📚", "book": "📖", "school": "🎓", "work": "💼", "home": "🏠",
    "travel": "✈️", "car": "🚗", "plane": "✈️", "boat": "⛵",
    "mountain": "⛰️", "tree": "🌲", "rain": "🌧️", "storm": "⛈️",
    "lightning": "⚡", "blood": "🩸", "knife": "🔪", "doctor": "🏥",
    "sick": "🤒", "sleep": "😴", "run": "🏃", "dance": "💃", "party": "🎉",
    "gift": "🎁", "key": "🔑", "lock": "🔒", "shield": "🛡️", "sword": "⚔️",
    "diamond": "💎", "gold": "🥇", "cold": "🥶", "spicy": "🌶️",
    "sweet": "🍬", "survive": "🏕️", "survival": "🏕️", "world": "🌍",
    "earth": "🌍", "space": "🚀", "rocket": "🚀", "explode": "💥",
    "boom": "💥", "crazy": "🤯", "insane": "🤯", "shocking": "😲",
    "amazing": "🤩", "perfect": "💯", "best": "💯", "worst": "👎",
    "never": "🚫", "forever": "♾️", "zero": "0️⃣", "mistake": "⚠️",
    "problem": "⚠️", "solution": "💡", "change": "🔄", "save": "💾",
    "earn": "💰", "buy": "🛒", "sell": "🏷️", "price": "🏷️",
}

# libass cannot render colour emoji (CBDT fonts come out as tofu boxes),
# so burned-in/ASS emoji uses monochrome symbol glyphs that render
# everywhere. The browser preview keeps the colour emoji above.
EMOJI_ASS = {
    "🔥": "♨", "💰": "$", "💵": "$", "🤑": "$", "💸": "$", "🆓": "★",
    "⚠️": "⚠", "☠️": "☠", "💀": "☠", "😱": "⚠", "😨": "⚠", "💧": "≈",
    "🌊": "≈", "❄️": "❄", "🧊": "❄", "☀️": "☀", "🌙": "☾", "⭐": "★",
    "❤️": "♥", "😊": "☺", "😢": "☹", "😡": "☹", "😂": "☺", "🏆": "♛",
    "🚀": "➤", "📈": "⬆", "📉": "⬇", "💡": "✦", "🧠": "✦", "👀": "◎",
    "👂": "♪", "🎵": "♪", "🎸": "♪", "🎤": "♪", "🎬": "▶", "📸": "◎",
    "📱": "☎", "💻": "⚙", "🤖": "⚙", "⏰": "◐", "⚡": "⚡", "🐢": "◐",
    "💪": "★", "🍔": "☕", "☕": "☕", "🐶": "♞", "🐱": "♞", "👑": "♛",
    "🤫": "✦", "✅": "✔", "🤥": "✘", "🧾": "⚖", "🚫": "⊘", "💬": "✉",
    "🎥": "▶", "✨": "✦", "❌": "✘", "🛑": "⊘", "✋": "✚", "🤔": "☺",
    "📚": "✎", "📖": "✎", "🎓": "♛", "💼": "⚙", "🏠": "⌂", "✈️": "✈",
    "🚗": "➤", "⛵": "⛵", "⛰️": "⛰", "🌲": "♣", "🌧️": "☂", "⛈️": "⚡",
    "🩸": "♥", "🔪": "✂", "🏥": "✚", "🤒": "☹", "😴": "☾", "🏃": "➤",
    "💃": "♪", "🎉": "✦", "🎁": "★", "🔑": "⚑", "🔒": "⚑", "🛡️": "⚑",
    "⚔️": "✂", "💎": "◆", "🥇": "★", "🥶": "❄", "🌶️": "♨", "🍬": "✿",
    "🏕️": "⛰", "🌍": "◎", "💥": "✦", "🤯": "✦", "😲": "⚠", "🤩": "★",
    "💯": "★", "👎": "⬇", "♾️": "∞", "0️⃣": "0", "🛒": "$", "🏷️": "$",
    "🔄": "♻", "💾": "⚙",
}


def ass_emoji(word, settings):
    """Emoji as a burn-in-safe glyph, or '' if it cannot render in ASS."""
    e = emoji_for(word, settings)
    if not e:
        return ""
    if e in EMOJI_ASS:
        return EMOJI_ASS[e]
    # User-supplied symbol/text passes through; colour emoji we do not
    # have a glyph for is dropped from the burn-in rather than tofu-boxed.
    return e if all(ord(c) < 0x3000 for c in e) else ""


def _style(label, group, anim, font="Archivo", size=72, primary="#FFFFFF",
           highlight="#FFD166", outline_c="#000000", outline=5, shadow=0,
           border=1, back="#000000", back_alpha=0xC0, bold=-1, italic=0,
           case="upper", spacing=0, scale_x=100, wpl=3, lpp=2, fill=False,
           desc="", reveal=None):
    # v5.1 WYSIWYG parity: outline/shadow above were authored ~2x the
    # thickness the browser preview actually drew (fixed 2px text-shadow),
    # so exports looked heavy/blobby vs preview. One shared effective
    # value now drives BOTH ASS (PlayRes units) and preview (cqw ring).
    # BorderStyle 3: outline is box padding, not a stroke -- keep as-is.
    # v5.3: thinner still (0.38x) -- Archivo Black/Anton glyphs are
    # already heavy; the old 0.5x ring read blobby/heavy in export
    # (Obzy's bunny screenshot). Paid tools use a crisp thin outline.
    outline_eff = outline if border == 3 else round(outline * 0.38, 2)
    shadow_eff = round(shadow * 0.5, 2)
    # Reveal behaviour per family (Obzy, 23 Dec): pop/viral/beast/money/
    # keyword styles reveal each word as it is spoken (upcoming hidden,
    # space reserved so layout never jumps); karaoke-fill, subtitle,
    # clean-podcast, boxed and minimal styles show the full page with
    # the highlight following. Explicit reveal= overrides the family rule.
    if reveal is None:
        reveal = "word" if anim in ("pop", "bounce", "comic", "wave",
                                    "stamp", "stomp", "keyword") else "page"
    if not desc:
        desc = ("Words pop in as spoken" if reveal == "word"
                else "Full line, highlight follows")
    return dict(label=label, group=group, anim=anim, font=font, size=size,
                primary=primary, highlight=highlight, outline_c=outline_c,
                outline=outline, shadow=shadow, border=border, back=back,
                outline_eff=outline_eff, shadow_eff=shadow_eff,
                back_alpha=back_alpha, bold=bold, italic=italic, case=case,
                spacing=spacing, scale_x=scale_x, wpl=wpl, lpp=lpp, fill=fill,
                desc=desc, reveal=reveal)


# 40 original styles. anim drives the ASS/preview animation vocabulary:
# karaoke pop bounce neon underline highlight typewriter blur wave comic
# glow (per-word events) | fade keyword boxed slide stamp stomp (page events)
STYLES = {
    # --- Most Used: the formats paying users actually pick (public style
    # galleries/tutorials, Dec 2026), rebuilt clean-room with generic
    # names: bold outline + yellow active word, marker block, karaoke
    # fill, clean podcast, native box, one-word punch. Each preset also
    # sets its words-per-line/lines like the paid templates do.
    "viralyellow": _style("Viral Yellow", "Most Used", "karaoke", "Anton", 100,
                         highlight="#FFE500", outline=7, shadow=2, bold=0, wpl=3,
                         reveal="word"),
    "wordpopbuild": _style("Word Pop Build", "Most Used", "pop", "Montserrat", 74,
                         highlight="#FFE500", outline=6, shadow=2, case="none",
                         wpl=4, reveal="word",
                         desc="Words pop in one by one, sentence builds"),
    "onewordviral": _style("One Word Viral", "Most Used", "pop", "Anton", 148,
                         primary="#FFE500", highlight="#FFE500", outline=8,
                         shadow=2, bold=0, wpl=1, lpp=1, reveal="word",
                         desc="One huge word at a time, centre screen"),
    "markerblock": _style("Marker Block", "Most Used", "highlight", "Montserrat", 72,
                         highlight="#FFD84D", outline=4, wpl=3),
    "beastpop":   _style("Beast Pop", "Most Used", "pop", "Archivo Black", 104,
                         highlight="#FF3131", outline=8, shadow=2, bold=0, wpl=2),
    "karaokefill": _style("Karaoke Fill", "Most Used", "karaoke", "Montserrat", 68,
                         highlight="#2EE66B", outline=5, case="none", wpl=4, fill=True,
                         desc="Sing-along: words show early, fill as spoken"),
    "moneygreen": _style("Money Green", "Most Used", "pop", "Anton", 98,
                         highlight="#00E676", outline=7, shadow=2, bold=0, wpl=3),
    "cleanpodcast": _style("Clean Podcast", "Most Used", "karaoke", "Poppins", 60,
                         highlight="#FFD84D", outline=3, shadow=2, case="none", wpl=4),
    "nativebox":  _style("Native Box", "Most Used", "boxed", "Archivo", 60,
                         primary="#111111", highlight="#E62B2B",
                         outline_c="#FFFFFF", outline=7, border=3, case="none", wpl=4),
    "subtitlebar": _style("Subtitle Bar", "Most Used", "boxed", "Archivo", 56,
                         highlight="#FFE500", outline_c="#000000", outline=7,
                         border=3, case="none", wpl=5),
    "redkeyword": _style("Red Keyword", "Most Used", "keyword", "Anton", 98,
                         highlight="#E62B2B", outline=7, shadow=2, bold=0, wpl=3),
    "oneword":    _style("One Word Punch", "Most Used", "pop", "Anton", 132,
                         highlight="#FFE500", outline=8, shadow=2, bold=0, wpl=1, lpp=1),
    "underlinepro": _style("Underline Pro", "Most Used", "underline", "Montserrat", 66,
                         highlight="#FFD84D", outline=4, case="none", wpl=4),
    "minimalpro": _style("Minimal Pro", "Most Used", "fade", "Inter", 56,
                         highlight="#FFFFFF", outline=0, shadow=3, case="none", wpl=5),
    "neoncreator": _style("Neon Creator", "Most Used", "neon", "Archivo", 72,
                         highlight="#00F5D4", outline_c="#FF00E5", outline=3, shadow=2, wpl=3),
    "karaoke":    _style("Bold Karaoke", "Karaoke", "karaoke", "Anton", 108,
                         highlight="#FFE500", outline=6, bold=0, reveal="word"),
    "poprocket":  _style("Pop Rocket", "Bold", "pop", "Anton", 105,
                         highlight="#00E5FF", outline=6, bold=0),
    "bouncewords": _style("Bounce Words", "Bold", "bounce", "Archivo", 76,
                          highlight="#FF5CAA", outline=5),
    "stomp":      _style("Stomp", "Bold", "stomp", "Anton", 120,
                         highlight="#FF3131", outline=8, bold=0),
    "stamp":      _style("Drop Stamp", "Bold", "stamp", "Anton", 102,
                         primary="#FFE500", highlight="#FF3131", outline=6, bold=0),
    "keyword":    _style("Keyword Red", "Bold", "keyword", "Anton", 98,
                         highlight="#E62B2B", outline=6, bold=0),
    "slidein":    _style("Slide In", "Bold", "slide", "Anton", 100,
                         highlight="#4CC9F0", outline=6, bold=0),
    "underline":  _style("Underline Rush", "Karaoke", "underline", "Anton", 95,
                         highlight="#00E5FF", outline=5, bold=0),
    "highlight":  _style("Highlight Sweep", "Karaoke", "highlight", "Archivo", 72,
                         highlight="#FFE500", outline=5),
    "neon":       _style("Neon Alley", "Glow", "neon", "Archivo", 72,
                         highlight="#00F5D4", outline_c="#FF00E5", outline=3, shadow=2),
    "glowgold":   _style("Glow Gold", "Glow", "glow", "Archivo", 70,
                         primary="#FFF3B0", highlight="#FFB703",
                         outline_c="#7F4F00", outline=2, shadow=3),
    "minimal":    _style("Minimal", "Minimal", "fade", "Archivo", 54,
                         highlight="#FFFFFF", outline=3, case="none"),
    "softfade":   _style("Soft Fade", "Minimal", "fade", "Archivo", 52,
                         primary="#F1FAEE", highlight="#A7F3D0", outline=0,
                         shadow=2, bold=0, case="lower"),
    "cleanlower": _style("Clean Lower", "Minimal", "slide", "Archivo", 50,
                         highlight="#FFD166", outline=2, shadow=1, case="none"),
    "serifstory": _style("Serif Story", "Minimal", "fade", "DejaVu Serif", 58,
                         primary="#FFF8E7", highlight="#E9C46A", outline=2,
                         italic=-1, case="none"),
    "focusblur":  _style("Focus Blur", "Minimal", "blur", "Archivo", 66,
                         highlight="#FFD166", outline=3, case="none"),
    # BorderStyle 3: outline_c is the box colour, outline width is box padding
    "boxed":      _style("Boxed", "Boxed", "boxed", "Archivo", 58,
                         highlight="#FFE500", outline=7, border=3, case="none"),
    "midnightbox": _style("Midnight Box", "Boxed", "boxed", "Archivo", 60,
                          highlight="#FFD166", outline_c="#0B1D51", outline=7,
                          border=3, case="none"),
    "papercut":   _style("Paper Cut", "Boxed", "boxed", "Archivo", 60,
                         primary="#111111", highlight="#E62B2B",
                         outline_c="#FFFFFF", outline=7, border=3, case="none"),
    "typewriter": _style("Typewriter", "Retro", "typewriter", "Liberation Mono", 58,
                         primary="#39FF88", highlight="#FFFFFF",
                         outline=7, border=3, bold=0, case="none"),
    "monomemo":   _style("Mono Memo", "Retro", "fade", "Liberation Mono", 54,
                         highlight="#FFD166", outline_c="#222222", outline=6,
                         border=3, spacing=2),
    "retrotape":  _style("Retro Tape", "Retro", "slide", "Archivo", 68,
                         primary="#FFE500", highlight="#FF8FA3", outline=5,
                         italic=-1, spacing=1),
    "wave":       _style("Wave Rider", "Playful", "wave", "Archivo", 74,
                         highlight="#4CC9F0", outline=5),
    "comic":      _style("Comic Punch", "Playful", "comic", "Archivo", 78,
                         highlight="#FFE500", outline=6),
    "creatorclassic": _style("Creator Classic", "Creator", "karaoke", "Montserrat", 66,
                         highlight="#FFD84D", outline=5, case="none"),
    "boldstatement": _style("Bold Statement", "Creator", "pop", "Archivo Black", 82,
                         highlight="#FFE500", outline=6, bold=0),
    "poppinsclean": _style("Poppins Clean", "Creator", "karaoke", "Poppins", 62,
                         highlight="#4CC9F0", outline=5, case="none"),
    "markeryellow": _style("Marker Yellow", "Creator", "highlight", "Montserrat", 64,
                         highlight="#FFD84D", outline=4, case="none"),
    "bebasposter": _style("Bebas Poster", "Bold", "pop", "Bebas Neue", 112,
                         highlight="#FF3131", outline=6, bold=0, spacing=2),
    "oswaldcond": _style("Oswald Condensed", "Bold", "karaoke", "Oswald", 84,
                         highlight="#FFD84D", outline=5, bold=0),
    "cyanpop": _style("Cyan Pop", "Bold", "pop", "Archivo Black", 80,
                         highlight="#00E5FF", outline=6, bold=0),
    "redalert": _style("Red Alert", "Bold", "keyword", "Archivo Black", 86,
                         highlight="#E62B2B", outline=6, bold=0),
    "bangerscomic": _style("Bangers Comic", "Playful", "comic", "Bangers", 94,
                         highlight="#FFE500", outline=6, bold=0, spacing=1),
    "luckypop": _style("Lucky Pop", "Playful", "bounce", "Luckiest Guy", 82,
                         highlight="#FF5CAA", outline=6, bold=0),
    "spacegrotesk": _style("Space Grotesk", "Minimal", "fade", "Space Grotesk", 62,
                         highlight="#7CFC00", outline=3, case="none"),
    "dmsansclean": _style("DM Sans Clean", "Minimal", "fade", "DM Sans", 60,
                         highlight="#FFD84D", outline=3, case="none"),
    "softshadow": _style("Soft Shadow", "Minimal", "fade", "Poppins", 58,
                         highlight="#FFFFFF", outline=0, shadow=3, case="none"),
    "goldluxury": _style("Gold Luxury", "Glow", "glow", "Bebas Neue", 100,
                         primary="#FFF3B0", highlight="#FFB703",
                         outline_c="#7F4F00", outline=3, shadow=2, bold=0, spacing=2),
    "mintbox": _style("Mint Box", "Boxed", "boxed", "Poppins", 58,
                         highlight="#111111", outline_c="#A7F3D0", outline=7,
                         border=3, case="none"),
    "interclean": _style("Inter Clean", "Minimal", "underline", "Inter", 60,
                         highlight="#FFD84D", outline=3, case="none"),
}

# Bundled free fonts (SIL OFL 1.1, Luckiest Guy Apache 2.0; licence files in fonts/licenses/).
# family -> candidate filenames in fonts/ (first existing file wins).
FONT_CATALOG = {
    "Anton": ["Anton.ttf"],
    "Archivo": ["Archivo-Bold.ttf", "Archivo.ttf"],
    "Archivo Black": ["ArchivoBlack-Regular.ttf", "Archivo-Black.ttf", "ArchivoBlack.ttf"],
    "Montserrat": ["Montserrat-ExtraBold.ttf", "Montserrat-Bold.ttf", "Montserrat.ttf"],
    "Poppins": ["Poppins-ExtraBold.ttf", "Poppins-Bold.ttf", "Poppins.ttf"],
    "Bebas Neue": ["BebasNeue-Regular.ttf", "BebasNeue.ttf"],
    "Oswald": ["Oswald-Bold.ttf", "Oswald-SemiBold.ttf", "Oswald.ttf"],
    "Bangers": ["Bangers-Regular.ttf", "Bangers.ttf"],
    "Luckiest Guy": ["LuckiestGuy-Regular.ttf", "LuckiestGuy.ttf"],
    "Space Grotesk": ["SpaceGrotesk-Bold.ttf", "SpaceGrotesk.ttf"],
    "DM Sans": ["DMSans-Bold.ttf", "DMSans.ttf", "DM-Sans-Bold.ttf"],
    "Inter": ["Inter-Bold.ttf", "Inter.ttf"],
}

def bundled_fonts():
    """[{family, file}] for catalog fonts actually present in fonts/."""
    out = []
    for family, candidates in FONT_CATALOG.items():
        for name in candidates:
            if (FONTS / name).is_file():
                out.append({"family": family, "file": name})
                break
    return out

def font_faces_css():
    return "\n".join(
        f"@font-face{{font-family:'{f['family']}';src:url(/files/{f['file']});"
        f"font-weight:100 900;font-display:swap}}" for f in bundled_fonts())

PER_WORD_ANIMS = {"karaoke", "pop", "bounce", "neon", "underline", "highlight",
                  "typewriter", "blur", "wave", "comic", "glow"}
COMIC_PALETTE = ["#FFE500", "#FF5CAA", "#00E5FF", "#7CFC00", "#FF8C42"]

DEFAULT_SETTINGS = {"style": "viralyellow", "words_per_line": 3, "lines_per_page": 2,
                    "pos_x": 50, "pos_y": 78, "size_scale": 100,
                    "emphasis": True, "emoji": True, "break_punct": True,
                    "voice_react": True, "accent": "", "custom_font": "", "font_family": "",
                    "export_quality": "high"}


# v5.3 export quality: old encode was CRF 19 / veryfast, which softens
# caption edges on an already-compressed source. High (default) is
# CRF 17 / medium -- near-transparent text, sane file size for shorts.
EXPORT_QUALITY = {
    "high":     {"crf": "17", "preset": "medium",
                 "label": "High (recommended)"},
    "balanced": {"crf": "20", "preset": "medium",
                 "label": "Balanced"},
    "small":    {"crf": "24", "preset": "veryfast",
                 "label": "Small file"},
}


def normalize_settings(raw):
    s = dict(DEFAULT_SETTINGS)
    if isinstance(raw, dict):
        for k in s:
            if k in raw:
                s[k] = raw[k]
    if s["style"] not in STYLES:
        s["style"] = "viralyellow"
    def clamp(key, lo, hi, cast=int):
        try:
            s[key] = max(lo, min(hi, cast(s[key])))
        except (TypeError, ValueError):
            s[key] = DEFAULT_SETTINGS[key]
    clamp("words_per_line", 1, 6)
    clamp("lines_per_page", 1, 3)
    clamp("pos_x", 10, 90)
    clamp("pos_y", 8, 94)
    clamp("size_scale", 50, 170)
    for k in ("emphasis", "emoji", "break_punct", "voice_react"):
        s[k] = bool(s[k]) and str(s[k]).lower() not in ("false", "0", "no")
    accent = str(s.get("accent") or "").strip()
    s["accent"] = accent if re.fullmatch(r"#[0-9A-Fa-f]{6}", accent) else ""
    s["custom_font"] = re.sub(r"[^A-Za-z0-9 _\-]", "", str(s["custom_font"]))[:64]
    if s.get("font_family") not in FONT_CATALOG:
        s["font_family"] = ""
    if s.get("export_quality") not in EXPORT_QUALITY:
        s["export_quality"] = "high"
    return s


def settings_from_query(qs):
    raw = {}
    for k in DEFAULT_SETTINGS:
        if k in qs:
            raw[k] = qs[k][0]
    return normalize_settings(raw)


# ---------- captions core ----------

def parse_srt(text):
    """SRT -> word list with evenly distributed word timestamps per cue."""
    words = []
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip())
    ts = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
    for block in blocks:
        m = ts.search(block)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        lines = [ln for ln in block[m.end():].strip().splitlines() if ln.strip()]
        clean = re.sub(r"<[^>]+>", "", " ".join(lines)).strip()
        toks = clean.split()
        if not toks or end <= start:
            continue
        step = (end - start) / len(toks)
        for i, tok in enumerate(toks):
            words.append({"start": round(start + i * step, 3),
                          "end": round(start + (i + 1) * step, 3), "text": tok})
    return words


def chunk_pages(words, settings):
    """Split words into pages honouring words-per-line x lines-per-page,
    pause gaps, a max page span, and optional punctuation breaks."""
    cap = settings["words_per_line"] * settings["lines_per_page"]
    max_span = min(4.0, max(2.2, cap * 0.55))
    pages, cur = [], []
    for w in words:
        if cur and (len(cur) >= cap or w["end"] - cur[0]["start"] > max_span
                    or w["start"] - cur[-1]["end"] > 0.8):
            pages.append(cur)
            cur = []
        cur.append(w)
        if (settings["break_punct"] and len(cur) >= 2
                and re.search(r"[.!?…][\"')\]]*$", w["text"])):
            pages.append(cur)
            cur = []
    if cur:
        pages.append(cur)
    return pages


def page_lines(page, settings):
    wpl = settings["words_per_line"]
    return [page[i:i + wpl] for i in range(0, len(page), wpl)]


def core_word(text):
    return re.sub(r"[^A-Za-z0-9$%]", "", text).lower()


def auto_emphasis(word):
    """Rule-based keyword detection: numbers, money/percent, ALL-CAPS,
    exclamation, and a built-in power-word list."""
    text = word["text"]
    core = core_word(text)
    if not core:
        return False
    if re.search(r"\d", text) or "$" in text or "%" in text:
        return True
    letters = re.sub(r"[^A-Za-z]", "", text)
    if len(letters) >= 3 and letters.isupper():
        return True
    if text.rstrip("\"')]").endswith("!"):
        return True
    return core in POWER_WORDS


def emphasis_flags(page, settings):
    """Effective per-word emphasis: explicit user override wins; otherwise
    auto rules, with the longest content word as fallback so every page
    has a focal word (when emphasis is on)."""
    if not settings["emphasis"]:
        # Global toggle off kills AUTO emphasis; a manual star in the
        # editor is an explicit user choice and still wins.
        return [w.get("emph") is True for w in page]
    flags = []
    for w in page:
        if isinstance(w.get("emph"), bool):
            flags.append(w["emph"])
        else:
            flags.append(auto_emphasis(w))
    # One keyword per page, like the paid templates: keep the first
    # auto-detected power word, demote the rest (user overrides stay).
    seen = False
    for i, w in enumerate(page):
        if flags[i] and not isinstance(w.get("emph"), bool):
            if seen:
                flags[i] = False
            seen = True
    return flags


def emoji_for(word, settings):
    override = word.get("emoji")
    if isinstance(override, str) and override.strip():
        # Manual emoji typed in the editor always wins, even when
        # auto-emoji is toggled off; "none" suppresses.
        return "" if override.strip().lower() == "none" else override.strip()
    if not settings["emoji"]:
        return ""
    core = core_word(word["text"])
    for cand in (core, core.rstrip("s"), re.sub(r"es$", "", core)):
        if cand in EMOJI:
            return EMOJI[cand]
    return ""


def keyword_index(page):
    best, best_len = 0, -1
    for i, w in enumerate(page):
        core = re.sub(r"[^A-Za-z]", "", w["text"]).lower()
        if core not in STOPWORDS and len(core) > best_len:
            best, best_len = i, len(core)
    return best


# ---------- ASS generation ----------

def ass_colour(hex_rgb, alpha=0):
    """'#RRGGBB' -> ASS '&HAABBGGRR'."""
    h = hex_rgb.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def ass_time(t):
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def esc(text):
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def display_text(word, st):
    t = word["text"]
    if st["case"] == "upper":
        t = t.upper()
    elif st["case"] == "lower":
        t = t.lower()
    return esc(t)


_FONT_CACHE = {}
def font_available(name):
    if name in _FONT_CACHE:
        return _FONT_CACHE[name]
    ok = False
    fd = fonts_directory()
    if fd and any(name.lower().replace(" ", "") in p.name.lower().replace(" ", "").replace("-", "")
                  for p in Path(fd).glob("*.*")):
        ok = True
    elif shutil.which("fc-list"):
        try:
            ok = name.lower() in subprocess.run(
                ["fc-list"], capture_output=True, text=True, timeout=10).stdout.lower()
        except Exception:
            ok = False
    _FONT_CACHE[name] = ok
    return ok


def fonts_directory():
    env = os.environ.get("UNMARKED_FONTS_DIR")
    if env and Path(env).is_dir():
        return env
    return str(FONTS) if any(FONTS.iterdir()) else None


def resolve_font(st, settings):
    custom = settings.get("custom_font") or ""
    if custom:
        return custom
    chosen = settings.get("font_family") or ""
    if chosen and font_available(chosen):
        return chosen
    if font_available(st["font"]):
        return st["font"]
    # Graceful degradation when Anton/Archivo etc. are not installed.
    if "Serif" in st["font"]:
        return "DejaVu Serif"
    if "Mono" in st["font"]:
        return "DejaVu Sans Mono"
    return "DejaVu Sans"


LIBASS_SIZE_FACTOR = {
    "Anton": 1.72, "Archivo": 1.30, "Archivo Black": 1.32,
    "Montserrat": 1.42, "Poppins": 1.78, "Bebas Neue": 1.29,
    "Oswald": 1.69, "Bangers": 1.67, "Luckiest Guy": 1.19,
    "Space Grotesk": 1.42, "DM Sans": 1.29, "Inter": 1.19,
}


def build_ass(words, settings, width=1080, height=1920):
    """Parameterised style engine: all styles share this builder.
    Per-word anims emit one event per word (done/now/future states);
    page anims emit one event per page with an entrance transform."""
    st = STYLES[settings["style"]]
    anim = st["anim"]
    font = resolve_font(st, settings)
    em_size = max(18, round(st["size"] * (width / 1080) * settings["size_scale"] / 100))
    # Auto-fit: shrink so the longest line never clips at the frame edge
    # (active-word pop scale included in the 0.88 safety factor).
    _ff = {"Anton": 0.46, "Bebas Neue": 0.42, "Oswald": 0.48,
           "Bangers": 0.45, "Montserrat": 0.60, "Poppins": 0.60,
           "Archivo Black": 0.60, "Archivo": 0.56, "Inter": 0.55,
           "Space Grotesk": 0.55, "DM Sans": 0.52, "Luckiest Guy": 0.55}
    factor = 0.62 if "Mono" in font else _ff.get(font, 0.56)
    if st["case"] == "upper":
        factor *= 1.08
    longest = 0
    for page in chunk_pages(words, settings):
        for line in page_lines(page, settings):
            chars = sum(len(display_text(w, st)) + (2 if ass_emoji(w, settings) else 0)
                        for w in line) + max(0, len(line) - 1)
            longest = max(longest, chars)
    if longest:
        # + outline ring both sides + letter-spacing: true content width
        est = (longest * em_size * factor * st["scale_x"] / 100
               + 2 * st["outline_eff"] * (width / 1080)
               + max(0, longest - 1) * abs(st["spacing"]) * (width / 1080))
        if est > width * 0.88:
            em_size = max(14, round(em_size * width * 0.88 / est))
    # ASS Fontsize that renders at em_size CSS-equivalent glyphs.
    size = round(em_size * LIBASS_SIZE_FACTOR.get(font, 1.35))
    emph_size = round(size * 1.08)
    primary = ass_colour(st["primary"])
    highlight_hex = settings.get("accent") or st["highlight"]
    highlight = ass_colour(highlight_hex)
    outline_c = ass_colour(st["outline_c"])
    back = ass_colour(st["back"], st["back_alpha"])
    pos_x = round(width * settings["pos_x"] / 100)
    pos_y = round(height * settings["pos_y"] / 100)

    # Bundled heavy fonts (Montserrat ExtraBold, Poppins ExtraBold,
    # Archivo SemiBold, Inter/DM Sans/Space Grotesk/Oswald Bold) only
    # match in libass when Bold=-1 requests a bold weight; Bold=0 makes
    # fontconfig fall back to a light system sans (thin export glyphs,
    # preview/export mismatch). Display fonts (Anton/Bebas/...) are
    # regular-weight files and keep the style's own bold flag.
    _heavy = {"Montserrat", "Poppins", "Archivo", "Inter", "DM Sans",
              "Space Grotesk", "Oswald"}
    eff_bold = -1 if font in _heavy else st['bold']
    # v5.3 ROOT-CAUSE fix for heavy export outline: em_size scales with
    # video width/1080 and size_scale, but outline/shadow were emitted
    # raw. On a 720-wide clip the outline was ~1.5x too thick relative
    # to the glyphs (preview ring scales, export did not). Scale both
    # exactly like the font. BorderStyle 3 outline is box padding:
    # scale with width only.
    _ws = width / 1080
    _ss = settings["size_scale"] / 100
    outline_ass = round(st["outline_eff"] * _ws * (1 if st["border"] == 3 else _ss), 2)
    shadow_ass = round(st["shadow_eff"] * _ws * _ss, 2)
    spacing_ass = round(st["spacing"] * _ws, 2)
    margin_ass = max(10, round(40 * _ws))
    def style_line(name, border, out_c, prim, out_w):
        return (f"Style: {name},{font},{size},{prim},{highlight},{out_c},{back},"
                f"{eff_bold},{st['italic']},0,0,{st['scale_x']},100,{spacing_ass},0,"
                f"{border},{out_w},{shadow_ass},5,{margin_ass},{margin_ass},{margin_ass},1")

    header = f"""[Script Info]
Title: Unmarked captions ({st['label']})
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{style_line('Default', st['border'], outline_c, primary, outline_ass)}
{style_line('Hl', 3, highlight, ass_colour('#111111'), max(6, round(em_size * 0.16)))}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def emoji_suffix(word):
        e = ass_emoji(word, settings)
        if not e:
            return ""
        return r" {\fnNoto Sans Symbols2}" + e + r"{\fn" + font + "}"

    def segment(page, idx, state, flags):
        """One word with explicit state tags (no \\r, so page entrance
        transforms and per-word states compose predictably)."""
        w = page[idx]
        text = display_text(w, st) + emoji_suffix(w)
        emph = flags[idx]
        # Signature: words react to voice. amp is 0..1 loudness of this
        # word vs the clip (see analyse_amplitudes); loud grows, whisper
        # shrinks. Preview mirrors this in JS.
        amp = w.get("amp") if settings.get("voice_react") else None
        vscale = 0.97 + 0.06 * amp if isinstance(amp, (int, float)) else 1.0  # gentle; transform scale must not eat word gaps
        wsize = max(14, round(size * vscale))
        wemph = max(16, round(emph_size * vscale))
        sz = wemph if emph else wsize  # emphasis size in EVERY state
        btag = r"\b1" if emph else "" 
        # Emphasis is size/bold only -- colour belongs to the ONE active
        # word (Obzy: two gold words at once reads as a bug).
        base = (r"{\c" + primary
                + (r"\b1\fs" + str(wemph) if emph else r"\fs" + str(wsize))
                + r"\u0\blur0\alpha&H00\frz0}")
        if state == "plain" or anim in ("fade", "boxed", "slide"):
            return base + text
        if state == "future" and st.get("reveal") == "word":
            # Upcoming word hidden but present: layout reserved, no jump.
            # Preview mirrors with opacity 0 on the same span.
            return (r"{\c" + primary + btag + r"\fs" + str(sz)
                    + r"\u0\blur0\alpha&HFF}" + text)
        if anim == "keyword":
            if state == "now" and idx == keyword_index(page):
                return (r"{\c" + highlight + r"\b1\fs" + str(wemph)
                        + r"\fscx92\fscy92\t(0,160,0.6,\fscx112\fscy112)"
                        r"\t(160,300,0.6,\fscx104\fscy104)}" + text)
            if state == "now":
                return (r"{\c" + primary + btag + r"\fs" + str(sz)
                        + r"\fscx92\fscy92\t(0,150,0.6,\fscx110\fscy110)"
                        r"\t(150,270,0.6,\fscx104\fscy104)}" + text)
            return base + text
        if anim in ("stamp", "stomp"):
            if state == "now":
                rot = r"\frz-2\t(0,190,0.6,\frz-1)" if anim == "stamp" else ""
                return (r"{\c" + highlight + btag + r"\fs" + str(sz)
                        + r"\fscx128\fscy128\alpha&H40"
                        + r"\t(0,190,0.6,\fscx104\fscy104\alpha&H00)"
                        + rot + "}" + text)
            return base + text
        if state == "done":
            if anim in ("karaoke", "pop", "bounce", "wave", "comic"):
                # Paid feel: only the active word is coloured; spoken
                # words return to primary (karaoke-fill styles keep fill).
                if anim == "comic":
                    col = ass_colour(COMIC_PALETTE[idx % len(COMIC_PALETTE)])
                elif st.get("fill"):
                    col = highlight
                else:
                    col = primary
                return r"{\c" + col + btag + r"\fs" + str(sz) + r"\u0\blur0\alpha&H00}" + text
            if anim == "blur":
                return r"{\c" + primary + btag + r"\fs" + str(sz) + r"\blur3\alpha&H70}" + text
            if anim == "typewriter":
                return base + text
            return base + text
        if state == "future":
            if st.get("fill"):
                # Sing-along: upcoming words visible but dimmed (~55%),
                # spoken words stay filled. Preview mirrors opacity .55.
                return (r"{\c" + primary + btag + r"\fs" + str(sz)
                        + r"\u0\blur0\alpha&H73}" + text)
            if anim == "typewriter":
                return r"{\alpha&HFF}" + text
            if anim == "blur":
                return r"{\c" + primary + btag + r"\fs" + str(sz) + r"\blur8\alpha&H99}" + text
            return base + text
        # state == "now": the active-word animation vocabulary
        if anim == "karaoke":
            return (r"{\c" + highlight + btag + r"\fs" + str(sz) +
                    r"\fscx94\fscy94\t(0,150,0.6,\fscx112\fscy112)"
                    r"\t(150,270,0.6,\fscx105\fscy105)}" + text)
        if anim == "pop":
            return (r"{\c" + highlight + btag + r"\fs" + str(sz) +
                    r"\fscx88\fscy88\t(0,150,0.6,\fscx112\fscy112)"
                    r"\t(150,270,0.6,\fscx104\fscy104)}" + text)
        if anim == "bounce":
            return (r"{\c" + highlight + btag + r"\fs" + str(sz) +
                    r"\fscx92\fscy92\frz-2\t(0,150,0.6,\fscx112\fscy112\frz1)"
                    r"\t(150,280,0.6,\fscx104\fscy104\frz0)}" + text)
        if anim == "wave":
            return (r"{\c" + highlight + btag + r"\fs" + str(sz) +
                    r"\frz-3\fscx104\fscy104\t(0,160,0.6,\frz3)"
                    r"\t(160,300,0.6,\frz0\fscx102\fscy102)}" + text)
        if anim == "comic":
            rot = (-2, 2, -1, 2)[idx % 4]
            return (r"{\c" + ass_colour(COMIC_PALETTE[idx % len(COMIC_PALETTE)]) +
                    btag + r"\fs" + str(sz) + r"\frz" + str(rot) +
                    r"\fscx90\fscy90\t(0,150,0.6,\fscx112\fscy112)"
                    r"\t(150,270,0.6,\fscx104\fscy104)}" + text)
        if anim == "neon":
            return (r"{\c" + highlight + btag + r"\fs" + str(sz) +
                    r"\blur1\fscx100\fscy100\t(0,170,0.6,\blur3\fscx106\fscy106)"
                    r"\t(170,320,0.6,\blur2\fscx102\fscy102)}" + text)
        if anim == "glow":
            return (r"{\c" + highlight + btag + r"\fs" + str(sz) +
                    r"\blur2\fscx100\fscy100\t(0,180,0.6,\blur4\fscx106\fscy106)"
                    r"\t(180,360,0.6,\blur2\fscx102\fscy102)}" + text)
        if anim == "underline":
            return (r"{\c" + highlight + btag + r"\fs" + str(sz) +
                    r"\u1\fscx100\fscy100\t(0,160,0.6,\fscx106\fscy106)}" + text)
        if anim == "highlight":
            # Marker: dark crisp text, no stroke inside the block
            # (BorderStyle 3 box = the marker), generous padding,
            # same font size as neighbours, gentle grow.
            return (r"{\rHl\fs" + str(wsize) + r"\bord"
                    + str(max(6, round(em_size * 0.16)))
                    + r"\shad0\fscx96\fscy96\t(0,160,0.6,\fscx104\fscy104)"
                    r"\t(160,280,0.6,\fscx102\fscy102)}" + text + r"{\rDefault}")
        if anim == "typewriter":
            return (r"{\c" + highlight + r"\b1\fs" + str(wsize) + "}"
                    + text + r"{\c" + primary + "}_")
        if anim == "blur":
            return (r"{\c" + highlight + r"\b1\fs" + str(wsize) +
                    r"\blur0\alpha&H00\fscx104\fscy104\t(0,180,0.6,\fscx101\fscy101)}" + text)
        return base + text

    def render_page(page, active_idx, flags):
        lines, idx = [], 0
        for line in page_lines(page, settings):
            parts = []
            for _ in line:
                if active_idx is None:
                    state = "plain"
                elif idx < active_idx:
                    state = "done"
                elif idx == active_idx:
                    state = "now"
                else:
                    state = "future"
                parts.append(segment(page, idx, state, flags))
                idx += 1
            # Pauses leave space: a real gap before a word earns extra
            # hard spaces, so silence is visible in the caption line.
            joined = parts[0] if parts else ""
            base_idx = idx - len(parts)
            for k in range(1, len(parts)):
                gap = page[base_idx + k]["start"] - page[base_idx + k - 1]["end"]
                joined += (r" \h\h " if settings.get("voice_react") and gap > 0.38
                           else " ") + parts[k]
            lines.append(joined)
        return r"\N".join(lines)

    def entrance():
        if anim == "fade":
            return r"{\fad(140,60)}" if st["label"] == "Soft Fade" else \
                r"{\fad(120,60)\fscx97\fscy97\t(0,200,0.6,\fscx100\fscy100)}"
        if anim == "boxed":
            return r"{\fad(110,50)\fscx97\fscy97\t(0,200,0.6,\fscx100\fscy100)}"
        if anim == "keyword":
            return (r"{\fad(90,50)\fscx94\fscy94\t(0,170,0.6,\fscx102\fscy102)"
                    r"\t(170,290,0.6,\fscx100\fscy100)}")
        if anim == "slide":
            return (r"{\fad(60,40)\move(" + str(pos_x - round(width * 0.03)) + ","
                    + str(pos_y + round(height * 0.012)) + "," + str(pos_x) + ","
                    + str(pos_y) + ",0,260)}")
        if anim == "stamp":
            return (r"{\frz-2\fscx128\fscy128\alpha&H40"
                    r"\t(0,190,0.6,\fscx100\fscy100\alpha&H00\frz-1)}")
        if anim == "stomp":
            return (r"{\fscx138\fscy138\alpha&H60"
                    r"\t(0,190,0.6,\fscx100\fscy100\alpha&H00)}")
        return ""

    events = []
    for page in chunk_pages(words, settings):
        flags = emphasis_flags(page, settings)
        page_start, page_end = page[0]["start"], max(page[-1]["end"], page[0]["start"] + 0.4)
        if anim in PER_WORD_ANIMS or st.get("reveal") == "word":
            for i, w in enumerate(page):
                end = page[i + 1]["start"] if i + 1 < len(page) else page_end
                end = max(end, w["start"] + 0.12)
                prefix = r"{\an5\pos(" + str(pos_x) + "," + str(pos_y) + ")}"
                events.append((w["start"], end,
                               prefix + render_page(page, i, flags)))
        else:
            prefix = r"{\an5"
            if anim != "slide":  # slide carries its own \move
                prefix += r"\pos(" + str(pos_x) + "," + str(pos_y) + ")"
            prefix += "}"
            events.append((page_start, page_end,
                           prefix + entrance() + render_page(page, None, flags)))
    body = "\n".join(
        f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Default,,0,0,0,,{text}"
        for s, e, text in events)
    return header + body + "\n"


def _cue_text(page, settings, with_emoji=False):
    lines = []
    for line in page_lines(page, settings):
        parts = []
        for w in line:
            t = w["text"]
            if with_emoji:
                e = emoji_for(w, settings)
                if e:
                    t += " " + e
            parts.append(t)
        lines.append(" ".join(parts))
    return "\n".join(lines)


def build_srt(words, settings=None):
    settings = settings or normalize_settings(None)
    def ts(t):
        h, rem = divmod(max(0.0, t), 3600)
        m, s = divmod(rem, 60)
        ms = int(round((s % 1) * 1000))
        if ms == 1000:
            s, ms = int(s) + 1, 0
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{ms:03d}"
    out = []
    for i, page in enumerate(chunk_pages(words, settings), 1):
        out.append(f"{i}\n{ts(page[0]['start'])} --> {ts(page[-1]['end'])}\n"
                   + _cue_text(page, settings) + "\n")
    return "\n".join(out)


def build_vtt(words, settings=None):
    settings = settings or normalize_settings(None)
    def ts(t):
        h, rem = divmod(max(0.0, t), 3600)
        m, s = divmod(rem, 60)
        ms = int(round((s % 1) * 1000))
        if ms == 1000:
            s, ms = int(s) + 1, 0
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d}.{ms:03d}"
    out = ["WEBVTT\n"]
    for page in chunk_pages(words, settings):
        out.append(f"{ts(page[0]['start'])} --> {ts(page[-1]['end'])}\n"
                   + _cue_text(page, settings) + "\n")
    return "\n".join(out)


def probe_size(video):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video)],
            capture_output=True, text=True, timeout=30).stdout.strip()
        w, h = out.split(",")[:2]
        return int(w), int(h)
    except Exception:
        return 1080, 1920


def probe_audio_codec(video):
    try:
        return subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=codec_name", "-of", "csv=p=0",
             str(video)], capture_output=True, text=True,
            timeout=30).stdout.strip().lower()
    except Exception:
        return ""


_MODEL_CACHE = {}

# ---------- transcription engine detection / install ----------

_ENGINE_MODULES = (("faster_whisper", "faster-whisper"),
                   ("whisper", "openai-whisper"))
_ENGINE_INSTALL = {"state": "idle", "log": []}
_ENGINE_INSTALL_LOCK = threading.RLock()


def engine_status():
    """Fresh check for a local transcription engine.

    Invalidates import caches first so an engine installed while the
    server is already running (in-app install button) is seen without
    a restart. Uses find_spec rather than importing, so health checks
    stay cheap and never load a half-installed package mid-install;
    the install worker does a real import to verify (see below), and
    transcribe() imports lazily on every call.
    """
    importlib.invalidate_caches()
    for module, name in _ENGINE_MODULES:
        try:
            if importlib.util.find_spec(module) is not None:
                return {"installed": True, "name": name}
        except Exception:
            continue
    return {"installed": False, "name": None}


def _engine_install_log(line):
    with _ENGINE_INSTALL_LOCK:
        _ENGINE_INSTALL["log"].append(str(line).rstrip())
        del _ENGINE_INSTALL["log"][:-200]


def engine_install_status():
    with _ENGINE_INSTALL_LOCK:
        state = _ENGINE_INSTALL["state"]
        log = list(_ENGINE_INSTALL["log"][-30:])
    return {"state": state, "log": log,
            "installed": engine_status()["installed"]}


def _run_engine_install():
    """Background worker: pip-install faster-whisper into this Python.

    Uses sys.executable so the engine lands in the exact interpreter
    running the server (the mismatch that made start.bat installs
    invisible to the app). av<19 pin: faster-whisper 1.2.1 breaks
    with PyAV 19+ (verified 2026-12-22).
    """
    cmd = [sys.executable, "-m", "pip", "install", "faster-whisper", "av<19"]
    _engine_install_log("Installing the transcription engine "
                        "(faster-whisper). This can take a few minutes...")
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                bufsize=1)
        for line in proc.stdout:
            if line.strip():
                _engine_install_log(line)
        returncode = proc.wait()
    except Exception as e:
        _engine_install_log(f"Could not start the installer: {e}")
        with _ENGINE_INSTALL_LOCK:
            _ENGINE_INSTALL["state"] = "error"
        return
    if returncode != 0:
        _engine_install_log(
            f"Install failed (pip exited with code {returncode}). "
            "Check your internet connection and try again, or import "
            "an SRT file instead.")
        with _ENGINE_INSTALL_LOCK:
            _ENGINE_INSTALL["state"] = "error"
        return
    # Make the just-installed package importable in this process and
    # prove it with a real import, so transcription works immediately
    # with no restart (transcribe() imports lazily on every call).
    importlib.invalidate_caches()
    try:
        from faster_whisper import WhisperModel  # noqa: F401
    except Exception as e:
        _engine_install_log(
            "Install finished, but the engine still cannot be loaded "
            f"({type(e).__name__}: {e}). Try the install button again, "
            "or import an SRT file instead.")
        with _ENGINE_INSTALL_LOCK:
            _ENGINE_INSTALL["state"] = "error"
        return
    _engine_install_log("Transcription engine installed and verified. "
                        "You can caption a video now - no restart needed.")
    with _ENGINE_INSTALL_LOCK:
        _ENGINE_INSTALL["state"] = "done"


def start_engine_install():
    """Start the background install unless one is running or the
    engine is already installed (then short-circuit to done)."""
    with _ENGINE_INSTALL_LOCK:
        if _ENGINE_INSTALL["state"] == "running":
            return engine_install_status()
    status = engine_status()
    if status["installed"]:
        with _ENGINE_INSTALL_LOCK:
            _ENGINE_INSTALL["state"] = "done"
            _ENGINE_INSTALL["log"] = [
                f"Transcription engine already installed "
                f"({status['name']}). Nothing to do."]
        return engine_install_status()
    with _ENGINE_INSTALL_LOCK:
        # Re-check under the lock so two simultaneous clicks cannot
        # both launch pip.
        if _ENGINE_INSTALL["state"] == "running":
            return engine_install_status()
        _ENGINE_INSTALL["state"] = "running"
        _ENGINE_INSTALL["log"] = []
    threading.Thread(target=_run_engine_install, daemon=True).start()
    return engine_install_status()


def transcribe(video):
    """Return (words, engine) or (None, reason). Local only.

    Any engine failure (model download blocked, corrupt audio, ...) returns
    a readable reason instead of raising, so the upload still creates a job
    the user can attach an SRT to.
    """
    model_name = os.environ.get("UNMARKED_MODEL", "base")
    # HF's Xet transfer path 403s on some networks/proxies; the plain HTTPS
    # path works everywhere, so prefer it for the one-time model download.
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    # Fresh import lookup on every call: an engine installed through
    # the in-app button while the server runs must work immediately,
    # with no restart.
    importlib.invalidate_caches()
    try:
        from faster_whisper import WhisperModel
    except Exception:
        WhisperModel = None
    if WhisperModel is not None:
        try:
            model = _MODEL_CACHE.get(model_name)
            if model is None:
                model = WhisperModel(model_name, device="cpu",
                                     compute_type="int8")
                _MODEL_CACHE[model_name] = model
            segments, _ = model.transcribe(str(video), word_timestamps=True)
            words = [{"start": round(w.start, 3), "end": round(w.end, 3),
                      "text": w.word.strip()}
                     for seg in segments for w in (seg.words or [])
                     if w.word.strip()]
            return words, f"faster-whisper ({model_name})"
        except Exception as e:
            return None, (f"Transcription failed ({type(e).__name__}: {e}). "
                          "Check your connection for the first-run model "
                          "download, or import an SRT file instead.")
    try:
        import whisper
    except Exception:
        return None, ("No local transcription engine installed yet. Click "
                      "the \"Install transcription engine\" button to add it "
                      "(free, runs on your PC, no restart needed), or "
                      "import an SRT file instead.")
    try:
        model = whisper.load_model(model_name)
        result = model.transcribe(str(video), word_timestamps=True)
        words = [{"start": round(w["start"], 3), "end": round(w["end"], 3),
                  "text": w["word"].strip()}
                 for seg in result["segments"] for w in seg.get("words", [])
                 if w["word"].strip()]
        return words, f"openai-whisper ({model_name})"
    except Exception as e:
        return None, (f"Transcription failed ({type(e).__name__}: {e}). "
                      "Import an SRT file instead.")


def analyse_amplitudes(video, words):
    """Per-word loudness (0..1) from the clip's own audio.

    Decodes mono 16 kHz PCM with ffmpeg, RMS per word window, then
    normalises between the 10th and 95th percentile so one shout does
    not flatten everything. Words keep no amp if audio is missing.
    """
    if not words:
        return words
    try:
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(video), "-vn",
             "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
            capture_output=True, timeout=300)
        raw = proc.stdout
        if proc.returncode != 0 or len(raw) < 3200:
            return words
    except Exception:
        return words
    import array, math
    samples = array.array("h")
    samples.frombytes(raw[:len(raw) // 2 * 2])
    rate = 16000
    levels = []
    for w in words:
        a = max(0, int(w["start"] * rate))
        b = min(len(samples), max(a + 1, int(w["end"] * rate)))
        seg = samples[a:b]
        rms = math.sqrt(sum(x * x for x in seg) / len(seg)) if seg else 0.0
        levels.append(20 * math.log10(rms / 32768.0) if rms > 0 else -80.0)
    ordered = sorted(levels)
    lo = ordered[max(0, int(0.10 * (len(ordered) - 1)))]
    hi = ordered[min(len(ordered) - 1, int(0.95 * (len(ordered) - 1)))]
    span = max(6.0, hi - lo)
    for w, db in zip(words, levels):
        w["amp"] = round(max(0.0, min(1.0, (db - lo) / span)), 3)
    # Smooth loudness across neighbours so word sizes glide instead of
    # jumping word to word (the "vibrating captions" complaint).
    amps = [w.get("amp") for w in words]
    for i, w in enumerate(words):
        if amps[i] is None:
            continue
        vals = [amps[j] for j in (i - 1, i, i + 1)
                if 0 <= j < len(amps) and amps[j] is not None]
        w["amp"] = round(0.25 * vals[0] + 0.5 * amps[i] + 0.25 * vals[-1]
                         if len(vals) > 1 else amps[i], 3)
    return words


def burn_in(video, words, settings, out_path):
    """settings: normalized dict (a bare style name is also accepted)."""
    if isinstance(settings, str):
        settings = normalize_settings({"style": settings})
    w, h = probe_size(video)
    ass_path = out_path.with_suffix(".ass")
    ass_path.write_text(build_ass(words, settings, w, h), encoding="utf-8")

    def filter_path(p):
        # ffmpeg filter args treat ':' and '\' specially; a raw Windows
        # path (C:\...) breaks the ass filter, so escape for filtergraph.
        s = str(p).replace("\\", "/").replace(":", "\\:")
        return "'" + s.replace("'", "\\'") + "'"

    filt = f"ass={filter_path(ass_path)}"
    fd = fonts_directory()
    if fd:
        filt += f":fontsdir={filter_path(fd)}"
    # Native resolution always (no downscale -- that was softening text
    # on top of the encode); only shave an odd dimension to even, which
    # yuv420p requires. PlayRes already matches w/h in build_ass, so
    # libass renders captions at full video resolution, never upscaled.
    if w % 2 or h % 2:
        filt += ",scale=trunc(iw/2)*2:trunc(ih/2)*2"
    filt += ",format=yuv420p"
    q = EXPORT_QUALITY[settings.get("export_quality", "high")]
    # Keep original audio bit-exact when MP4 can carry it; otherwise
    # re-encode AAC at 192k (old code always re-encoded at 160k).
    acodec = probe_audio_codec(video)
    audio = (["-c:a", "copy"] if acodec in ("aac", "mp3")
             else ["-c:a", "aac", "-b:a", "192k"])
    cmd = ["ffmpeg", "-y", "-i", str(video), "-vf", filt,
           "-c:v", "libx264", "-profile:v", "high",
           "-preset", q["preset"], "-crf", q["crf"],
           "-pix_fmt", "yuv420p"] + audio + \
          ["-movflags", "+faststart", str(out_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0 or not out_path.exists():
        raise RuntimeError("ffmpeg failed: " + proc.stderr[-1500:])
    return out_path


def font_family_name(data, fallback):
    """Minimal sfnt 'name' table parser so an uploaded .ttf/.otf can be
    referenced by its real family name in ASS. Falls back to filename."""
    try:
        if len(data) < 12:
            return fallback
        num_tables = struct.unpack(">H", data[4:6])[0]
        name_off = name_len = None
        for i in range(num_tables):
            rec = 12 + i * 16
            if data[rec:rec + 4] == b"name":
                name_off, name_len = struct.unpack(">II", data[rec + 8:rec + 16])
                break
        if name_off is None:
            return fallback
        count, storage = struct.unpack(">HH", data[name_off + 2:name_off + 6])
        best = {}
        for i in range(count):
            rec = name_off + 6 + i * 12
            platform, _enc, _lang, name_id, length, offset = struct.unpack(
                ">HHHHHH", data[rec:rec + 12])
            if name_id not in (1, 16) or length == 0:
                continue
            raw = data[name_off + storage + offset:
                       name_off + storage + offset + length]
            try:
                text = raw.decode("utf-16-be") if platform in (0, 3) \
                    else raw.decode("mac_roman")
            except Exception:
                continue
            text = text.strip("\x00 ").strip()
            if text and (name_id not in best or platform == 3):
                best[name_id] = text
        return best.get(16) or best.get(1) or fallback
    except Exception:
        return fallback


# ---------- HTTP ----------

def parse_multipart(body, content_type):
    """Minimal multipart/form-data parser -> {name: (filename, bytes)}."""
    m = re.search(r"boundary=(.+)$", content_type)
    if not m:
        return {}
    boundary = m.group(1).strip().strip('"').encode()
    fields = {}
    for part in body.split(b"--" + boundary):
        if b"\r\n\r\n" not in part:
            continue
        head, data = part.split(b"\r\n\r\n", 1)
        if data.endswith(b"\r\n"):
            data = data[:-2]
        name_m = re.search(rb'name="([^"]+)"', head)
        if not name_m:
            continue
        file_m = re.search(rb'filename="([^"]*)"', head)
        fields[name_m.group(1).decode()] = (
            file_m.group(1).decode() if file_m else None, data)
    return fields


def styles_meta():
    return {k: {f: st[f] for f in ("label", "group", "anim", "font", "size",
                                    "primary", "highlight", "outline_c",
                                    "outline", "shadow", "border", "bold",
                                    "italic", "case", "spacing", "wpl", "lpp", "fill",
                                    "outline_eff", "shadow_eff", "back",
                                    "back_alpha", "desc", "reveal")}
            for k, st in STYLES.items()}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[{self.command}] {self.path}")

    def send_json(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_text(self, text, filename, ctype="text/plain; charset=utf-8"):
        data = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BYTES:
            raise ValueError("File too large (500 MB limit).")
        return self.rfile.read(length)

    def do_GET(self):
        parsed = urlparse(self.path)
        path, qs = parsed.path, parse_qs(parsed.query)
        if path == "/":
            data = render_page().encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif path == "/api/health":
            self.send_json({"ok": True, "version": VERSION,
                            "ffmpeg": bool(shutil.which("ffmpeg")),
                            "engine": engine_status(),
                            "styles": list(STYLES), "style_count": len(STYLES),
                            "fonts": bundled_fonts()})
        elif path == "/api/engine/install/status":
            self.send_json(engine_install_status())
        elif path == "/api/styles":
            self.send_json({"styles": styles_meta(),
                            "defaults": DEFAULT_SETTINGS})
        elif path in ("/logo.svg", "/logo-mark.svg", "/favicon.svg"):
            target = ROOT / path.lstrip("/")
            if target.is_file():
                data = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/svg+xml")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers(); self.wfile.write(data)
            else:
                self.send_json({"error": "Not found."}, 404)
        elif path.startswith("/files/"):
            self.serve_file(path[len("/files/"):])
        elif re.fullmatch(r"/api/jobs/[\w-]+/captions\.(srt|vtt|ass)", path):
            job = JOBS.get(path.split("/")[3])
            if not job or not job["words"]:
                return self.send_json({"error": "No captions for this job."}, 404)
            settings = settings_from_query(qs)
            ext = path.rsplit(".", 1)[1]
            if ext == "srt":
                self.send_text(build_srt(job["words"], settings), "captions.srt")
            elif ext == "vtt":
                self.send_text(build_vtt(job["words"], settings), "captions.vtt",
                               "text/vtt; charset=utf-8")
            else:
                w, h = probe_size(job["video"])
                self.send_text(build_ass(job["words"], settings, w, h),
                               f"captions-{settings['style']}.ass")
        else:
            self.send_json({"error": "Not found."}, 404)

    def serve_file(self, rel):
        rel = unquote(rel)
        for base in (UPLOADS, OUTPUTS, FONTS, SAMPLES):
            target = (base / rel).resolve()
            if str(target).startswith(str(base.resolve())) and target.is_file():
                data = target.read_bytes()
                ctype = {".mp4": "video/mp4", ".mov": "video/quicktime",
                         ".webm": "video/webm", ".srt": "text/plain",
                         ".vtt": "text/vtt", ".ass": "text/plain",
                         ".ttf": "font/ttf", ".otf": "font/otf"}.get(
                             target.suffix.lower(), "application/octet-stream")
                # Range support: without it browsers cannot seek the
                # preview video (click-a-word / scrubbing resets to 0).
                start, end, status = 0, len(data) - 1, 200
                rng = re.fullmatch(r"bytes=(\d*)-(\d*)",
                                   self.headers.get("Range", "").strip())
                if rng and (rng.group(1) or rng.group(2)):
                    if rng.group(1):
                        start = int(rng.group(1))
                        if rng.group(2):
                            end = min(int(rng.group(2)), end)
                    else:  # suffix range: last N bytes
                        start = max(0, len(data) - int(rng.group(2)))
                    if start > end:
                        self.send_response(416)
                        self.send_header("Content-Range",
                                         f"bytes */{len(data)}")
                        self.end_headers()
                        return
                    status = 206
                chunk = data[start:end + 1]
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                if status == 206:
                    self.send_header("Content-Range",
                                     f"bytes {start}-{end}/{len(data)}")
                self.send_header("Content-Disposition",
                                 f'attachment; filename="{target.name}"'
                                 if base == OUTPUTS else "inline")
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                self.wfile.write(chunk)
                return
        self.send_json({"error": "File not found."}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/engine/install":
                # Drain any body so the connection stays clean, then
                # start (or short-circuit) the background install.
                self.read_body()
                return self.send_json(start_engine_install())
            if path == "/api/upload":
                return self.handle_upload()
            if path == "/api/font":
                return self.handle_font()
            m = re.fullmatch(r"/api/jobs/([\w-]+)/srt", path)
            if m:
                return self.handle_srt(m.group(1))
            m = re.fullmatch(r"/api/jobs/([\w-]+)/export", path)
            if m:
                return self.handle_export(m.group(1))
            m = re.fullmatch(r"/api/jobs/([\w-]+)/words", path)
            if m:
                return self.handle_words(m.group(1))
            self.send_json({"error": "Not found."}, 404)
        except Exception as e:
            self.send_json({"error": str(e)}, 400)

    def handle_upload(self):
        fields = parse_multipart(self.read_body(), self.headers.get("Content-Type", ""))
        filename, data = fields.get("video", (None, b""))
        if not filename or not data:
            return self.send_json({"error": "Choose a video file first."}, 400)
        ext = Path(filename).suffix.lower()
        if ext not in VIDEO_EXTS:
            return self.send_json({"error": f"Unsupported video type: {ext}"}, 400)
        job_id = uuid.uuid4().hex[:12]
        video_path = UPLOADS / f"{job_id}{ext}"
        video_path.write_bytes(data)
        words, source, note = [], "", ""
        srt_name, srt_data = fields.get("srt", (None, b""))
        if srt_name and srt_data:
            words = parse_srt(srt_data.decode("utf-8", "replace"))
            source = "SRT import"
            if not words:
                note = "That SRT had no readable cues. Try another file."
        else:
            found, engine = transcribe(video_path)
            if found:
                words, source = found, engine
            elif found is not None:
                note = ("Transcription ran but found no speech. "
                        "Import an SRT file instead.")
            else:
                note = engine
        if words:
            words = analyse_amplitudes(video_path, words)
        with LOCK:
            JOBS[job_id] = {"video": video_path, "words": words, "source": source}
        self.send_json({"job_id": job_id, "words": words, "source": source,
                        "note": note, "video_url": f"/files/{video_path.name}"})

    def handle_font(self):
        """Custom-font upload (.ttf/.otf) — free, stored locally in fonts/."""
        fields = parse_multipart(self.read_body(), self.headers.get("Content-Type", ""))
        filename, data = fields.get("font", (None, b""))
        if not filename or not data:
            return self.send_json({"error": "Choose a .ttf or .otf font file."}, 400)
        ext = Path(filename).suffix.lower()
        if ext not in FONT_EXTS:
            return self.send_json({"error": "Only .ttf and .otf fonts are supported."}, 400)
        if len(data) > 32 * 1024 * 1024:
            return self.send_json({"error": "Font file too large (32 MB limit)."}, 400)
        safe = re.sub(r"[^A-Za-z0-9._\-]", "_", Path(filename).name)
        target = FONTS / safe
        target.write_bytes(data)
        _FONT_CACHE.clear()
        family = font_family_name(data, Path(safe).stem)
        self.send_json({"font": family, "file": safe, "url": f"/files/{safe}"})

    def handle_srt(self, job_id):
        job = JOBS.get(job_id)
        if not job:
            return self.send_json({"error": "Unknown job. Upload the video again."}, 404)
        fields = parse_multipart(self.read_body(), self.headers.get("Content-Type", ""))
        _, data = fields.get("srt", (None, b""))
        words = parse_srt(data.decode("utf-8", "replace")) if data else []
        if not words:
            return self.send_json({"error": "That SRT had no readable cues."}, 400)
        job["words"] = analyse_amplitudes(job["video"], words)
        job["source"] = "SRT import"
        self.send_json({"job_id": job_id, "words": words, "source": job["source"]})

    def handle_words(self, job_id):
        """Save user-edited word text/timing/emphasis/emoji from the editor."""
        job = JOBS.get(job_id)
        if not job:
            return self.send_json({"error": "Unknown job. Upload the video again."}, 404)
        payload = json.loads(self.read_body() or b"{}")
        raw = payload.get("words")
        if not isinstance(raw, list) or not raw:
            return self.send_json({"error": "No words supplied."}, 400)
        words = []
        for w in raw[:5000]:
            try:
                start, end = float(w["start"]), float(w["end"])
                text = str(w["text"]).strip()
            except (KeyError, TypeError, ValueError):
                return self.send_json({"error": "Each word needs text, start, end."}, 400)
            if not text or start < 0 or end <= start:
                return self.send_json(
                    {"error": f"Bad timing for '{text}': end must be after start."}, 400)
            # v5 edit fix: "forest hi" typed into one row must become two
            # timed words, not one phrase the renderer/export mishandles.
            parts = text.split()
            weights = [len(t) + 1 for t in parts]
            total_w = sum(weights)
            cursor = start
            for k, part in enumerate(parts):
                seg_end = end if k == len(parts) - 1 else cursor + (end - start) * weights[k] / total_w
                entry = {"start": round(cursor, 3), "end": round(seg_end, 3), "text": part}
                if isinstance(w.get("amp"), (int, float)):
                    entry["amp"] = round(max(0.0, min(1.0, float(w["amp"]))), 3)
                if isinstance(w.get("emph"), bool):
                    entry["emph"] = w["emph"]
                if k == len(parts) - 1 and isinstance(w.get("emoji"), str) and w["emoji"].strip():
                    entry["emoji"] = w["emoji"].strip()[:16]
                words.append(entry)
                cursor = seg_end
        words.sort(key=lambda w: w["start"])
        job["words"] = words
        self.send_json({"job_id": job_id, "words": words, "saved": len(words)})

    def handle_export(self, job_id):
        job = JOBS.get(job_id)
        if not job:
            return self.send_json({"error": "Unknown job. Upload the video again."}, 404)
        if not job["words"]:
            return self.send_json({"error": "No captions yet — transcribe or import an SRT."}, 400)
        payload = json.loads(self.read_body() or b"{}")
        raw = payload.get("settings") if isinstance(payload.get("settings"), dict) else payload
        settings = normalize_settings(raw)
        out = OUTPUTS / f"unmarked-{job_id}-{settings['style']}.mp4"
        burn_in(job["video"], job["words"], settings, out)
        self.send_json({"download_url": f"/files/{out.name}",
                        "ass_url": f"/files/{out.with_suffix('.ass').name}",
                        "style": settings["style"], "settings": settings})


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Unmarked — captions without the tax</title>
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<meta name="description" content="Free open-source animated captions that react to your voice. No credits, no watermark, runs on your machine.">
<style>
__FONT_FACES__
@font-face{font-family:Archivo;src:url(/files/Archivo-Bold.ttf);font-weight:600 900}
@font-face{font-family:Inter;src:url(/files/Inter-Regular.ttf);font-weight:400}
@font-face{font-family:Inter;src:url(/files/Inter-SemiBold.ttf);font-weight:600}
@font-face{font-family:Inter;src:url(/files/Inter-Bold.ttf);font-weight:700 900}
:root{--bg:#14182B;--bg2:#0E1120;--panel:#1B2038;--panel2:#212747;--line:#2C3358;
 --text:#FFFFFF;--muted:#A7AECB;--marker:#FFD84D;--red:#E62B2B;--cyan:#4CC9F0}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font-family:Inter,system-ui,sans-serif;background:
 radial-gradient(900px 500px at 85% -5%,rgba(255,216,77,.10),transparent 60%),
 radial-gradient(800px 600px at -10% 30%,rgba(76,201,240,.08),transparent 60%),
 var(--bg);color:var(--text);overflow-x:hidden}
::selection{background:var(--marker);color:#14182B}
a{color:inherit}
nav{position:sticky;top:0;z-index:50;backdrop-filter:blur(14px);
 background:rgba(20,24,43,.82);border-bottom:1px solid var(--line)}
.navin{max-width:1180px;margin:0 auto;padding:14px 20px;display:flex;align-items:center;gap:28px}
.logo{font-family:Anton,sans-serif;font-size:27px;letter-spacing:.5px;text-decoration:none}
.logo span{color:var(--red)}
.navlinks{display:flex;gap:22px;margin-left:auto;font-weight:600;font-size:14px}
.navlinks a{color:var(--muted);text-decoration:none;transition:color .15s}
.navlinks a:hover{color:var(--marker)}
.pill{border:1px solid var(--line);border-radius:999px;padding:6px 13px;font-size:12.5px;
 font-weight:700;color:var(--marker);background:rgba(255,216,77,.07);white-space:nowrap}
main{max-width:1180px;margin:0 auto;padding:0 20px 70px}
.hero{display:grid;grid-template-columns:1.15fr .85fr;gap:44px;align-items:center;padding:56px 0 30px}
.kicker{display:inline-flex;gap:8px;align-items:center;font-size:12.5px;font-weight:800;
 letter-spacing:.14em;text-transform:uppercase;color:var(--marker)}
.kicker::before{content:"";width:26px;height:3px;background:var(--marker);border-radius:2px}
h1{font-family:Anton,sans-serif;font-weight:400;font-size:clamp(44px,6.4vw,76px);
 line-height:1.02;margin:16px 0 18px;text-transform:uppercase}
h1 .mark{background:linear-gradient(transparent 58%,rgba(255,216,77,.85) 58%,rgba(255,216,77,.85) 92%,transparent 92%);
 padding:0 .08em;color:#fff}
h1 .tax{color:var(--red);position:relative;white-space:nowrap}
h1 .tax::after{content:"";position:absolute;left:-2%;right:-2%;top:52%;height:.09em;
 background:var(--marker);transform:rotate(-3deg);border-radius:3px}
.lede{font-size:19px;line-height:1.55;color:var(--muted);max-width:540px;margin:0 0 28px}
.lede b{color:#fff}
.cta{display:flex;flex-wrap:wrap;gap:14px;align-items:center}
button{font-family:Inter,sans-serif;background:var(--marker);color:#14182B;border:0;
 border-radius:12px;padding:15px 26px;font-size:16px;font-weight:800;cursor:pointer;
 transition:transform .15s,box-shadow .15s,opacity .15s;box-shadow:0 8px 26px rgba(255,216,77,.22)}
button:hover{transform:translateY(-2px);box-shadow:0 14px 34px rgba(255,216,77,.3)}
button:active{transform:translateY(0) scale(.98)}
button:disabled{opacity:.45;cursor:wait;transform:none}
button.ghost{background:var(--panel2);color:#fff;box-shadow:none;padding:11px 18px;font-size:14px;
 border:1px solid var(--line)}
button.ghost:hover{border-color:var(--marker);color:var(--marker)}
.stats{display:flex;flex-wrap:wrap;gap:10px;margin-top:30px}
.stat{border:1px solid var(--line);background:rgba(27,32,56,.7);border-radius:12px;padding:10px 16px}
.stat b{font-family:Anton,sans-serif;font-weight:400;font-size:21px;color:var(--marker);display:block}
.stat small{color:var(--muted);font-weight:600}
/* phone playground */
.phoneWrap{display:flex;flex-direction:column;align-items:center;gap:16px}
.phone{position:relative;width:min(320px,84vw);aspect-ratio:9/16;border-radius:36px;
 border:3px solid #333B66;background:#000;overflow:hidden;container-type:inline-size;
 box-shadow:0 34px 80px rgba(0,0,0,.55),0 0 0 8px rgba(255,255,255,.03);
 transform:rotate(1.6deg);transition:transform .35s}
.phone:hover{transform:rotate(0) scale(1.015)}
.phone video{width:100%;height:100%;object-fit:cover;display:block}
.phone .notch{position:absolute;top:10px;left:50%;transform:translateX(-50%);
 width:34%;height:20px;background:#000;border-radius:12px;z-index:5}
.capOverlay{position:absolute;width:92%;text-align:center;transform:translate(-50%,-50%);
 line-height:1.3;user-select:none;padding:4px;z-index:4}
.capOverlay span{display:inline-block;margin:0 .1em;transition:transform .13s ease-out,color .13s,opacity .13s,filter .13s}
.playBtns{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;max-width:420px}
.playBtns button{background:var(--panel2);color:#fff;border:1px solid var(--line);
 box-shadow:none;padding:9px 17px;font-size:13.5px;border-radius:999px}
.playBtns button.sel{background:var(--marker);color:#14182B;border-color:var(--marker)}
.playHint{color:var(--muted);font-size:13px;font-weight:600;text-align:center}
/* sections */
section{padding:44px 0 6px}
h2{font-family:Anton,sans-serif;font-weight:400;font-size:clamp(30px,4vw,44px);
 text-transform:uppercase;margin:10px 0 10px;line-height:1.08}
h2 .mark{color:var(--marker)}
.sub{color:var(--muted);font-size:16.5px;line-height:1.55;max-width:640px;margin:0 0 26px}
.card{background:linear-gradient(165deg,var(--panel),var(--bg2));border:1px solid var(--line);
 border-radius:20px;padding:26px;margin-bottom:20px;box-shadow:0 20px 50px rgba(0,0,0,.28)}
/* type your own line */
.typeRow{display:flex;gap:12px;flex-wrap:wrap}
.typeRow input{flex:1;min-width:240px;background:var(--bg2);color:#fff;border:1px solid var(--line);
 border-radius:12px;padding:15px 18px;font-size:17px;font-family:Inter,sans-serif;outline:none;
 transition:border-color .15s}
.typeRow input:focus{border-color:var(--marker)}
#typeStage{margin-top:24px;min-height:150px;border-radius:16px;position:relative;overflow:hidden;
 background:radial-gradient(600px 240px at 50% 120%,rgba(255,216,77,.14),transparent 65%),#0A0D1C;
 border:1px dashed var(--line);display:flex;align-items:center;justify-content:center;padding:30px 22px}
#typeLine{font-family:Anton,sans-serif;text-transform:uppercase;text-align:center;
 font-size:clamp(30px,5.4vw,54px);line-height:1.25;max-width:900px}
#typeLine span{display:inline-block;margin:0 .14em;color:#5B6284;transition:all .16s ease-out}
#typeLine span.done{color:#fff}
#typeLine span.now{color:#14182B;background:var(--marker);border-radius:8px;padding:0 .14em;
 transform:scale(1.16) rotate(-1.5deg);box-shadow:0 10px 30px rgba(255,216,77,.35)}
.typeMeta{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px;color:var(--muted);
 font-size:13px;font-weight:600;align-items:center}
.typeMeta .chip{border:1px solid var(--line);border-radius:999px;padding:5px 12px}
/* before / after */
.baWrap{display:grid;grid-template-columns:1fr 1fr;gap:40px;align-items:center}
.ba{position:relative;width:min(330px,86vw);aspect-ratio:9/16;margin:0 auto;border-radius:28px;
 overflow:hidden;border:3px solid #333B66;background:#000;container-type:inline-size;
 box-shadow:0 30px 70px rgba(0,0,0,.5);touch-action:none;cursor:ew-resize;user-select:none}
.ba video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.ba .baCap{position:absolute;inset:0;clip-path:inset(0 0 0 50%)}
.ba .baLine{position:absolute;top:0;bottom:0;left:50%;width:3px;background:var(--marker);z-index:6;
 transform:translateX(-50%)}
.ba .baKnob{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);z-index:7;
 width:46px;height:46px;border-radius:50%;background:var(--marker);color:#14182B;
 display:flex;align-items:center;justify-content:center;font-weight:900;font-size:17px;
 box-shadow:0 10px 28px rgba(0,0,0,.45)}
.baTag{position:absolute;top:14px;z-index:6;font-size:11px;font-weight:900;letter-spacing:.12em;
 padding:5px 11px;border-radius:999px;background:rgba(10,13,28,.75);border:1px solid var(--line)}
.baTag.l{left:14px}.baTag.r{right:14px;color:var(--marker);border-color:rgba(255,216,77,.5)}
.featList{display:grid;gap:14px}
.feat{display:flex;gap:16px;background:rgba(27,32,56,.65);border:1px solid var(--line);
 border-radius:16px;padding:18px 20px;transition:transform .18s,border-color .18s}
.feat:hover{transform:translateX(5px);border-color:rgba(255,216,77,.55)}
.feat .ic{font-size:25px;line-height:1}
.feat b{display:block;font-size:16.5px;margin-bottom:3px}
.feat p{margin:0;color:var(--muted);line-height:1.5;font-size:14.5px}
/* studio */
.drop{border:2px dashed var(--line);border-radius:16px;padding:30px 22px;text-align:center;
 transition:border-color .18s,background .18s;cursor:pointer;background:rgba(14,17,32,.55)}
.drop:hover,.drop.over{border-color:var(--marker);background:rgba(255,216,77,.06)}
.drop .big{font-family:Anton,sans-serif;font-size:26px;text-transform:uppercase}
.drop p{color:var(--muted);margin:8px 0 0}
.drop input{display:none}
.fileName{color:var(--marker);font-weight:700;word-break:break-all}
label{display:block;font-weight:700;margin:16px 0 7px}
input[type=file]{width:100%;color:var(--muted)}
#status{color:var(--muted);min-height:24px;line-height:1.5}
#loading{display:none;margin-top:18px;background:#0A0D1C;border:1px solid var(--line);
 border-radius:16px;padding:20px 22px}
#loading.on{display:block}
#loading .loadHead{font-family:Anton,sans-serif;text-transform:uppercase;font-size:19px;
 color:var(--marker);margin-bottom:12px}
.loadLine{opacity:0;transform:translateY(8px);transition:all .35s;color:var(--muted);
 font-weight:600;padding:4px 0;font-size:15px}
.loadLine.in{opacity:1;transform:none}
.loadLine b{color:#fff}
.loadLine .w{color:#fff;font-family:Anton,sans-serif;text-transform:uppercase;
 font-size:18px;letter-spacing:.3px}
.loadLine .w.now{color:#14182B;background:var(--marker);border-radius:5px;padding:0 6px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.chips button{background:var(--panel2);color:#fff;border:1px solid var(--line);box-shadow:none;
 padding:8px 16px;font-size:13px;border-radius:999px}
.chips button.sel{background:var(--marker);color:#14182B;border-color:var(--marker)}
.styles{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:12px;
 max-height:450px;overflow:auto;padding:4px}
.style{border:2px solid var(--line);border-radius:14px;padding:22px 10px 15px;text-align:center;
 cursor:pointer;background:linear-gradient(160deg,#232A4D,#10142A);overflow:hidden;
 transition:transform .16s,border-color .16s}
.style:hover{transform:translateY(-4px) scale(1.02);border-color:rgba(255,216,77,.6)}
.style.sel{border-color:var(--marker);box-shadow:0 12px 30px rgba(255,216,77,.14)}
.style b{display:block;margin-top:13px;font-size:14px}
.style small{color:var(--muted)}
.demo{font-size:19px;line-height:1.3;display:inline-block;min-height:56px}
.demo .hl{display:inline-block;margin:0 .16em}
.controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:6px 26px}
.controls label{font-size:14px}
.controls input[type=range]{width:100%;accent-color:var(--marker)}
.controls .val{color:var(--marker);font-weight:800}
.toggles{display:flex;flex-wrap:wrap;gap:18px;margin:14px 0;align-items:center}
.toggles label{display:flex;gap:7px;align-items:center;margin:0;font-size:14px;cursor:pointer}
.toggles input[type=checkbox]{accent-color:var(--marker);width:17px;height:17px}
select,input[type=text]{background:var(--bg2);color:#fff;border:1px solid var(--line);
 border-radius:9px;padding:10px;font-family:Inter,sans-serif}
input[type=color]{width:46px;height:38px;border:1px solid var(--line);border-radius:9px;
 background:var(--bg2);padding:3px;cursor:pointer}
.swatches{display:flex;gap:7px;align-items:center}
.sw{width:26px;height:26px;border-radius:50%;border:2px solid rgba(255,255,255,.25);
 cursor:pointer;padding:0;box-shadow:none}
.sw:hover{transform:scale(1.18)}
#stage{position:relative;max-width:420px;margin:0 auto;background:#000;border-radius:18px;
 overflow:hidden;container-type:inline-size;border:2px solid #333B66}
#stage video{width:100%;display:block}
#overlay{cursor:grab;touch-action:none}
#overlay:active{cursor:grabbing}
#overlay .emph{font-weight:900}
#resizeHandle{position:absolute;right:-13px;bottom:-13px;width:26px;height:26px;border-radius:50%;
 background:var(--marker);color:#14182B;font-size:14px;font-weight:900;display:flex;
 align-items:center;justify-content:center;cursor:nwse-resize;z-index:8;touch-action:none;
 box-shadow:0 6px 18px rgba(0,0,0,.5)}
#safezones{position:absolute;inset:0;pointer-events:none;display:none;z-index:3}
#safezones.on{display:block}
.sz{position:absolute;background:rgba(230,43,43,.22);border:1px dashed rgba(255,90,90,.85);
 color:#ffd7d7;font-size:11px;font-weight:700;display:flex;align-items:center;
 justify-content:center;text-align:center}
#words{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0;max-height:190px;overflow:auto;padding:2px}
#words button{background:var(--panel2);color:#fff;border:1px solid var(--line);box-shadow:none;
 padding:7px 12px;font-size:14px;border-radius:999px;transition:all .13s}
#words button:hover{border-color:var(--marker)}
#words button.now{background:var(--marker);color:#14182B;border-color:var(--marker);
 transform:scale(1.13) rotate(-1deg);font-weight:800}
#words button.emph{box-shadow:inset 0 0 0 2px var(--marker)}
#editor{max-height:280px;overflow:auto}
#editor table{width:100%;border-collapse:collapse;font-size:14px}
#editor td,#editor th{padding:4px;text-align:left}
#editor input{background:var(--bg2);color:#fff;border:1px solid var(--line);border-radius:6px;padding:6px;width:100%}
#editor input.t{width:84px}#editor input.e{width:64px}
a.dl{color:var(--marker);font-weight:800}
small{color:var(--muted)}code{background:var(--bg2);padding:2px 6px;border-radius:5px}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:12px 0}
footer{border-top:1px solid var(--line);padding:34px 0 10px;color:var(--muted);
 display:flex;flex-wrap:wrap;gap:14px;justify-content:space-between;font-size:14px}
@keyframes kf-pop{0%{transform:scale(.45)}55%{transform:scale(1.28)}100%{transform:scale(1.1)}}
@keyframes kf-bounce{0%{transform:scale(.7) rotate(-5deg)}55%{transform:scale(1.3) rotate(3deg)}100%{transform:scale(1.12)}}
@keyframes kf-karaoke{0%{transform:scale(.7)}55%{transform:scale(1.34)}100%{transform:scale(1.16)}}
@keyframes kf-fade{0%{opacity:.15}100%{opacity:1}}
@keyframes kf-slide{0%{transform:translate(-26px,10px);opacity:0}100%{transform:none;opacity:1}}
@keyframes kf-stamp{0%{transform:scale(1.7) rotate(-5deg);opacity:.4}100%{transform:scale(1) rotate(-1deg);opacity:1}}
@keyframes kf-stomp{0%{transform:scale(2);opacity:.3}100%{transform:scale(1);opacity:1}}
@keyframes kf-neon{0%,100%{text-shadow:0 0 .09em currentColor,0 0 .24em #ff00e5}50%{text-shadow:0 0 .18em currentColor,0 0 .45em #ff00e5}}
@keyframes kf-glow{0%,100%{text-shadow:0 0 .12em #ffb703}50%{text-shadow:0 0 .32em #ffb703,0 0 .58em #ff8500}}
@keyframes kf-underline{0%{background-size:0 4px}100%{background-size:100% 4px}}
@keyframes kf-highlight{0%{background-size:0 100%}100%{background-size:100% 100%}}
@keyframes kf-wave{0%{transform:rotate(-7deg) scale(1.14)}55%{transform:rotate(7deg) scale(1.14)}100%{transform:rotate(0) scale(1.06)}}
@keyframes kf-comic{0%{transform:scale(.6) rotate(-6deg)}60%{transform:scale(1.3) rotate(4deg)}100%{transform:scale(1.14) rotate(-2deg)}}
@keyframes kf-type{0%,49%{opacity:1}50%,100%{opacity:0}}
@keyframes kf-blur{0%{filter:blur(5px)}100%{filter:blur(0)}}
@keyframes floaty{0%,100%{transform:translateY(0)}50%{transform:translateY(-9px)}}
.demo .hl{animation-duration:1.15s;animation-iteration-count:infinite;animation-direction:alternate}
.capOverlay .now{animation-duration:.45s;animation-iteration-count:1}
.anim-pop .hl,.capOverlay.anim-pop .now{animation-name:kf-pop}
.anim-bounce .hl,.capOverlay.anim-bounce .now{animation-name:kf-bounce}
.anim-karaoke .hl,.capOverlay.anim-karaoke .now{animation-name:kf-karaoke}
.anim-fade .hl,.capOverlay.anim-fade .now{animation-name:kf-fade}
.anim-boxed .hl,.capOverlay.anim-boxed .now{animation-name:kf-fade}
.anim-slide .hl,.capOverlay.anim-slide .now{animation-name:kf-slide}
.anim-stamp .hl,.capOverlay.anim-stamp .now{animation-name:kf-stamp}
.anim-stomp .hl,.capOverlay.anim-stomp .now{animation-name:kf-stomp}
.anim-neon .hl,.capOverlay.anim-neon .now{animation-name:kf-neon}
.anim-glow .hl,.capOverlay.anim-glow .now{animation-name:kf-glow}
.anim-wave .hl,.capOverlay.anim-wave .now{animation-name:kf-wave}
.anim-comic .hl,.capOverlay.anim-comic .now{animation-name:kf-comic}
.anim-blur .hl,.capOverlay.anim-blur .now{animation-name:kf-blur}
.anim-underline .hl,.capOverlay.anim-underline .now{animation-name:kf-underline;background-image:linear-gradient(currentColor,currentColor);background-repeat:no-repeat;background-position:0 100%}
.anim-highlight .hl,.capOverlay.anim-highlight .now{animation-name:kf-highlight;background-image:linear-gradient(var(--hl,#ffe500),var(--hl,#ffe500));background-repeat:no-repeat;color:#111;padding:0 5px;border-radius:4px}
.anim-typewriter .hl::after,.capOverlay.anim-typewriter .now::after{content:"_";animation:kf-type .7s steps(1) infinite}
.anim-keyword .hl,.capOverlay.anim-keyword .now{animation-name:kf-pop}
.style:hover .demo .hl{animation-duration:.55s}
@media(max-width:900px){.hero{grid-template-columns:1fr;padding-top:36px}
 .baWrap{grid-template-columns:1fr}.navlinks{display:none}h1{font-size:46px}}

/* ===== v3: smooth captions, no jitter =====
   Root cause of the old vibration: caption HTML was rebuilt every
   animation frame, restarting pop animations ~60x/sec, and voice-react
   changed font-size (layout reflow shoved neighbouring words around).
   Now spans are persistent, state changes only, transform/opacity only. */
.capOverlay{line-height:1.22;will-change:transform;contain:layout style}
.capOverlay>div{white-space:nowrap}
.capOverlay span{display:inline-block;margin:0 .13em;padding:0 .06em;
 transform-origin:50% 78%;will-change:transform;
 transition:transform .17s cubic-bezier(.22,1,.36,1),color .17s ease-out,
  opacity .17s ease-out,filter .17s ease-out,background-size .2s ease-out}
#typeLine span{display:inline-block;margin:0 .16em;padding:0 .1em;border-radius:8px;
 color:#5B6284;transform-origin:50% 78%;will-change:transform;
 transition:transform .18s cubic-bezier(.22,1,.36,1),color .18s,background-color .18s}
#typeLine span.done{color:#fff;background:transparent}
#typeLine span.now{color:#14182B;background:var(--marker);box-shadow:none}
#words button.now{transform:scale(1.05)}
/* gentler keyframes: paid-tool range, 106-112% overshoot, no rotation wobble */
@keyframes kf-pop{0%{transform:scale(.94)}60%{transform:scale(1.07)}100%{transform:scale(1.03)}}
@keyframes kf-bounce{0%{transform:scale(.94)}60%{transform:scale(1.1)}100%{transform:scale(1.04)}}
@keyframes kf-karaoke{0%{transform:scale(.96)}60%{transform:scale(1.07)}100%{transform:scale(1.03)}}
@keyframes kf-slide{0%{transform:translateY(8px);opacity:0}100%{transform:none;opacity:1}}
@keyframes kf-stamp{0%{transform:scale(1.22);opacity:.5}100%{transform:scale(1);opacity:1}}
@keyframes kf-stomp{0%{transform:scale(1.3);opacity:.4}100%{transform:scale(1);opacity:1}}
@keyframes kf-neon{0%{text-shadow:0 0 .09em currentColor}100%{text-shadow:0 0 .2em currentColor,0 0 .32em #ff00e5}}
@keyframes kf-glow{0%{text-shadow:0 0 .12em #ffb703}100%{text-shadow:0 0 .26em #ffb703}}
@keyframes kf-wave{0%{transform:rotate(-2deg) scale(1.04)}60%{transform:rotate(2deg) scale(1.04)}100%{transform:rotate(0) scale(1.02)}}
@keyframes kf-comic{0%{transform:scale(.92)}60%{transform:scale(1.1)}100%{transform:scale(1.04)}}
/* style-card demos animate only on hover/selection, not all at once */
.demo .hl{animation:none}
.style:hover .demo .hl,.style.sel .demo .hl{animation-duration:1.5s;
 animation-iteration-count:infinite;animation-direction:alternate;
 animation-timing-function:ease-in-out}
.capOverlay .now{animation-duration:.3s;animation-timing-function:cubic-bezier(.22,1,.36,1)}
/* ===== v3: professional, not AI-slop ===== */
body{background:#101426}
nav{background:rgba(16,20,38,.94)}
main{max-width:1140px}
section{padding:72px 0 8px}
.hero{padding:72px 0 40px;gap:56px}
.kicker{color:var(--muted);letter-spacing:.12em}
.kicker::before{background:var(--marker);width:20px;height:2px}
h1{font-family:Inter,sans-serif;font-weight:800;letter-spacing:-.025em;
 text-transform:none;font-size:clamp(40px,5.6vw,62px);line-height:1.06}
h1 .mark{background:none;color:var(--marker);padding:0}
h1 .tax::after{height:.07em;transform:none}
h2{font-family:Inter,sans-serif;font-weight:800;letter-spacing:-.02em;
 text-transform:none;font-size:clamp(28px,3.6vw,40px)}
.lede{font-size:18px}
button{border-radius:10px;box-shadow:none;padding:14px 24px}
button:hover{transform:none;box-shadow:none;filter:brightness(1.06)}
button:active{transform:scale(.99)}
.stats{gap:0;border-top:1px solid var(--line);padding-top:20px}
.stat{border:0;background:none;border-radius:0;padding:0 28px 0 0}
.stat b{font-family:Inter,sans-serif;font-weight:800;color:#fff;font-size:22px}
.phone{transform:none;border:1px solid #2C3358;border-radius:28px;
 box-shadow:0 24px 60px rgba(0,0,0,.45)}
.phone:hover{transform:none}
.card{background:#161B31;border:1px solid var(--line);border-radius:16px;
 box-shadow:none;padding:28px}
#typeStage{background:#0B0F1F;border:1px solid var(--line)}
.ba{border:1px solid #2C3358;box-shadow:0 24px 60px rgba(0,0,0,.45)}
.feat{background:#161B31;transition:border-color .18s}
.feat:hover{transform:none;border-color:#3A4270}
.feat .ic{font-family:Inter,sans-serif;font-weight:800;color:var(--marker);
 font-size:14px;border:1px solid var(--line);border-radius:8px;
 width:34px;height:34px;display:flex;align-items:center;justify-content:center;flex:none}
.style{background:#12172B;transition:border-color .16s}
.style:hover{transform:none;border-color:#3A4270}
.style.sel{box-shadow:none}
.drop{background:#101426}
.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:8px}
.step{border:1px solid var(--line);border-radius:16px;padding:24px;background:#161B31}
.step .n{font-weight:800;color:var(--marker);font-size:13px;letter-spacing:.1em}
.step b{display:block;font-size:17px;margin:10px 0 6px}
.step p{margin:0;color:var(--muted);line-height:1.55;font-size:14.5px}
.tableWrap{overflow-x:auto}table.compare{width:100%;min-width:640px;border-collapse:collapse;font-size:15px}
table.compare th,table.compare td{padding:14px 16px;text-align:left;
 border-bottom:1px solid var(--line)}
table.compare th{color:var(--muted);font-size:13px;letter-spacing:.06em;text-transform:uppercase}
table.compare td:first-child{color:var(--muted);font-weight:600}
table.compare .us{color:var(--marker);font-weight:800}
.faq details{border-bottom:1px solid var(--line);padding:4px 0}
.faq summary{cursor:pointer;font-weight:700;padding:16px 0;font-size:16px;list-style:none}
.faq summary::-webkit-details-marker{display:none}
.faq summary::after{content:"+";float:right;color:var(--marker);font-weight:800}
.faq details[open] summary::after{content:"–"}
.faq p{color:var(--muted);line-height:1.6;margin:0 0 18px;max-width:760px}
.finalCta{text-align:left;border:1px solid var(--line);border-radius:16px;
 padding:40px;background:#161B31;margin-top:16px}
footer{padding:40px 0 16px;font-size:13.5px}
.fontRow{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:6px 0 2px}
#fontPreview{font-size:24px;line-height:1.2}
@media(max-width:900px){.steps{grid-template-columns:1fr}section{padding:48px 0 8px}
 .hero{padding-top:40px}}
/* ===== v4: bug fixes + porcelain professional theme =====
   Line bar: overlay shrink-wraps its text (was width:92% + boxed
   background, leaving a thin mint bar when text cleared at the end).
   Spacing: flex gap guarantees word separation around highlights.
   Highlight: instant background + dark text in the same frame; no
   colour transition, so no black flash before the gold arrives. */
.capOverlay{width:max-content;max-width:92%}
.capOverlay>div{display:flex;justify-content:center;align-items:baseline;
 gap:.24em;white-space:nowrap}
.capOverlay span{margin:0;padding:0 .04em;flex:none}
.capOverlay span i{font-style:normal;font-size:.68em;vertical-align:.08em}
.capOverlay span{
 transition:transform .17s cubic-bezier(.22,1,.36,1),opacity .17s ease-out,
  filter .17s ease-out}
.anim-highlight .hl,.capOverlay.anim-highlight .now{animation:none;
 background-image:none;background-color:var(--hl,#ffe500);color:#111;
 padding:0 .18em;border-radius:.14em}
.capOverlay.anim-highlight span{border-radius:.14em;padding:0 .18em}
.anim-underline .hl,.capOverlay.anim-underline .now{transition:none}
:root{--bg:#FAFAF7;--bg2:#F1F2F6;--panel:#FFFFFF;--panel2:#FFFFFF;
 --line:#E3E5ED;--text:#14182B;--muted:#5A6178;--marker:#FFD84D;
 --red:#D92323;--cyan:#0E7EA8}
body{background:#FAFAF7;color:var(--text)}
nav{background:rgba(250,250,247,.94)}
.logo{color:var(--text)}
.navlinks a:hover{color:var(--text)}
.pill{color:#7A5C00;background:rgba(255,216,77,.25);border-color:#EBD98A}
h1 .mark{background:linear-gradient(transparent 55%,rgba(255,216,77,.9) 55%,rgba(255,216,77,.9) 94%,transparent 94%);
 color:var(--text);padding:0 .06em}
h2 .mark{background:linear-gradient(transparent 58%,rgba(255,216,77,.85) 58%,rgba(255,216,77,.85) 94%,transparent 94%);
 color:var(--text);padding:0 .05em}
.lede b{color:var(--text)}
button{background:var(--marker);color:#14182B}
button.ghost{background:#fff;color:var(--text);border:1px solid var(--line)}
button.ghost:hover{border-color:#14182B;color:var(--text)}
.stat b{color:var(--text)}
.phone,.ba{border:1px solid #D8DBE6;box-shadow:0 24px 55px rgba(20,24,43,.16)}
.playBtns button{background:#fff;color:var(--text);border:1px solid var(--line)}
.playBtns button.sel{background:#14182B;color:#fff;border-color:#14182B}
.card{background:#fff;border:1px solid var(--line);box-shadow:0 10px 34px rgba(20,24,43,.06)}
.typeRow input{background:#fff;color:var(--text);border:1px solid var(--line)}
.typeRow input:focus{border-color:#14182B}
#typeStage{background:#14182B;border:1px solid #14182B}
.feat,.step,.finalCta{background:#fff}
.feat:hover{border-color:#C9CDDC}
.feat .ic{color:#7A5C00;background:rgba(255,216,77,.22)}
.step .n{color:#7A5C00}
.drop{background:#FBFBF9}
.drop:hover,.drop.over{border-color:#14182B;background:rgba(255,216,77,.12)}
.fileName{color:#7A5C00}
.chips button{background:#fff;color:var(--text);border:1px solid var(--line)}
.chips button.sel{background:#14182B;color:#fff;border-color:#14182B}
.style{background:#fff;border:1px solid var(--line)}
.style:hover{border-color:#C9CDDC}
.style.sel{border-color:#14182B;box-shadow:0 0 0 2px var(--marker)}
.demo{display:block;background:#14182B;border-radius:10px;padding:16px 8px;color:#fff}
.controls .val{color:#7A5C00}
select,input[type=text]{background:#fff;color:var(--text);border:1px solid var(--line)}
input[type=color]{background:#fff;border:1px solid var(--line)}
.sw{border-color:rgba(20,24,43,.25)}
#stage{border:1px solid #D8DBE6}
#words button{background:#fff;color:var(--text);border:1px solid var(--line)}
#words button:hover{border-color:#14182B}
#words button.now{background:var(--marker);color:#14182B;border-color:var(--marker)}
#editor input{background:#fff;color:var(--text);border:1px solid var(--line)}
a.dl{color:#0E5F82}
code{background:var(--bg2);color:var(--text)}
table.compare .us{color:var(--text);background:rgba(255,216,77,.28)}
.faq summary::after{color:#7A5C00}
.baTag{color:#fff}
#loading{background:#14182B;border-color:#14182B}
#loading .loadHead{color:var(--marker)}
.loadLine{color:#A7AECB}.loadLine b{color:#fff}
@media(max-width:640px){.stat{padding:0 16px 0 0}.stat small{font-size:12px}}
/* ===== v5: professional phone, logo, one-click presets ===== */
.logo{display:inline-flex;align-items:center;line-height:0}
.logo img{display:block;height:34px;width:auto;max-width:none;flex:none}
.phone{border:11px solid #171A21;border-radius:44px;background:#000;
 box-shadow:0 18px 42px rgba(20,24,43,.18),0 3px 10px rgba(20,24,43,.12);
 outline:1px solid #D8DBE6}
.phone:hover{transform:none}
.phone .notch{top:9px;width:27%;height:19px;background:#171A21;border-radius:999px}
.ba{border:9px solid #171A21;border-radius:38px;
 box-shadow:0 16px 38px rgba(20,24,43,.16),0 3px 10px rgba(20,24,43,.10);
 outline:1px solid #D8DBE6}
.presetBar{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin:8px 0 4px}
.presetCard{text-align:left;background:#fff;color:var(--text);border:1px solid var(--line);
 border-radius:14px;padding:10px;cursor:pointer;box-shadow:none;font-weight:600}
.presetCard:hover{border-color:#B9BECD;filter:none}
.presetCard.sel{border-color:#14182B;box-shadow:0 0 0 2px var(--marker)}
.presetCard .mini{display:block;background:#14182B;border-radius:9px;padding:14px 8px;
 text-align:center;color:#fff;font-size:15px;line-height:1.35;min-height:52px}
.presetCard .mini .hl{border-radius:4px;padding:0 4px}
.presetCard b{display:block;margin-top:9px;font-size:14.5px}
.presetCard small{display:block;color:var(--muted);font-weight:500;margin-top:2px;line-height:1.4}
/* ===== v5.1: marker block to paid standard + overflow-proof captions =====
   Generous reserved padding on every word (no layout jump when the
   marker moves), rounded block aligned to the line, dark crisp text
   with NO outline stroke inside the marker, smooth grow. */
.capOverlay .emph{font-weight:900}
#typeLine{max-width:100%;overflow-wrap:anywhere}
#typeLine span{max-width:100%}
.capOverlay.anim-highlight>div{gap:.06em}
.capOverlay.anim-highlight span{padding:.09em .16em;border-radius:.2em;
 line-height:1.18}
.capOverlay.anim-highlight .now{text-shadow:none;color:#111;padding:.09em .16em;
 animation:kf-marker .24s cubic-bezier(.22,1,.36,1)}
@keyframes kf-marker{0%{transform:scale(.94)}60%{transform:scale(1.05)}
 100%{transform:scale(1.02)}}
.anim-highlight .hl{text-shadow:none;padding:.09em .16em;border-radius:.2em}
/* ===== v5.2: no whole-sentence flash when a caption page appears =====
   Root cause (Obzy, 23 Dec): a new page built its spans at the default
   opacity 1, auto-fit then forced style/layout (establishing opacity 1
   as the before-change style), and only afterwards did the state loop
   set upcoming words to opacity 0 -- so the opacity transition faded
   the ENTIRE sentence out over 170ms. Split second, whole sentence.
   Fixes: spans are built detached with their final state, measured
   while the overlay is visibility:hidden, and revealed atomically;
   opacity is no longer transitioned at all (hiding is instant, the
   pop keyframes still animate entrances); style switches clear the
   overlay so an old sentence can never paint under a new style. */
.capOverlay span{transition:transform .17s cubic-bezier(.22,1,.36,1),
 filter .17s ease-out}
.capOverlay.capBuild span{transition:none!important;animation:none!important}
</style></head><body>
<nav><div class="navin">
 <a class="logo" href="#top" aria-label="Unmarked home"><img src="/logo.svg" alt="Unmarked" height="34"></a>
 <div class="navlinks">
  <a href="#playground">Playground</a><a href="#typeit">Type a line</a>
  <a href="#compare">Before / after</a><a href="#studio">Studio</a>
  <a href="#compare-table">Compare</a><a href="#faq">FAQ</a>
 </div>
 <span class="pill">Free · Open source</span>
</div></nav>
<main id="top">

<header class="hero" id="playground">
 <div>
  <span class="kicker">The film subtitle studio</span>
  <h1>Captions that <span class="mark">react</span> to your voice. No <span class="tax">tax</span>.</h1>
  <p class="lede">Shout and the words <b>grow</b>. Whisper and they shrink. Pause, and the
  silence gets space. <b id="styleCount"></b> — no credits, no watermark,
  everything runs on your machine.</p>
  <div class="cta">
   <button onclick="document.getElementById('studio').scrollIntoView({behavior:'smooth'})">Caption my video</button>
   <button class="ghost" onclick="document.getElementById('typeit').scrollIntoView({behavior:'smooth'})">Try it — no upload</button>
  </div>
  <div class="stats">
   <div class="stat"><b class="styleNum">55</b><small>styles, all free</small></div>
   <div class="stat"><b>0</b><small>credits, ever</small></div>
   <div class="stat"><b>0</b><small>watermarks</small></div>
   <div class="stat"><b>100%</b><small>on your machine</small></div>
  </div>
 </div>
 <div class="phoneWrap">
  <div class="phone">
   <div class="notch"></div>
   <video id="demoVideo" src="/files/sample.mp4" autoplay muted loop playsinline></video>
   <div class="capOverlay" id="demoOverlay"></div>
  </div>
  <div class="playBtns" id="playBtns"></div>
  <div class="playHint">Live playground — tap a style, captions restyle instantly</div>
 </div>
</header>

<section id="typeit">
 <span class="kicker">No upload needed</span>
 <h2>Type a line. <span class="mark">Watch it speak.</span></h2>
 <p class="sub">Shout in CAPS, whisper in lowercase, add a pause with dots…
 the marker follows every word, exactly like it will on your video.</p>
 <div class="card">
  <div class="typeRow">
   <input id="typeInput" type="text" maxlength="140"
    value="this is FREE... and nobody can watermark it">
   <button id="typePlay">▶ Play it</button>
  </div>
  <div id="typeStage"><div id="typeLine"></div></div>
  <div class="typeMeta">
   <span class="chip">CAPS = shout, word grows</span>
   <span class="chip">lowercase = whisper, word shrinks</span>
   <span class="chip">... = pause, space opens up</span>
   <span class="chip">! = punch</span>
  </div>
 </div>
</section>

<section id="compare">
 <span class="kicker">Before / after</span>
 <h2>Drag it. <span class="mark">Feel the difference.</span></h2>
 <p class="sub">Same clip, same second. Left is what you filmed.
 Right is what people actually stop scrolling for.</p>
 <div class="baWrap">
  <div class="ba" id="ba">
   <video id="baVideo" src="/files/sample.mp4" autoplay muted loop playsinline></video>
   <div class="baCap"><div class="capOverlay" id="baOverlay"></div></div>
   <span class="baTag l">BEFORE</span><span class="baTag r">UNMARKED</span>
   <div class="baLine" id="baLine"></div><div class="baKnob">⇔</div>
  </div>
  <div class="featList">
   <div class="feat"><div class="ic">01</div><div><b>Words react to voice</b>
    <p>Our signature. Loud words grow, whispers shrink, pauses leave space —
    measured from your clip's own audio, baked into the export.</p></div></div>
   <div class="feat"><div class="ic">02</div><div><b>Drag it on the video</b>
    <p>Move captions anywhere, pull the corner to resize, recolour the
    highlight with one tap. Safe zones show where platform buttons sit.</p></div></div>
   <div class="feat"><div class="ic">03</div><div><b>Clickable transcript</b>
    <p>Every word is a button. Click to jump there; the spoken word lights
    up in marker yellow as it plays. Fix text and timing inline.</p></div></div>
   <div class="feat"><div class="ic">04</div><div><b>Nothing locked</b>
    <p>All <span class="styleNum">55</span> styles, 12 bundled fonts, presets, custom fonts, MP4 + SRT + VTT + animated
    ASS export. The paid tools meter these. We don't.</p></div></div>
  </div>
 </div>
</section>

<section id="studio">
 <span class="kicker">The studio</span>
 <h2>Your video. <span class="mark">Your machine.</span></h2>
 <p class="sub">Drop a clip in. Transcription, styling and export all happen
 locally — your footage never leaves this computer.</p>

 <div class="card">
  <div class="drop" id="drop">
   <div class="big">Drop your video here</div>
   <p>or click to choose · MP4, MOV, WebM, MKV · up to 500 MB</p>
   <p class="fileName" id="fileName"></p>
   <input id="video" type="file" accept="video/*">
  </div>
  <label>Optional: SRT file (skip transcription)</label>
  <input id="srt" type="file" accept=".srt">
  <p><button id="go">Caption it</button></p>
  <p id="status"></p>
  <div id="loading"><div class="loadHead">Rolling…</div><div id="loadLines"></div></div>
  <div id="engineBanner" hidden style="border:1px solid var(--line);border-radius:14px;padding:16px;margin-top:12px">
   <b>Automatic transcription isn't installed yet</b>
   <p><small>One click installs it free on this computer (a few minutes, no restart needed).
   Or just import an SRT above. Everything stays on this computer.</small></p>
   <p><button id="engineInstall" class="ghost">Install transcription engine</button>
   <span id="engineState"></span></p>
   <div id="engineBarWrap" hidden style="height:8px;background:var(--bg2);border-radius:99px;overflow:hidden">
    <div id="engineBar" style="height:100%;width:30%;background:var(--marker);border-radius:99px;transition:width .6s"></div></div>
   <pre id="engineLog" hidden style="max-height:160px;overflow:auto;background:var(--bg2);border-radius:8px;padding:10px;font-size:12px;white-space:pre-wrap"></pre>
  </div>
  <p id="engineOk" hidden><small>✓ Automatic transcription ready — everything stays on this computer.</small></p>
 </div>

 <div class="card" id="previewCard" hidden>
  <label>One-click looks — tap one, done. No manual editing needed.</label>
  <div class="presetBar" id="presetBar"></div>
  <p><small id="presetStatus">Presets set style, font, layout, emoji, emphasis and voice-react together. Fine-tune below only if you want.</small></p>
  <label>Or pick a style — every one is free, forever</label>
  <div class="chips" id="groups"></div>
  <div class="styles" id="styles"></div>
  <label>Font — 12 bundled, all free (paid tools charge for custom fonts)</label>
  <div class="fontRow">
   <select id="fontFamily"><option value="">Style default font</option></select>
   <span id="fontPreview">No more watermark tax</span>
  </div>

  <label>Tune it</label>
  <div class="controls">
   <div><label>Words per line <span class="val" id="wplVal"></span></label>
    <input type="range" id="wpl" min="1" max="6" step="1"></div>
   <div><label>Lines per page <span class="val" id="lppVal"></span></label>
    <input type="range" id="lpp" min="1" max="3" step="1"></div>
   <div><label>Caption size <span class="val" id="sizeVal"></span></label>
    <input type="range" id="sizeScale" min="50" max="170" step="5"></div>
   <div><label>Vertical position <span class="val" id="posYVal"></span> (or drag captions)</label>
    <input type="range" id="posY" min="8" max="94" step="1"></div>
  </div>
  <div class="toggles">
   <label><input type="checkbox" id="voiceReact"> Words react to voice</label>
   <label><input type="checkbox" id="emphasis"> Keyword emphasis (local)</label>
   <label><input type="checkbox" id="emoji"> Auto-emoji (local)</label>
   <label><input type="checkbox" id="breakPunct"> Break on punctuation</label>
   <label><input type="checkbox" id="safeToggle"> Safe zones</label>
   <select id="safePlatform">
    <option value="reels">Reels</option><option value="shorts">Shorts</option>
    <option value="tiktok">TikTok</option>
   </select>
  </div>
  <div class="row">
   <b style="font-size:14px">Highlight colour</b>
   <div class="swatches" id="swatches"></div>
   <input type="color" id="accentPick" value="#FFD84D" title="Custom highlight colour">
   <button class="ghost" id="accentReset">Style default</button>
  </div>
  <div class="row">
   <input type="text" id="presetName" placeholder="Preset name (e.g. My brand)">
   <button class="ghost" id="presetSave">Save preset — free</button>
   <select id="presetList"></select>
   <button class="ghost" id="presetApply">Apply</button>
   <button class="ghost" id="presetDelete">Delete</button>
   <button class="ghost" id="presetExport">Export presets JSON</button>
   <label style="margin:0;font-size:14px">Import <input type="file" id="presetImport" accept=".json" style="width:auto"></label>
  </div>
  <div class="row">
   <label style="margin:0;font-size:14px">Custom font (.ttf/.otf, free)
    <input type="file" id="fontFile" accept=".ttf,.otf" style="width:auto"></label>
   <span id="fontStatus"><small>Anton for captions, Inter for the studio. Bring your own font free.</small></span>
  </div>

  <label>Preview — drag captions to move, pull the yellow corner to resize</label>
  <div id="stage"><video id="player" controls playsinline></video>
   <div id="safezones"></div>
   <div class="capOverlay" id="overlay"></div></div>

  <label>Interactive transcript — click a word to jump there</label>
  <div id="words"></div>
  <label>Edit text, timing, emphasis (★) and emoji (type <code>none</code> to suppress)</label>
  <div id="editor"></div>
  <p><button id="addWord" class="ghost">+ Add word</button> <button id="saveWords" class="ghost">Save edits</button> <span id="saveStatus"></span> <small>Edits auto-save and preview instantly — type extra words into any row and they split into timed words.</small></p>
  <p><label style="display:inline">Export quality
     <select id="exportQuality">
      <option value="high" selected>High (recommended)</option>
      <option value="balanced">Balanced</option>
      <option value="small">Small file</option>
     </select></label>
     <button id="export">Export burned-in MP4</button>
     <button id="srtDl" class="ghost">SRT</button>
     <button id="vttDl" class="ghost">VTT</button>
     <button id="assDl" class="ghost">ASS (animated style)</button></p>
  <p id="result"></p>
 </div>
</section>

<section id="how">
 <span class="kicker">How it works</span>
 <h2>Three steps. <span class="mark">No account.</span></h2>
 <div class="steps">
  <div class="step"><span class="n">STEP 1</span><b>Drop your video in</b>
   <p>MP4, MOV, WebM or MKV. Transcription runs locally with Whisper — your footage never leaves this computer.</p></div>
  <div class="step"><span class="n">STEP 2</span><b>Pick a style, drag it into place</b>
   <p><span class="styleNum">55</span> animated styles, 12 fonts, safe zones for Reels, Shorts and TikTok. Click any word in the transcript to jump there.</p></div>
  <div class="step"><span class="n">STEP 3</span><b>Export, unmarked</b>
   <p>Burned-in MP4 plus SRT, VTT and animated ASS. No watermark, no credits, no export paywall — ever.</p></div>
 </div>
</section>

<section id="compare-table">
 <span class="kicker">The honest comparison</span>
 <h2>What the others charge for. <span class="mark">What we don't.</span></h2>
 <p class="sub">Prices checked December 2026; plans change, so verify before you quote us.
 The pattern doesn't change: the free tier is a demo with a watermark.</p>
 <div class="card tableWrap" style="padding:8px 20px">
 <table class="compare">
  <tr><th></th><th>Unmarked</th><th>Submagic</th><th>OpusClip</th><th>Captions</th></tr>
  <tr><td>Price</td><td class="us">$0, forever</td><td>$19/mo</td><td>$15/mo</td><td>$29.99/mo Max</td></tr>
  <tr><td>Watermark on free</td><td class="us">Never</td><td>Metered credits</td><td>Yes</td><td>Yes</td></tr>
  <tr><td>Caption styles</td><td class="us"><span class="styleNum">55</span>, all unlocked</td><td>35+, gated</td><td>20+, gated</td><td>100+, 1 free</td></tr>
  <tr><td>Custom fonts</td><td class="us">Free</td><td>Paid</td><td>Paid</td><td>Paid</td></tr>
  <tr><td>Words react to voice</td><td class="us">Yes — signature</td><td>No</td><td>No</td><td>No</td></tr>
  <tr><td>Runs on your machine</td><td class="us">Yes, open source</td><td>No, cloud</td><td>No, cloud</td><td>No, cloud</td></tr>
 </table>
 </div>
</section>

<section id="faq" class="faq">
 <span class="kicker">FAQ</span>
 <h2>Straight answers.</h2>
 <details><summary>Is it really free? What's the catch?</summary>
  <p>Yes. Unmarked is open source (MIT) and runs on your own computer, so there is no server bill to pass on to you. No credits, no watermark, no export paywall. If a hosted version ever exists, the download stays free.</p></details>
 <details><summary>Do I need an account or login?</summary>
  <p>No. There is nothing to log into — the tool runs locally. Your videos, transcripts and presets stay on your machine.</p></details>
 <details><summary>How does transcription work offline?</summary>
  <p>One click installs the Whisper transcription engine on your computer. After that, speech-to-text with word-level timing happens locally. Prefer your own subtitles? Import an SRT instead.</p></details>
 <details><summary>What does "words react to voice" mean?</summary>
  <p>Unmarked measures the loudness of every word in your clip. Loud words render bigger, whispers smaller, and real pauses leave visible space — in the preview and in the exported video. It is toggleable per export.</p></details>
 <details><summary>Which platforms are the captions sized for?</summary>
  <p>Vertical video first: Reels, Shorts and TikTok, with safe-zone overlays showing where each platform's buttons sit. Horizontal video works too — captions are positioned by percentage, not pixels.</p></details>
 <details><summary>Can I use my own font?</summary>
  <p>Yes, free — upload any .ttf or .otf. Twelve professional caption fonts are bundled (Montserrat, Poppins, Anton, Bebas Neue and more), all under free licences (SIL OFL; Luckiest Guy under Apache 2.0).</p></details>
</section>

<section>
 <div class="finalCta">
  <h2 style="margin-top:0">Captions without the tax.</h2>
  <p class="sub" style="margin-bottom:20px">Free and open source. No credits, no watermark, runs on your machine.</p>
  <button onclick="document.getElementById('studio').scrollIntoView({behavior:'smooth'})">Caption my video</button>
 </div>
</section>

<footer>
 <span style="display:inline-flex;align-items:center;gap:10px"><img src="/logo.svg" alt="Unmarked" height="26" style="display:block;width:auto;max-width:none;flex:none"> Captions without the tax.</span>
 <span>Free &amp; open source (MIT) · No credits · No watermark · Runs on your machine</span>
 <span>Unmarked v__VERSION__ · __BUILD_DATE__</span>
</footer>
</main>
"""

PAGE_JS = r"""<script>
const $=id=>document.getElementById(id);
const STYLES=__STYLES_JSON__, POWER=new Set(__POWER_JSON__), EMOJI=__EMOJI_JSON__;
const BUNDLED_FONTS=__FONTS_JSON__;
const STOP=new Set('the a an and or but of at by for with is are was were be have has do does will would can could i you he she it we they this that my your his her its our their me him us them what when where why how all any no not only so than too very just'.split(' '));
let job=null,words=[],pages=[];
let settings={style:'viralyellow',words_per_line:3,lines_per_page:2,pos_x:50,pos_y:78,
 size_scale:100,emphasis:true,emoji:true,break_punct:true,voice_react:true,
 accent:'',custom_font:'',font_family:'',export_quality:'high'};
$('styleCount').textContent=Object.keys(STYLES).length+' animated styles, all unlocked.';
document.querySelectorAll('.styleNum').forEach(e=>e.textContent=Object.keys(STYLES).length);
function escHtml(s){return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');}
function core(w){return w.text.replace(/[^A-Za-z0-9$%]/g,'').toLowerCase();}
function autoEmph(w){const c=core(w);if(!c)return false;
 if(/\d/.test(w.text)||w.text.includes('$')||w.text.includes('%'))return true;
 const letters=w.text.replace(/[^A-Za-z]/g,'');
 if(letters.length>=3&&letters===letters.toUpperCase())return true;
 if(/!$/.test(w.text.replace(/["')\]]+$/,'')))return true;
 return POWER.has(c);}
function emphFlags(page){if(!settings.emphasis)return page.map(w=>w.emph===true); /* manual star wins */
 const flags=page.map(w=>typeof w.emph==='boolean'?w.emph:autoEmph(w));
 let seen=false;flags.forEach((f,i)=>{if(f&&typeof page[i].emph!=='boolean'){
  if(seen)flags[i]=false;seen=true;}});
 return flags;}
function emojiFor(w){if(w.emoji&&w.emoji.trim())return w.emoji.trim().toLowerCase()==='none'?'':w.emoji.trim(); /* manual wins */
 if(!settings.emoji)return '';
 const c=core(w);
 for(const cand of [c,c.replace(/s$/,''),c.replace(/es$/,'')])if(EMOJI[cand])return EMOJI[cand];
 return '';}
function chunkPages(ws,capOverride,gapSplit){const cap=capOverride||settings.words_per_line*settings.lines_per_page;
 const maxSpan=Math.min(4.0,Math.max(2.2,cap*0.55)),out=[];let cur=[];
 for(const w of ws){
  if(cur.length&&(cur.length>=cap||w.end-cur[0].start>maxSpan||w.start-cur[cur.length-1].end>(gapSplit||0.8))){out.push(cur);cur=[];}
  cur.push(w);
  if(settings.break_punct&&cur.length>=2&&/[.!?…]["')\]]*$/.test(w.text)){out.push(cur);cur=[];}}
 if(cur.length)out.push(cur);return out;}
function dispText(w,st){return st.case==='upper'?w.text.toUpperCase():
 st.case==='lower'?w.text.toLowerCase():w.text;}
function accentOf(st){return settings.accent||st.highlight;}
function kwIndex(page){let best=0,bl=-1;page.forEach((w,i)=>{
 const c=w.text.replace(/[^A-Za-z]/g,'').toLowerCase();
 if(!STOP.has(c)&&c.length>bl){best=i;bl=c.length;}});return best;}
function voiceScale(w){return (settings.voice_react&&typeof w.amp==='number')
 ?0.97+0.06*w.amp:1;} /* gentle glide, mirrors ASS export */
/* ---------- shared caption renderer (playground / BA / studio) ---------- */
function styleOverlay(el,stKey,posX,posY,sizeScale){
 const st=STYLES[stKey];
 el.className='capOverlay anim-'+st.anim+(el.id==='overlay'?'':'');
 el.style.setProperty('--hl',accentOf(st));
 el.style.left=posX+'%';el.style.top=posY+'%';
 el.style.fontFamily=(settings.custom_font||settings.font_family||st.font)+',Archivo,sans-serif';
 el._baseFs=st.size/1080*100*sizeScale/100;el.style.fontSize=el._baseFs+'cqw';el._pageKey=null;el._capKey=null;el._fitDirty=true;el._strokeU=(st.border===3?0:st.outline_eff*sizeScale/100);
 el.style.fontWeight=700; /* bundled files are already heavy; no faux-bold */
 el.style.fontStyle=st.italic===-1?'italic':'normal';
 el.style.letterSpacing=((st.spacing||0)/1080*100)+'cqw';
 el.style.color=st.primary;
 el._bg=st.border===3?st.outline_c:'transparent';
 /* v5.2: clear + hide until the next render builds the new style's
    page atomically -- an old sentence must never paint under a new
    style/reveal mode, not even for one frame. Callers that render
    synchronously (studio) see no blank; the phones rebuild next tick. */
 el.innerHTML='';el._spans=null;
 el.style.background='transparent';el.style.visibility='hidden';
 el.style.borderRadius=st.border===3?'10px':'0';
 el.style.textShadow=parityShadow(st,sizeScale);}
function parityShadow(st,sizeScale){
 /* v5.1: same outline_eff/shadow_eff as ASS export, converted from
    1080-wide PlayRes units to cqw (1cqw = 1% of stage width).
    16-direction ring = outline outside the glyph, like libass. */
 if(st.border===3)return 'none';
 const u=sizeScale/100/10.8; /* PlayRes unit -> cqw, scaled with size */
 const r=(st.outline_eff||0)*u,parts=[];
 if(r>0)for(let i=0;i<16;i++){const a=i*Math.PI/8;
  parts.push((Math.cos(a)*r).toFixed(3)+'cqw '+(Math.sin(a)*r).toFixed(3)+'cqw 0 '+st.outline_c);}
 const sh=(st.shadow_eff||0)*u;
 if(sh>0){const al=(1-(st.back_alpha||0)/255).toFixed(2);
  const n=parseInt((st.back||'#000000').slice(1),16);
  parts.push(sh.toFixed(3)+'cqw '+sh.toFixed(3)+'cqw 0 rgba('+(n>>16&255)+','+(n>>8&255)+','+(n&255)+','+al+')');}
 return parts.length?parts.join(','):'none';}
function fitCaption(el){
 /* Auto-fit: shrink font so the longest line (true content incl.
    outline ring + pop overshoot) fits 88% of the stage width, matching
    the ASS export auto-fit. Runs on page build and whenever style,
    size, fonts or stage width change -- never clips left/right. */
 if(!el._baseFs||!el.parentElement)return;
 const pw=el.parentElement.clientWidth;if(!pw)return;
 const avail=pw*0.88;
 for(let pass=0;pass<3;pass++){
  let widest=0;
  el.querySelectorAll(':scope>div').forEach(d=>{
   let total=0;const kids=[...d.children];
   kids.forEach(k=>total+=k.offsetWidth*1.12); /* pop/voice overshoot */
   total+=Math.max(0,kids.length-1)*parseFloat(getComputedStyle(d).columnGap||0);
   widest=Math.max(widest,total);});
  widest+=2*(el._strokeU||0)/1080*pw; /* outline ring both sides */
  const cur=parseFloat(el.style.fontSize)||el._baseFs;
  if(widest>avail&&cur>1.2){el.style.fontSize=(cur*avail/widest*0.99)+'cqw';continue;}
  if(widest<avail*0.82&&cur<el._baseFs*0.99){
   el.style.fontSize=Math.min(el._baseFs,cur*avail/Math.max(widest,1)*0.99)+'cqw';continue;}
  break;}
 el._fitDirty=false;}
function refitAll(){document.querySelectorAll('.capOverlay').forEach(el=>{
 el._capKey=null;el._pageKey=null;el._fitDirty=true;
 el.style.visibility='hidden';}); /* v5.2: no stale-fit frame */
 if(typeof renderOverlay==='function'&&words.length)renderOverlay();
 /* phones rebuild now, not next tick, so resize/font-load never
    leaves a blank or wrongly-fitted caption painted */
 try{const dv=$('demoVideo'),bv=$('baVideo'),dst=STYLES[settings.style];
  if(dv)renderCaptionInto($('demoOverlay'),DEMO_WORDS,dv.currentTime,settings.style,dst.wpl||3,0.15,true,dst.lpp||2);
  if(bv)renderCaptionInto($('baOverlay'),DEMO_WORDS,bv.currentTime,settings.style,dst.wpl||3,0.15,true,dst.lpp||2);
 }catch(e){}}
if(document.fonts&&document.fonts.ready)document.fonts.ready.then(refitAll);
window.addEventListener('resize',refitAll);
function renderCaptionInto(el,ws,t,stKey,wpl,gapSplit,noEmoji,lpp){
 /* Smooth renderer (v3): spans are built once per caption page and then
    only their class/transform/colour change when the active word moves.
    The old version rebuilt innerHTML every animation frame, restarting
    the pop animation ~60x/sec — that was the vibration. Voice-react is
    transform scale only, never font-size, so neighbours never reflow. */
 const st=STYLES[stKey],hl=accentOf(st);
 const pgs=chunkPages(ws,wpl*(lpp||2),gapSplit);
 let page=pgs.find(p=>t>=p[0].start-0.05&&t<=p[p.length-1].end+0.02);
 if(!page||t>page[page.length-1].end+0.02){
  /* v4 line-bar fix: an emptied boxed overlay kept its background +
     padding as a thin full-width bar at video end. Hide it entirely. */
  if(el._capKey!==''){el.innerHTML='';el._capKey='';el._pageKey=null;el._spans=null;
   el.style.background='transparent';el.style.visibility='hidden';}return;}
 const active=page.findIndex(w=>t>=w.start&&t<w.end);
 const pageKey=[stKey,page[0].start,page.length,wpl,lpp||2,hl,settings.voice_react,
  settings.emphasis,settings.emoji,settings.custom_font,settings.font_family,
  page.map(w=>w.text+(w.emph?'*':'')+(w.emoji||'')).join(' ')].join('|');
 const stateKey=pageKey+'#'+active;
 if(el._capKey===stateKey&&el._spans)return; /* nothing changed this frame */
 const flags=emphFlags(page);
 const perWord=['karaoke','pop','bounce','neon','underline','highlight','typewriter','blur','wave','comic','glow'].includes(st.anim);
 /* v5.2 atomic state: every word's final class/colour/opacity/transform
    is decided BEFORE any span touches the live DOM, so no frame can
    paint a word in the wrong state (the whole-sentence flash). */
 function applyState(span,w,j){
  const now=j===active,done=active===-1?t>=w.end:j<active;
  span.className=(now?'now':done?'done':'')+(flags[j]?' emph':'');
  const vs=voiceScale(w);
  let scale=vs*(now?1.03:flags[j]?1.03:1); /* emph: size only, no colour */
  let tf='scale('+scale.toFixed(3)+')';
  if(st.anim==='comic')tf+=' rotate('+[-2,2,-1,2][j%4]+'deg)';
  span.style.transform=tf;
  span.style.color=now&&st.anim!=='highlight'&&!(st.anim==='keyword'&&j!==kwIndex(page))?hl
   :done&&perWord&&st.fill?hl
   :done&&st.anim==='comic'?['#FFE500','#FF5CAA','#00E5FF','#7CFC00','#FF8C42'][j%5]
   :'';
  span.style.opacity=((st.reveal==='word'||st.anim==='typewriter')&&!now&&!done)?'0'
   :(st.fill&&!now&&!done)?'.55'
   :(st.anim==='blur'&&!now)?'.65':'1';
  span.style.filter=(st.anim==='blur'&&!now)?'blur('+(done?2:4)+'px)':'';
  if(st.anim==='highlight'){span.style.backgroundColor=now?hl:'transparent';}
  if(st.anim==='underline')span.style.backgroundSize=now?'100% 4px':'0 4px';}
 if(el._pageKey!==pageKey||!el._spans){
  /* Build detached with final state, measure while hidden, reveal in
     the same task: the first painted frame is already correct. */
  el._pageKey=pageKey;el._spans=[];
  const frag=document.createDocumentFragment();
  for(let i=0;i<page.length;i+=wpl){
   const line=document.createElement('div');
   page.slice(i,i+wpl).forEach((w,k)=>{
    const span=document.createElement('span');
    const em=noEmoji?'':emojiFor(w);
    span.textContent=dispText(w,st);
    if(em){const ei=document.createElement('i');ei.textContent=' '+em;span.appendChild(ei);}
    if(k>0&&settings.voice_react&&(w.start-page[i+k-1].end)>0.38)
     span.style.marginLeft='.45em'; /* pause leaves space, set once */
    applyState(span,w,i+k); /* final state before insert, never after */
    line.appendChild(span);el._spans.push(span);});
   frag.appendChild(line);}
  el.classList.add('capBuild');
  el.style.visibility='hidden';el.style.background='transparent';
  el.innerHTML='';el.appendChild(frag);
  fitCaption(el); /* forces layout, but overlay is hidden + states final */
  if(el.id==='overlay'){
   const h=document.createElement('div');h.id='resizeHandle';h.textContent='⤡';
   h.title='Drag to resize captions';el.appendChild(h);bindResize(h);}
  el.classList.remove('capBuild');
 }else{
  page.forEach((w,j)=>{const span=el._spans[j];if(span)applyState(span,w,j);});
  if(el._fitDirty)fitCaption(el);
 }
 el._capKey=stateKey;
 if(el._bg)el.style.background=el._bg;
 el.style.visibility='visible';}
/* ---------- homepage live playground ---------- */
const DEMO_WORDS=[
 ['No',.2,.55,.95],['more',.55,.95,.8],['watermark',.95,1.6,1],['tax',1.6,1.95,.9],['ever',1.95,2.2,.45],
 ['Captions',2.4,3.0,.75],['should',3.0,3.3,.35],['be',3.3,3.5,.3],['free',3.5,3.95,1],['for',3.95,4.1,.3],['creators',4.1,4.2,.85],
 ['This',4.4,4.7,.6],['runs',4.7,5.0,.55],['on',5.0,5.2,.3],['your',5.2,5.45,.5],['machine',5.45,5.9,.95]
].map(a=>({text:a[0],start:a[1],end:a[2],amp:a[3]}));
const PLAY_STYLES=[['viralyellow','Viral Yellow'],['wordpopbuild','Word Pop Build'],['markerblock','Marker Block'],
 ['beastpop','Beast Pop'],['karaokefill','Karaoke Fill'],['cleanpodcast','Clean Podcast'],
 ['oneword','One Word']];
function applyStylePreset(key){const st=STYLES[key];
 if(st.wpl)settings.words_per_line=st.wpl;
 if(st.lpp)settings.lines_per_page=st.lpp;}
function renderPlayBtns(){
 $('playBtns').innerHTML='';
 PLAY_STYLES.forEach(([key,label])=>{const b=document.createElement('button');
  b.textContent=label;b.className=key===settings.style?'sel':'';
  b.onclick=()=>{settings.style=key;applyStylePreset(key);renderPlayBtns();renderPicker();fontPreview();syncControls();
   styleOverlay($('demoOverlay'),key,50,76,100);
   styleOverlay($('baOverlay'),key,50,76,100);
   if(words.length){applyOverlayStyle();renderOverlay();}};
  $('playBtns').appendChild(b);});}
function demoTick(){
 const dv=$('demoVideo'),bv=$('baVideo');
 const dst=STYLES[settings.style];
 /* Render even when paused: style switches must restyle + auto-fit the
    phones immediately, not wait for playback (stateKey makes idle cheap). */
 if(dv)renderCaptionInto($('demoOverlay'),DEMO_WORDS,dv.currentTime,settings.style,dst.wpl||3,0.15,true,dst.lpp||2);
 if(bv)renderCaptionInto($('baOverlay'),DEMO_WORDS,bv.currentTime,settings.style,dst.wpl||3,0.15,true,dst.lpp||2);
 requestAnimationFrame(demoTick);}
styleOverlay($('demoOverlay'),settings.style,50,76,100);
styleOverlay($('baOverlay'),settings.style,50,76,100);
renderPlayBtns();requestAnimationFrame(demoTick);
/* ---------- before / after slider ---------- */
(function(){const ba=$('ba');let down=false;
 function set(x){const r=ba.getBoundingClientRect();
  const pct=Math.max(4,Math.min(96,(x-r.left)/r.width*100));
  ba.querySelector('.baCap').style.clipPath='inset(0 0 0 '+pct+'%)';
  $('baLine').style.left=pct+'%';
  ba.querySelector('.baKnob').style.left=pct+'%';}
 ba.addEventListener('pointerdown',e=>{down=true;ba.setPointerCapture(e.pointerId);set(e.clientX);});
 ba.addEventListener('pointermove',e=>{if(down)set(e.clientX);});
 ba.addEventListener('pointerup',()=>down=false);})();
/* ---------- type your own line ---------- */
let typeTimer=null;
function typeWords(text){
 return text.trim().split(/\s+/).filter(Boolean).map(tok=>{
  const letters=tok.replace(/[^A-Za-z]/g,'');
  const shout=letters.length>=2&&letters===letters.toUpperCase();
  const whisper=letters.length>=2&&letters===letters.toLowerCase()&&!shout;
  const pause=/(\.\.\.|…)$/.test(tok)||/,$/.test(tok);
  const punch=/!$/.test(tok);
  return {text:tok,amp:shout||punch?1:whisper?0.18:0.55,pause,
   dur:Math.max(.28,Math.min(.75,tok.length*.055))+(pause?.55:0)};});}
function fitTypeLine(){
 const el=$('typeLine'),stage=$('typeStage');if(!el||!stage)return;
 el.style.fontSize='';let size=parseFloat(getComputedStyle(el).fontSize);
 const avail=stage.clientWidth-44;
 for(let i=0;i<4;i++){let widest=0;
  [...el.children].forEach(sp=>widest=Math.max(widest,sp.offsetWidth*1.2));
  if(widest<=avail||size<=16)break;
  size=Math.max(16,size*avail/widest*0.98);el.style.fontSize=size+'px';}}
window.addEventListener('resize',()=>{if($('typeLine').children.length)fitTypeLine();});
function playTyped(){
 clearInterval(typeTimer);
 const ws=typeWords($('typeInput').value||'type something');
 /* v5.2: final transform in the inserted HTML, no post-insert jump */
 $('typeLine').innerHTML=ws.map(w=>'<span data-amp="'+w.amp+'" style="transform:scale('
  +(0.88+0.26*w.amp).toFixed(3)+')'+(w.pause?';margin-right:.8em':'')+'">'
  +escHtml(w.text)+'</span>').join('');
 fitTypeLine();
 const spans=[...$('typeLine').children];let i=0;
 function step(){
  spans.forEach((s,j)=>{s.className=j<i?'done':(j===i?'now':'');
   const base=0.88+0.26*parseFloat(s.dataset.amp);
   s.style.transform='scale('+(base*(j===i?1.07:1)).toFixed(3)+')';});
  if(i>=spans.length){clearInterval(typeTimer);
   setTimeout(()=>spans.forEach(s=>{s.className='done';s.style.transform='scale('+(0.88+0.26*parseFloat(s.dataset.amp)).toFixed(3)+')';}),500);return;}
  const d=ws[i].dur*1000;i++;
  clearInterval(typeTimer);typeTimer=setInterval(step,d);}
 step();}
$('typePlay').onclick=playTyped;
$('typeInput').addEventListener('keydown',e=>{if(e.key==='Enter')playTyped();});
setTimeout(playTyped,700);
/* ---------- animated style picker ---------- */
const groups=['All',...new Set(Object.values(STYLES).map(s=>s.group))];
let activeGroup='All';
function demoStyle(st){const boxed=st.border===3;
 return 'font-family:'+(settings.custom_font||settings.font_family||st.font)+',Archivo,sans-serif;'+
 'color:'+st.primary+';font-weight:700;'+
 (st.italic===-1?'font-style:italic;':'')+
  'letter-spacing:'+((st.spacing||0)/st.size)+'em;'+
 (boxed?'background:'+st.outline_c+';padding:8px 12px;border-radius:8px;':
  'text-shadow:'+demoRing(st)+';');}
function demoRing(st){const r=(st.outline_eff||0)/st.size;if(!r)return 'none';
 const parts=[];for(let i=0;i<12;i++){const a=i*Math.PI/6;
  parts.push((Math.cos(a)*r).toFixed(3)+'em '+(Math.sin(a)*r).toFixed(3)+'em 0 '+st.outline_c);}
 const sh=(st.shadow_eff||0)/st.size;
 if(sh)parts.push(sh.toFixed(3)+'em '+sh.toFixed(3)+'em 0 rgba(0,0,0,.35)');
 return parts.join(',');}
function renderPicker(){
 $('groups').innerHTML='';
 groups.forEach(g=>{const b=document.createElement('button');b.textContent=g;
  b.className=g===activeGroup?'sel':'';
  b.onclick=()=>{activeGroup=g;renderPicker();};$('groups').appendChild(b);});
 $('styles').innerHTML='';
 for(const [key,st] of Object.entries(STYLES)){
  if(activeGroup!=='All'&&st.group!==activeGroup)continue;
  const d=document.createElement('div');
  d.className='style anim-'+st.anim+(key===settings.style?' sel':'');
  d.style.setProperty('--hl',accentOf(st));
  const phrase=['No','more','watermark'].map(t=>st.case==='upper'?t.toUpperCase():
    st.case==='lower'?t.toLowerCase():t);
  d.innerHTML='<span class="demo" style="'+demoStyle(st)+'">'+phrase[0]+' '+phrase[1]+
   '<br><span class="hl" style="color:'+accentOf(st)+'">'+phrase[2]+'</span></span>'+
   '<b>'+st.label+'</b><small>'+(st.desc||st.group+' · free')+'</small>';
  d.title=st.label+(st.desc?' — '+st.desc:'')+' — click to preview';
  d.onclick=()=>{settings.style=key;applyStylePreset(key);renderPicker();renderPlayBtns();fontPreview();syncControls();
   styleOverlay($('demoOverlay'),key,50,76,100);
   styleOverlay($('baOverlay'),key,50,76,100);
   applyOverlayStyle();renderOverlay();};
  $('styles').appendChild(d);}}
/* ---------- controls ---------- */
function syncControls(){
 $('wpl').value=settings.words_per_line;$('wplVal').textContent=settings.words_per_line;
 $('lpp').value=settings.lines_per_page;$('lppVal').textContent=settings.lines_per_page;
 $('sizeScale').value=settings.size_scale;$('sizeVal').textContent=settings.size_scale+'%';
 $('posY').value=settings.pos_y;$('posYVal').textContent=settings.pos_y+'%';
 $('emphasis').checked=settings.emphasis;$('emoji').checked=settings.emoji;
 $('breakPunct').checked=settings.break_punct;$('voiceReact').checked=settings.voice_react;
 $('exportQuality').value=settings.export_quality||'high';
 pages=chunkPages(words);applyOverlayStyle();renderOverlay();}
$('wpl').oninput=e=>{settings.words_per_line=+e.target.value;syncControls();};
$('lpp').oninput=e=>{settings.lines_per_page=+e.target.value;syncControls();};
$('sizeScale').oninput=e=>{settings.size_scale=+e.target.value;syncControls();};
$('posY').oninput=e=>{settings.pos_y=+e.target.value;syncControls();};
$('emphasis').onchange=e=>{settings.emphasis=e.target.checked;syncControls();renderWords();};
$('emoji').onchange=e=>{settings.emoji=e.target.checked;syncControls();};
$('breakPunct').onchange=e=>{settings.break_punct=e.target.checked;syncControls();};
$('voiceReact').onchange=e=>{settings.voice_react=e.target.checked;syncControls();};
$('exportQuality').onchange=e=>{settings.export_quality=e.target.value;};
/* recolour: swatches + custom picker */
['#FFD84D','#FFE500','#00E5FF','#FF5CAA','#7CFC00','#FF3131','#FFFFFF'].forEach(c=>{
 const b=document.createElement('button');b.className='sw';b.style.background=c;
 b.title='Highlight '+c;
 b.onclick=()=>{settings.accent=c;$('accentPick').value=c;refreshAccent();};
 $('swatches').appendChild(b);});
function refreshAccent(){renderPicker();
 styleOverlay($('demoOverlay'),settings.style,50,76,100);
 styleOverlay($('baOverlay'),settings.style,50,76,100);
 applyOverlayStyle();renderOverlay();}
$('accentPick').oninput=e=>{settings.accent=e.target.value.toUpperCase();refreshAccent();};
$('accentReset').onclick=()=>{settings.accent='';refreshAccent();};
/* bundled font picker with live preview */
BUNDLED_FONTS.forEach(f=>{const o=document.createElement('option');
 o.value=f.family;o.textContent=f.family;o.style.fontFamily=f.family;
 $('fontFamily').appendChild(o);});
function fontPreview(){const fam=settings.custom_font||settings.font_family
  ||STYLES[settings.style].font;
 $('fontPreview').style.fontFamily=fam+',Archivo,sans-serif';
 $('fontPreview').textContent='No more watermark tax — '+fam;}
$('fontFamily').onchange=e=>{settings.font_family=e.target.value;
 fontPreview();renderPicker();refreshAccent();};
fontPreview();
/* ---------- safe zones ---------- */
const SAFE={reels:[['top',0,0,100,10,'Reels header'],['right',86,42,14,38,'actions'],
   ['bottom',0,82,100,18,'caption / audio / nav']],
 shorts:[['top',0,0,100,9,'Shorts header'],['right',86,45,14,35,'actions'],
   ['bottom',0,84,100,16,'title / nav']],
 tiktok:[['top',0,0,100,10,'TikTok header'],['right',85,40,15,40,'actions'],
   ['bottom',0,80,100,20,'caption / music / nav']]};
function renderSafeZones(){const on=$('safeToggle').checked;
 $('safezones').className=on?'on':'';
 $('safezones').innerHTML=on?SAFE[$('safePlatform').value].map(z=>
  '<div class="sz" style="left:'+z[1]+'%;top:'+z[2]+'%;width:'+z[3]+'%;height:'+z[4]+'%">'+z[5]+'</div>').join(''):'';}
$('safeToggle').onchange=renderSafeZones;$('safePlatform').onchange=renderSafeZones;
/* ---------- studio overlay: drag move + corner resize ---------- */
function applyOverlayStyle(){
 styleOverlay($('overlay'),settings.style,settings.pos_x,settings.pos_y,settings.size_scale);}
function renderOverlay(){
 const t=$('player').currentTime||0;
 if(!words.length){$('overlay').innerHTML='';return;}
 let tt=t;
 const first=words[0];
 if($('player').paused&&t<first.start)tt=first.start+0.01;
 renderCaptionInto($('overlay'),words,tt,settings.style,settings.words_per_line,undefined,false,settings.lines_per_page);}
let lastNow=-1;
$('player').addEventListener('timeupdate',()=>{
 renderOverlay();
 const t=$('player').currentTime;
 document.querySelectorAll('#words button').forEach(b=>{
  const w=words[+b.dataset.i],now=!!w&&t>=w.start&&t<w.end;
  b.classList.toggle('now',now);
  if(now&&lastNow!==+b.dataset.i){lastNow=+b.dataset.i;
   b.scrollIntoView({block:'nearest',behavior:'smooth'});}});});
let dragging=null;
$('overlay').addEventListener('pointerdown',e=>{
 if(e.target.id==='resizeHandle')return;
 dragging=true;$('overlay').setPointerCapture(e.pointerId);e.preventDefault();});
$('overlay').addEventListener('pointermove',e=>{if(!dragging)return;
 const r=$('stage').getBoundingClientRect();
 settings.pos_x=Math.round(Math.max(20,Math.min(80,(e.clientX-r.left)/r.width*100)));
 settings.pos_y=Math.round(Math.max(8,Math.min(94,(e.clientY-r.top)/r.height*100)));
 syncControls();});
$('overlay').addEventListener('pointerup',()=>dragging=null);
function bindResize(handle){
 handle.addEventListener('pointerdown',e=>{
  e.preventDefault();e.stopPropagation();
  const startY=e.clientY,startSize=settings.size_scale;
  const stageH=$('stage').getBoundingClientRect().height||600;
  function move(ev){
   settings.size_scale=Math.round(Math.max(50,Math.min(170,
    startSize+(ev.clientY-startY)/stageH*220)));
   syncControls();}
  function up(){window.removeEventListener('pointermove',move);
   window.removeEventListener('pointerup',up);}
  window.addEventListener('pointermove',move);
  window.addEventListener('pointerup',up);});}
/* ---------- words: click-to-seek + editor ---------- */
function effectiveEmphMap(){const map=new Map();
 pages.forEach(p=>{const f=emphFlags(p);p.forEach((w,i)=>map.set(w,f[i]));});return map;}
function renderChips(){pages=chunkPages(words);
 const eff=effectiveEmphMap();
 $('words').innerHTML='';
 words.forEach((w,i)=>{const b=document.createElement('button');
  b.textContent=w.text+(emojiFor(w)?' '+emojiFor(w):'');b.dataset.i=i;
  if(eff.get(w))b.className='emph';
  b.title=w.start.toFixed(2)+'s — click to jump'+
   (typeof w.amp==='number'?' · voice level '+Math.round(w.amp*100)+'%':'');
  b.onclick=()=>{$('player').currentTime=w.start+0.01;
   const pr=$('player').play();if(pr)pr.catch(()=>{});};
  $('words').appendChild(b);});}
let editorBase=[];
function renderEditor(){editorBase=words.map(w=>({...w}));const eff=effectiveEmphMap();
 $('editor').innerHTML='<table><tr><th>#</th><th>Word</th><th>Start (s)</th><th>End (s)</th><th>★ Emph</th><th>Emoji</th><th></th></tr>'+
  words.map((w,i)=>'<tr><td>'+(i+1)+'</td><td><input data-f="text" data-i="'+i+'" value="'+escHtml(w.text)+'"></td>'+
   '<td><input class="t" type="number" step="0.05" min="0" data-f="start" data-i="'+i+'" value="'+w.start+'"></td>'+
   '<td><input class="t" type="number" step="0.05" min="0" data-f="end" data-i="'+i+'" value="'+w.end+'"></td>'+
   '<td><input type="checkbox" data-f="emph" data-i="'+i+'" data-eff="'+(eff.get(w)?'1':'0')+'" '+(eff.get(w)?'checked':'')+'></td>'+
   '<td><input class="e" data-f="emoji" data-i="'+i+'" placeholder="auto" value="'+escHtml(w.emoji||'')+'"></td>'+
   '<td><button type="button" class="delWord" data-i="'+i+'" title="Delete word" style="padding:4px 9px">×</button></td></tr>').join('')+'</table>';
 document.querySelectorAll('.delWord').forEach(b=>b.onclick=async()=>{
  applyEditsLocally();words.splice(+b.dataset.i,1);
  editDirty=true;renderWords();await flushEdits();renderEditor();});}
function renderWords(){renderChips();renderEditor();renderOverlay();}
/* v5 edit fix: typing in the editor updates preview + transcript chips
   instantly and auto-saves (debounced). Multi-word text ("forest hi")
   splits into separate timed words, mirroring the server. The old flow
   only applied on Save click, so edits looked like they did nothing. */
function splitEdited(ws){const out=[];
 ws.forEach(w=>{const parts=String(w.text||'').trim().split(/\s+/).filter(Boolean);
  if(!parts.length)return;
  const weights=parts.map(t=>t.length+1),tw=weights.reduce((a,b)=>a+b,0);
  let cur=w.start;
  parts.forEach((part,k)=>{const end=k===parts.length-1?w.end:cur+(w.end-w.start)*weights[k]/tw;
   const e={...w,start:+cur.toFixed(3),end:+end.toFixed(3),text:part};
   if(k<parts.length-1)delete e.emoji;
   out.push(e);cur=end;});});
 return out;}
let editTimer=null,editDirty=false,editSaving=null;
function collectEdits(){const edited=editorBase.map(w=>({...w})); /* rows map to snapshot, not split words (dup bug) */
 document.querySelectorAll('#editor input').forEach(inp=>{
  const i=+inp.dataset.i,f=inp.dataset.f;if(!edited[i])return;
  if(f==='emph'){if(inp.checked!==(inp.dataset.eff==='1'))edited[i].emph=inp.checked;}
  else if(f==='emoji'){if(inp.value.trim())edited[i].emoji=inp.value.trim();else delete edited[i].emoji;}
  else edited[i][f]=(f==='text')?inp.value:(parseFloat(inp.value)||edited[i][f]);});
 return splitEdited(edited);}
function editsValid(){const next=collectEdits();
 return next.length&&next.every(w=>w.end>w.start)?next:null;}
function applyEditsLocally(){const next=editsValid();
 if(next){words=next;renderChips();renderOverlay();return true;}
 $('saveStatus').textContent='Timing: end must be after start — not saved yet';
 return false;}
async function flushEdits(){clearTimeout(editTimer);
 if(!job||!editDirty)return editSaving;
 if(document.querySelector('#editor input')&&!editsValid()){
  /* Mid-edit invalid timing (e.g. start moved, end not yet): never
     save stale words over the user's in-progress edit. */
  $('saveStatus').textContent='Timing: end must be after start — not saved yet';
  return editSaving;}
 editDirty=false;
 editSaving=(async()=>{try{
   const r=await fetch('/api/jobs/'+job+'/words',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({words})});
   const j=await r.json();if(!r.ok)throw new Error(j.error||'Save failed');
   words=j.words;renderChips();renderOverlay();
   $('saveStatus').textContent='Auto-saved '+j.saved+' words ✓';
  }catch(e){editDirty=true;$('saveStatus').textContent=e.message;}})();
 return editSaving;}
function scheduleEditSave(){editDirty=true;
 $('saveStatus').textContent='Editing…';
 clearTimeout(editTimer);editTimer=setTimeout(flushEdits,450);}
$('editor').addEventListener('input',()=>{if(applyEditsLocally())scheduleEditSave();});
$('editor').addEventListener('change',async()=>{
 /* Tabbing start->end fires change mid-edit: if timing is momentarily
    invalid, do NOT flush stale words or re-render (that wiped the
    start value back). Only commit when the whole edit is valid. */
 if(!applyEditsLocally())return;
 await flushEdits();
 /* Focus already moved to another editor field (tab/click start->end):
    re-rendering would replace that field mid-edit and lose the value.
    Rows+snapshot stay consistent stale; next outside change re-renders. */
 if(document.activeElement&&document.activeElement.closest&&
    document.activeElement.closest('#editor'))return;
 renderEditor();});
$('addWord').onclick=async()=>{applyEditsLocally();
 const last=words[words.length-1]||{start:0,end:0.4};
 words.push({text:'word',start:+last.end.toFixed(3),end:+(last.end+0.4).toFixed(3)});
 editDirty=true;renderWords();await flushEdits();renderEditor();};
$('saveWords').onclick=async()=>{applyEditsLocally();editDirty=true;await flushEdits();renderEditor();};
/* ---------- one-click edit presets (v5) ----------
   Common looks people choose on paid tools, as one tap: style + font +
   layout + emoji/emphasis/voice-react bundle. Manual controls stay. */
const EDIT_PRESETS=[
 {id:'viral',name:'Viral',desc:'Yellow active word, emoji + voice-react',sample:['NO','MORE','TAX'],hl:'#FFE500',font:'Anton',
  set:{style:'viralyellow',font_family:'Anton',words_per_line:3,lines_per_page:2,size_scale:110,pos_x:50,pos_y:76,emphasis:true,emoji:true,voice_react:true,accent:'#FFE500'}},
 {id:'clean',name:'Clean',desc:'Minimal, no emoji, no emphasis',sample:['Clean','and','simple'],hl:'#FFFFFF',font:'Inter',
  set:{style:'minimalpro',font_family:'Inter',words_per_line:5,lines_per_page:2,size_scale:95,pos_x:50,pos_y:82,emphasis:false,emoji:false,voice_react:false,accent:''}},
 {id:'podcast',name:'Podcast',desc:'One calm line, easy to read',sample:['One calm line'],hl:'#FFD84D',font:'Poppins',
  set:{style:'cleanpodcast',font_family:'Poppins',words_per_line:4,lines_per_page:1,size_scale:95,pos_x:50,pos_y:80,emphasis:false,emoji:false,voice_react:false,accent:''}},
 {id:'karaoke',name:'Karaoke',desc:'Words fill as you speak',sample:['Sing','along','now'],hl:'#2EE66B',font:'Montserrat',
  set:{style:'karaokefill',font_family:'Montserrat',words_per_line:4,lines_per_page:2,size_scale:100,pos_x:50,pos_y:78,emphasis:true,emoji:false,voice_react:true,accent:'#2EE66B'}},
 {id:'bigbold',name:'Big Bold',desc:'Huge words, maximum stop-scroll',sample:['BIG','BOLD'],hl:'#FF3131',font:'Archivo Black',
  set:{style:'beastpop',font_family:'Archivo Black',words_per_line:2,lines_per_page:2,size_scale:120,pos_x:50,pos_y:74,emphasis:true,emoji:true,voice_react:true,accent:'#FF3131'}},
 {id:'subtitle',name:'Subtitle',desc:'Classic bar, film-subtitle feel',sample:['Classic subtitle bar'],hl:'#FFE500',font:'Archivo',
  set:{style:'subtitlebar',font_family:'Archivo',words_per_line:5,lines_per_page:2,size_scale:90,pos_x:50,pos_y:88,emphasis:false,emoji:false,voice_react:false,accent:''}},
 {id:'kids',name:'Kids / Story',desc:'Rounded, gentle, emoji on',sample:['Once','upon','a time'],hl:'#FF5CAA',font:'Luckiest Guy',
  set:{style:'luckypop',font_family:'Luckiest Guy',words_per_line:3,lines_per_page:2,size_scale:100,pos_x:50,pos_y:78,emphasis:false,emoji:true,voice_react:true,accent:'#FF5CAA'}},
 {id:'news',name:'News',desc:'White box, straight and clear',sample:['Straight and clear'],hl:'#E62B2B',font:'Archivo',
  set:{style:'nativebox',font_family:'Archivo',words_per_line:5,lines_per_page:2,size_scale:90,pos_x:50,pos_y:86,emphasis:false,emoji:false,voice_react:false,accent:''}},
];
let activeEditPreset='';
function renderEditPresets(){
 $('presetBar').innerHTML='';
 EDIT_PRESETS.forEach(pr=>{const b=document.createElement('button');
  b.className='presetCard'+(pr.id===activeEditPreset?' sel':'');
  b.dataset.preset=pr.id;
  const sample=pr.sample.map((t,i)=>i===pr.sample.length-1?
   '<span class="hl" style="background:'+pr.hl+';color:'+(['#FF3131','#E62B2B','#FF5CAA'].includes(pr.hl)?'#fff':'#14182B')+'">'+escHtml(t)+'</span>':escHtml(t)).join(' ');
  b.innerHTML='<span class="mini" style="font-family:'+pr.font+',Archivo,sans-serif">'+sample+'</span>'+
   '<b>'+pr.name+'</b><small>'+pr.desc+'</small>';
  b.onclick=()=>applyEditPreset(pr);
  $('presetBar').appendChild(b);});}
function applyEditPreset(pr){activeEditPreset=pr.id;
 settings={...settings,...pr.set,custom_font:''};
 $('fontFamily').value=settings.font_family||'';
 if(settings.accent)$('accentPick').value=settings.accent;
 renderEditPresets();renderPicker();renderPlayBtns();fontPreview();syncControls();renderChips();
 styleOverlay($('demoOverlay'),settings.style,50,76,100);
 styleOverlay($('baOverlay'),settings.style,50,76,100);
 $('presetStatus').textContent=pr.name+' applied — style, font, layout and effects set. Export when ready, or fine-tune below.';}
renderEditPresets();
/* ---------- presets (localStorage, free) ---------- */
const PRESET_KEY='unmarked-presets-v1';
function loadPresets(){try{return JSON.parse(localStorage.getItem(PRESET_KEY))||{};}catch(e){return {};}}
function storePresets(p){localStorage.setItem(PRESET_KEY,JSON.stringify(p));renderPresetList();}
function renderPresetList(){const p=loadPresets();
 $('presetList').innerHTML=Object.keys(p).length?
  Object.keys(p).map(n=>'<option>'+escHtml(n)+'</option>').join(''):
  '<option value="">No presets yet</option>';}
$('presetSave').onclick=()=>{const name=$('presetName').value.trim();
 if(!name){$('saveStatus').textContent='Name your preset first.';return;}
 const p=loadPresets();p[name]={...settings};storePresets(p);
 $('presetList').value=name;$('saveStatus').textContent='Preset "'+name+'" saved locally — free, obviously.';};
$('presetApply').onclick=()=>{const p=loadPresets()[$('presetList').value];
 if(!p)return;settings={...settings,...p};$('fontFamily').value=settings.font_family||'';fontPreview();renderPicker();renderPlayBtns();syncControls();renderWords();};
$('presetDelete').onclick=()=>{const p=loadPresets();delete p[$('presetList').value];storePresets(p);};
$('presetExport').onclick=()=>{const blob=new Blob([JSON.stringify(loadPresets(),null,2)],{type:'application/json'});
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);
 a.download='unmarked-presets.json';a.click();};
$('presetImport').onchange=async e=>{const f=e.target.files[0];if(!f)return;
 try{const imported=JSON.parse(await f.text());
  storePresets({...loadPresets(),...imported});
  $('saveStatus').textContent='Presets imported.';}
 catch(err){$('saveStatus').textContent='That preset file could not be read.';}};
/* ---------- custom font ---------- */
$('fontFile').onchange=async e=>{const f=e.target.files[0];if(!f)return;
 const fd=new FormData();fd.append('font',f);
 $('fontStatus').textContent='Uploading font locally…';
 try{const r=await fetch('/api/font',{method:'POST',body:fd});const j=await r.json();
  if(!r.ok)throw new Error(j.error||'Font upload failed');
  settings.custom_font=j.font;
  const face=new FontFace(j.font,'url('+j.url+')');
  await face.load();document.fonts.add(face);
  $('fontStatus').innerHTML='Custom font active: <b>'+escHtml(j.font)+'</b> (free, stored on this machine).';
  renderPicker();applyOverlayStyle();renderOverlay();
 }catch(err){$('fontStatus').textContent=err.message;}};
/* ---------- drop zone ---------- */
const drop=$('drop');
drop.onclick=e=>{if(e.target.id!=='video')$('video').click();};
['dragover','dragenter'].forEach(ev=>drop.addEventListener(ev,e=>{
 e.preventDefault();drop.classList.add('over');}));
['dragleave','drop'].forEach(ev=>drop.addEventListener(ev,e=>{
 e.preventDefault();drop.classList.remove('over');}));
drop.addEventListener('drop',e=>{
 const f=e.dataTransfer.files&&e.dataTransfer.files[0];
 if(f){const dt=new DataTransfer();dt.items.add(f);$('video').files=dt.files;showFile();}});
$('video').onchange=showFile;
function showFile(){const f=$('video').files[0];
 $('fileName').textContent=f?f.name:'';}
/* ---------- fun loading: transcript appears line by line ---------- */
let loadTimers=[];
function loadingStart(){
 $('loading').className='on';$('loadLines').innerHTML='';
 const steps=['Listening to your voice…','Catching every word…',
  'Measuring the shouts and whispers…','Laying out the pages…'];
 steps.forEach((s,i)=>{
  const d=document.createElement('div');d.className='loadLine';d.textContent=s;
  $('loadLines').appendChild(d);
  loadTimers.push(setTimeout(()=>d.classList.add('in'),350+i*900));});}
function loadingReveal(ws){
 loadTimers.forEach(clearTimeout);loadTimers=[];
 const lines=chunkPages(ws,6).slice(0,8);
 $('loadLines').innerHTML='';
 lines.forEach((page,i)=>{
  const d=document.createElement('div');d.className='loadLine';
  d.innerHTML=page.map(w=>'<span class="w">'+escHtml(w.text.toUpperCase())+'</span>').join(' ');
  $('loadLines').appendChild(d);
  loadTimers.push(setTimeout(()=>{d.classList.add('in');
   const spans=d.querySelectorAll('.w');
   spans.forEach((s,j)=>loadTimers.push(setTimeout(()=>{
    spans.forEach(x=>x.classList.remove('now'));s.classList.add('now');
   },j*130)));},i*420));});
 loadTimers.push(setTimeout(()=>{$('loading').className='';},lines.length*420+1100));}
function loadingStop(){loadTimers.forEach(clearTimeout);loadTimers=[];
 $('loading').className='';}
/* ---------- upload + export ---------- */
$('go').onclick=async()=>{
 const v=$('video').files[0];if(!v){$('status').textContent='Choose a video first.';return;}
 $('go').disabled=true;$('status').textContent='Working locally… transcription can take a minute.';
 loadingStart();
 const fd=new FormData();fd.append('video',v);
 if($('srt').files[0])fd.append('srt',$('srt').files[0]);
 try{
  const r=await fetch('/api/upload',{method:'POST',body:fd});const j=await r.json();
  if(!r.ok)throw new Error(j.error||'Upload failed');
  job=j.job_id;words=j.words||[];
  $('player').src=j.video_url;
  $('previewCard').hidden=!words.length;
  renderPicker();syncControls();renderWords();renderPresetList();renderSafeZones();
  if(words.length){loadingReveal(words);
   $('previewCard').scrollIntoView({behavior:'smooth',block:'start'});}
  else loadingStop();
  $('status').textContent=words.length?('Done — '+words.length+' words via '+j.source+'. Pick a style, drag the captions, export.')
    :(j.note||'No captions found. Import an SRT above and try again.');
 }catch(e){loadingStop();$('status').textContent=e.message;}
 $('go').disabled=false;};
function settingsQuery(){return '?'+new URLSearchParams(settings).toString();}
$('export').onclick=async()=>{
 await flushEdits();
 $('export').disabled=true;$('result').textContent='Burning captions in at '+(settings.export_quality||'high')+' quality — High takes a little longer, text stays crisp…';
 try{
  const r=await fetch('/api/jobs/'+job+'/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({settings})});
  const j=await r.json();if(!r.ok)throw new Error(j.error||'Export failed');
  $('result').innerHTML='Done. <a class="dl" href="'+j.download_url+'">Download your captioned MP4</a> '+
   '(<a class="dl" href="'+j.ass_url+'">animated ASS</a> too) — no watermark, obviously.';
 }catch(e){$('result').textContent=e.message;}
 $('export').disabled=false;};
$('srtDl').onclick=async()=>{await flushEdits();window.location='/api/jobs/'+job+'/captions.srt'+settingsQuery();};
$('vttDl').onclick=async()=>{await flushEdits();window.location='/api/jobs/'+job+'/captions.vtt'+settingsQuery();};
$('assDl').onclick=async()=>{await flushEdits();window.location='/api/jobs/'+job+'/captions.ass'+settingsQuery();};
/* ---------- transcription engine install (one click, no pip command) ---------- */
let enginePoll=null;
function engineShow(st){
 const installed=st.installed&&(st.installed.installed||st.installed===true);
 $('engineBanner').hidden=!!installed;$('engineOk').hidden=!installed;
 if(installed){$('engineState').textContent='';return;}
 const running=st.state==='running';
 $('engineInstall').disabled=running;
 $('engineInstall').textContent=running?'Installing…':(st.state==='error'?'Retry install':'Install transcription engine');
 $('engineBarWrap').hidden=!running;
 if(running)$('engineBar').style.width=Math.min(92,30+(st.log?st.log.length:0)*2)+'%';
 $('engineLog').hidden=!(st.log&&st.log.length);
 if(st.log)$('engineLog').textContent=st.log.join('\n');
 $('engineState').textContent=st.state==='error'?'Install failed — see log, then retry.':
  running?'Installing into this app’s Python…':'';}
async function engineCheck(){
 try{const j=await(await fetch('/api/health')).json();
  engineShow({state:'idle',installed:j.engine,log:[]});
  if(j.engine&&!j.engine.installed){
   const s=await(await fetch('/api/engine/install/status')).json();
   engineShow(s);if(s.state==='running')engineStartPoll();}
 }catch(e){}}
function engineStartPoll(){if(enginePoll)return;
 enginePoll=setInterval(async()=>{
  try{const s=await(await fetch('/api/engine/install/status')).json();engineShow(s);
   if(s.state!=='running'){clearInterval(enginePoll);enginePoll=null;
    if(s.state==='done')$('status').textContent='Transcription engine installed — caption your video now, no restart needed.';}
  }catch(e){}},1200);}
$('engineInstall').onclick=async()=>{
 $('engineInstall').disabled=true;$('engineState').textContent='Starting install…';
 try{const s=await(await fetch('/api/engine/install',{method:'POST'})).json();
  engineShow(s);if(s.state==='running')engineStartPoll();
  else if(s.state==='done')$('status').textContent='Transcription engine ready.';
 }catch(e){$('engineState').textContent='Could not start install: '+e.message;
  $('engineInstall').disabled=false;}};
engineCheck();
renderPicker();renderPresetList();
</script></body></html>"""

def render_page():
    return ((PAGE + PAGE_JS).replace("__FONT_FACES__", font_faces_css())
            .replace("__VERSION__", VERSION).replace("__BUILD_DATE__", BUILD_DATE)
            .replace("__FONTS_JSON__", json.dumps(bundled_fonts()))
            .replace("__STYLES_JSON__", json.dumps(styles_meta()))
            .replace("__POWER_JSON__", json.dumps(sorted(POWER_WORDS)))
            .replace("__EMOJI_JSON__", json.dumps(EMOJI, ensure_ascii=False)))


def main():
    port = int(os.environ.get("PORT", "8765"))
    print(f"Unmarked v{VERSION} running at http://127.0.0.1:{port}  (Ctrl+C to stop)")
    print(f"{len(STYLES)} styles, all free. No credits, no watermark.")
    if not shutil.which("ffmpeg"):
        print("WARNING: ffmpeg not found — export will fail until it is installed.")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
