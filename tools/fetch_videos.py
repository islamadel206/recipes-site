#!/usr/bin/env python3
"""
سحب العنوان والوصف والترجمة لقائمة فيديوهات يوتيوب.

التشغيل (على جهازك):
    pip install yt-dlp
    python fetch_videos.py links.txt

links.txt: لينك في كل سطر (الأسطر الفاضية وما يبدأ بـ # بيتجاهلها).
الناتج: مجلد transcripts/ فيه ملف .txt لكل فيديو (بيتشغل تلقائيًا من GitHub Actions)، وملف index.json فيه ملخص.
"""
import json
import re
import sys
from pathlib import Path

try:
    import yt_dlp
except ImportError:
    sys.exit("ثبّت الأداة الأول:  pip install yt-dlp")

import os
OUT = Path(os.environ.get("OUT_DIR", "transcripts"))
LANGS = ["ar", "ar-EG", "en"]


def vtt_to_text(vtt: str) -> str:
    """تنضيف ملف الترجمة: شيل التوقيتات والتكرار."""
    lines, last = [], ""
    for line in vtt.splitlines():
        line = line.strip()
        if (not line or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE"))
                or "-->" in line or re.fullmatch(r"\d+", line)):
            continue
        line = re.sub(r"<[^>]+>", "", line).strip()
        if line and line != last:
            lines.append(line)
            last = line
    return "\n".join(lines)


def process(url: str) -> dict:
    opts = {
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": LANGS,
        "subtitlesformat": "vtt",
        "outtmpl": str(OUT / "%(id)s.%(ext)s"),
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)

    vid = info["id"]
    transcript, lang_used = "", None
    for lang in LANGS:
        f = OUT / f"{vid}.{lang}.vtt"
        if f.exists():
            transcript = vtt_to_text(f.read_text(encoding="utf-8"))
            lang_used = lang
            f.unlink()
            break
    for f in OUT.glob(f"{vid}.*.vtt"):
        f.unlink()

    (OUT / f"{vid}.txt").write_text(
        f"URL: {info.get('webpage_url', url)}\n"
        f"TITLE: {info.get('title', '')}\n"
        f"CHANNEL: {info.get('channel', '')}\n"
        f"DURATION_SEC: {info.get('duration', '')}\n"
        f"TRANSCRIPT_LANG: {lang_used}\n\n"
        f"=== DESCRIPTION ===\n{info.get('description', '')}\n\n"
        f"=== TRANSCRIPT ===\n{transcript}\n",
        encoding="utf-8",
    )
    return {"id": vid, "title": info.get("title"), "has_transcript": bool(transcript)}


def main():
    if len(sys.argv) != 2:
        sys.exit("الاستخدام:  python fetch_videos.py links.txt")
    OUT.mkdir(exist_ok=True)
    urls = [u.strip() for u in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
            if u.strip() and not u.startswith("#")]
    results = []
    for i, url in enumerate(urls, 1):
        m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", url)
        if m and (OUT / f"{m.group(1)}.txt").exists():
            print(f"[{i}/{len(urls)}] SKIP (موجود) {url}")
            continue
        try:
            r = process(url)
            print(f"[{i}/{len(urls)}] OK   {r['title']}" + ("" if r["has_transcript"] else "  (مفيش ترجمة)"))
            results.append(r)
        except Exception as e:
            print(f"[{i}/{len(urls)}] FAIL {url}: {str(e)[:120]}")
            results.append({"url": url, "error": str(e)[:200]})
    (OUT / "last_run.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nخلصنا. الملفات في مجلد {OUT}/")


if __name__ == "__main__":
    main()
