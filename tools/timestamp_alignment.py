#!/usr/bin/env python3
"""Fetch timestamped YouTube captions and expose their real cue start times."""
import html
import json
import re
import tempfile
from pathlib import Path

_TIME_RE = re.compile(r"^(?:(\d{2,}):)?(\d{2}):(\d{2})[.,](\d{3})$")

def parse_time(value):
    match = _TIME_RE.match(value.strip())
    if not match:
        return None
    return (int(match.group(1) or 0) * 3600 +
            int(match.group(2)) * 60 + int(match.group(3)) +
            int(match.group(4)) / 1000)

def parse_vtt(content):
    """Return caption cues with stable IDs and integer seek seconds."""
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cues = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if "-->" not in line:
            index += 1
            continue
        start = parse_time(line.split("-->", 1)[0].strip().split()[0])
        index += 1
        text_lines = []
        while index < len(lines) and lines[index].strip():
            value = lines[index].strip()
            if value.startswith(("NOTE", "STYLE", "REGION")):
                break
            value = html.unescape(re.sub(r"<[^>]*>", "", value)).strip()
            if value:
                text_lines.append(value)
            index += 1
        text = re.sub(r"\s+", " ", " ".join(text_lines)).strip()
        if start is not None and text:
            cues.append({"id": len(cues), "start_seconds": int(start),
                         "start_exact": round(start, 3), "text": text[:500]})
    return cues

def _jsonrpc_result(response):
    """Decode JSON or the final JSON-RPC event from a Streamable HTTP response."""
    response.raise_for_status()
    content_type = response.headers.get("content-type", "").lower()
    if "text/event-stream" in content_type:
        payloads = []
        for line in response.text.splitlines():
            if line.startswith("data:"):
                raw = line[5:].strip()
                if raw and raw != "[DONE]":
                    try:
                        payloads.append(json.loads(raw))
                    except ValueError:
                        continue
        if not payloads:
            raise RuntimeError("CleanTranscript رجّع بثًا فارغًا")
        data = payloads[-1]
    else:
        data = response.json()
    if data.get("error"):
        raise RuntimeError(str(data["error"])[:400])
    result = data.get("result") or {}
    if result.get("isError"):
        messages = [str(item.get("text") or "") for item in result.get("content", []) if isinstance(item, dict)]
        raise RuntimeError("CleanTranscript: " + " ".join(messages)[:400])
    chunks = [str(item.get("text") or "") for item in result.get("content", []) if isinstance(item, dict)]
    text = "\\n".join(chunk for chunk in chunks if chunk.strip())
    if not text:
        raise RuntimeError("CleanTranscript لم يرجّع نص ترجمة")
    return text

def fetch_from_cleantranscript(url):
    """Use the official hosted MCP caption endpoint, designed for cloud/AI clients."""
    import requests
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "get_youtube_transcript",
            "arguments": {
                "url": url,
                "format": "vtt",
                "include_timestamps": True,
                "max_chars": 32000
            }
        }
    }
    response = requests.post(
        "https://cleantranscript.com/mcp",
        json=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "MotbakhnaRecipeTiming/1.0"
        },
        timeout=90
    )
    transcript = _jsonrpc_result(response)
    segments = parse_vtt(transcript)
    if not segments:
        raise RuntimeError("CleanTranscript رجّع ترجمة من غير مقاطع بتوقيت واضح")
    return {
        "provider": "cleantranscript_mcp",
        "language": "unknown",
        "automatic": None,
        "segments": segments,
        "caption_file": "cleantranscript.vtt"
    }

def _language_rank(language, automatic):
    base = re.split(r"[-_.]", language.lower())[0]
    source_rank = 1 if automatic else 0
    if base == "ar":
        return (source_rank, language)
    if base == "en":
        return (2 + source_rank, language)
    return (4 + source_rank, language)

def fetch_caption_segments(url):
    """Fetch timestamped captions through CleanTranscript, then try yt-dlp."""
    try:
        return fetch_from_cleantranscript(url)
    except Exception as primary_error:
        print("CleanTranscript لم ينجح؛ تجربة مصدر YouTube الاحتياطي: " + str(primary_error)[:220])
    try:
        import yt_dlp
    except ImportError as exc:
        raise RuntimeError("مكتبة yt-dlp غير مثبتة") from exc

    base_options = {"quiet": True, "no_warnings": True, "skip_download": True,
                    "socket_timeout": 30, "retries": 2,
                    "remote_components": ["ejs:github"], "js_runtimes": {"deno": {}}}
    with yt_dlp.YoutubeDL(base_options) as ydl:
        info = ydl.extract_info(url, download=False)
    if not isinstance(info, dict):
        raise RuntimeError("تعذر قراءة بيانات فيديو YouTube")

    candidates = []
    for automatic, key in ((False, "subtitles"), (True, "automatic_captions")):
        tracks = info.get(key) or {}
        if isinstance(tracks, dict):
            for language, entries in tracks.items():
                if entries:
                    rank, tie = _language_rank(language, automatic)
                    candidates.append((rank, tie, automatic, language))
    if not candidates:
        raise RuntimeError("الفيديو لا يحتوي على ترجمة/كابتشن يمكن استخدامه للتوقيت")
    candidates.sort(key=lambda item: (item[0], item[1]))
    _, _, automatic, language = candidates[0]

    with tempfile.TemporaryDirectory(prefix="recipe-captions-") as folder:
        options = dict(base_options)
        options.update({"outtmpl": str(Path(folder) / "%(id)s.%(ext)s"),
                        "writesubtitles": not automatic,
                        "writeautomaticsub": automatic,
                        "subtitleslangs": [language],
                        "subtitlesformat": "vtt"})
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])
        files = sorted(Path(folder).glob("*.vtt"))
        if not files:
            raise RuntimeError("تعذر تنزيل ملف الترجمة من YouTube")
        preferred = [path for path in files if language.lower() in path.name.lower()]
        selected = preferred[0] if preferred else files[0]
        segments = parse_vtt(selected.read_text(encoding="utf-8", errors="replace"))
        if not segments:
            raise RuntimeError("ملف الترجمة لا يحتوي على توقيتات مفهومة")
        return {"provider": "yt_dlp", "language": language, "automatic": automatic,
                "segments": segments, "caption_file": selected.name}

def format_caption_context(segments, limit=1800):
    lines = []
    for item in segments[:limit]:
        minutes, seconds = divmod(int(item["start_seconds"]), 60)
        hours, minutes = divmod(minutes, 60)
        stamp = "%02d:%02d:%02d" % (hours, minutes, seconds) if hours else "%02d:%02d" % (minutes, seconds)
        lines.append("[%d] %s | %s" % (item["id"], stamp, item["text"]))
    if len(segments) > limit:
        lines.append("[تم اختصار الترجمة بعد %d مقطع]" % limit)
    return "\n".join(lines)
