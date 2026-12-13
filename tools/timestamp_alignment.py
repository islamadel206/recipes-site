#!/usr/bin/env python3
"""Fetch timestamped YouTube captions and expose their real cue start times."""
import html
import json
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_TIME_RE = re.compile(r"^(?:(\d{2,}):)?(\d{2}):(\d{2})(?:[.,](\d{1,3}))?$")

def parse_time(value):
    match = _TIME_RE.match(value.strip())
    if not match:
        return None
    fraction = (match.group(4) or "0").ljust(3, "0")[:3]
    return (int(match.group(1) or 0) * 3600 +
            int(match.group(2)) * 60 + int(match.group(3)) +
            int(fraction) / 1000)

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

def _video_id_from_url(url):
    match = re.search(r"(?:v=|youtu\\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", str(url or ""))
    return match.group(1) if match else None

def fetch_local_caption_file(url):
    """Prefer a user-supplied, timestamped SRT/VTT file matching this video ID."""
    video_id = _video_id_from_url(url)
    if not video_id:
        return None
    folder = ROOT / "captions"
    for extension in ("vtt", "srt"):
        path = folder / (video_id + "." + extension)
        if not path.is_file():
            continue
        segments = parse_vtt(path.read_text(encoding="utf-8-sig", errors="replace"))
        if segments:
            return {
                "provider": "uploaded_caption_file",
                "language": "unknown",
                "automatic": None,
                "segments": segments,
                "caption_file": path.name
            }
    return None

def _jsonrpc_payload(response):
    """Decode JSON or the final JSON-RPC event and return its result object."""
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
            raise RuntimeError("مصدر الترجمة رجّع بثًا فارغًا")
        data = payloads[-1]
    else:
        data = response.json()
    if data.get("error"):
        raise RuntimeError(str(data["error"])[:400])
    result = data.get("result") or {}
    if result.get("isError"):
        messages = [str(item.get("text") or "") for item in result.get("content", []) if isinstance(item, dict)]
        raise RuntimeError("مصدر الترجمة: " + " ".join(messages)[:400])
    return result

def _jsonrpc_result(response):
    """Decode JSON or the final JSON-RPC event from a Streamable HTTP response."""
    result = _jsonrpc_payload(response)
    chunks = [str(item.get("text") or "") for item in result.get("content", []) if isinstance(item, dict)]
    text = "\\n".join(chunk for chunk in chunks if chunk.strip())
    if not text:
        raise RuntimeError("CleanTranscript لم يرجّع نص ترجمة")
    return text

def _find_segment_payload(value):
    """Find the structured DataToll result without trusting transcript text as code."""
    if isinstance(value, dict):
        if isinstance(value.get("segments"), list):
            return value
        for key in ("structuredContent", "structured_content", "data", "result", "output"):
            found = _find_segment_payload(value.get(key))
            if found:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _find_segment_payload(item)
            if found:
                return found
    elif isinstance(value, str):
        first, last = value.find("{"), value.rfind("}")
        if first >= 0 and last > first:
            try:
                return _find_segment_payload(json.loads(value[first:last+1]))
            except ValueError:
                return None
    return None

def _normalize_structured_segments(payload):
    raw_segments = payload.get("segments") or payload.get("transcript_segments") or []
    if not isinstance(raw_segments, list):
        return []
    cues = []
    for raw in raw_segments:
        if not isinstance(raw, dict):
            continue
        text = str(raw.get("text") or raw.get("transcript") or "").strip()
        start = None
        for key in ("start_seconds", "start", "start_time", "offset_seconds", "start_ms", "startMs"):
            if raw.get(key) is None:
                continue
            value = raw[key]
            if key in ("start_ms", "startMs"):
                try:
                    start = float(value) / 1000
                except (TypeError, ValueError):
                    start = None
            elif isinstance(value, str) and ":" in value:
                start = parse_time(value)
            else:
                try:
                    start = float(value)
                except (TypeError, ValueError):
                    start = None
            break
        if not text or start is None or start < 0:
            continue
        cues.append({
            "id": len(cues),
            "start_seconds": int(start),
            "start_exact": round(start, 3),
            "text": text[:500]
        })
    return cues

def fetch_from_datatoll(url):
    """Use DataToll's public MCP that returns source caption segments with their own starts."""
    import requests
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "extract_youtube_transcript_intel",
            "arguments": {
                "video": url,
                "language": "ar",
                "max_videos": 1
            }
        }
    }
    response = requests.post(
        "https://datatoll.app/mcp",
        json=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "MotbakhnaRecipeTiming/1.0"
        },
        timeout=90
    )
    result = _jsonrpc_payload(response)
    payload = _find_segment_payload(result.get("structuredContent") or result)
    if not payload:
        for item in result.get("content", []):
            if isinstance(item, dict):
                payload = _find_segment_payload(item.get("text"))
                if payload:
                    break
    if not payload:
        raise RuntimeError("DataToll لم يرجّع بيانات المقاطع المؤقتة")
    segments = _normalize_structured_segments(payload)
    if not segments:
        raise RuntimeError("DataToll رجّع مقاطع من غير زمن بداية صالح")
    return {
        "provider": "datatoll_mcp",
        "language": payload.get("language_code") or payload.get("language") or "unknown",
        "automatic": payload.get("is_auto_generated"),
        "segments": segments,
        "caption_file": "datatoll_segments"
    }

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
    """Prefer a matching uploaded SRT/VTT, then hosted caption services and yt-dlp."""
    local = fetch_local_caption_file(url)
    if local:
        print("تم استخدام ملف الترجمة المرفوع: " + local["caption_file"])
        return local
    try:
        return fetch_from_datatoll(url)
    except Exception as primary_error:
        print("DataToll لم ينجح؛ تجربة CleanTranscript: " + str(primary_error)[:220])
    try:
        return fetch_from_cleantranscript(url)
    except Exception as secondary_error:
        print("CleanTranscript لم ينجح؛ تجربة YouTube الاحتياطية: " + str(secondary_error)[:220])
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
