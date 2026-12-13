#!/usr/bin/env python3
"""Rebuild published recipe timestamps from actual timestamped YouTube captions."""
import copy, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_recipes as ex
from timestamp_alignment import fetch_caption_segments, format_caption_context

ROOT = ex.ROOT
DATA = ex.DATA
REPORT_DIR = ex.DRAFTS / "reports"
TOUCHED = ("start_seconds", "source_evidence", "timestamp_source", "timestamp_segment_id")

PROMPT = """مهمتك مطابقة كل مكوّن وكل خطوة مع مقطع ترجمة موجود بالفعل.
قواعد لا تتجاوزها:
- لا تكتب ثواني ولا timestamps من عندك؛ اختر segment_id فقط من قائمة المقاطع.
- اختر المقطع الذي يبدأ عنده ذكر المكوّن نفسه أو شرح الخطوة نفسها.
- المكوّنات المتكررة (مثل الملح) لها مقطع مستقل لكل مجموعة عند تكرار ذكرها.
- لا تختَر مقطعًا لمجرد قربه زمنيًا. لو النص لا يذكر المكوّن/الخطوة بوضوح، استخدم null.
- الخطوات لازم تكون بترتيب الفيديو. لا تغيّر ترتيبها المكتوب.
- لا تغيّر نص الوصفة أو المقادير أو أي شيء آخر.
- أعد JSON فقط:
{{"ingredients":[{{"i":0,"segment_id":null}}],"steps":[{{"i":0,"segment_id":null}}]}}

المقادير:
{ingredients}

الخطوات:
{steps}

مقاطع الترجمة المرقمة (اختر أرقامها كما هي):
{captions}
"""

def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def prompt_for(recipe, segments):
    ingredients = []
    for n, item in enumerate(recipe.get("ingredients", [])):
        qty = " ".join(str(x) for x in (item.get("amount"), item.get("unit")) if x not in (None, ""))
        ingredients.append("[%d] المجموعة=%s | %s%s" % (
            n, item.get("group") or "-", item.get("name", ""),
            (" — " + qty) if qty else ""))
    steps = ["[%d] %s" % (n, item.get("text", "")) for n, item in enumerate(recipe.get("steps", []))]
    return PROMPT.format(ingredients="\n".join(ingredients),
                         steps="\n".join(steps),
                         captions=format_caption_context(segments))

def collect(result, key, count, segments):
    out = {}
    valid_ids = {item["id"] for item in segments}
    for item in result.get(key, []) or []:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("i"))
            segment_id = int(item.get("segment_id"))
        except (TypeError, ValueError):
            continue
        if 0 <= index < count and segment_id in valid_ids and index not in out:
            out[index] = segment_id
    return out

def set_segment(item, segment_id, segments):
    if segment_id is None:
        return False
    segment = segments[segment_id]
    item["start_seconds"] = int(segment["start_seconds"])
    item["timestamp_source"] = "youtube_caption"
    item["timestamp_segment_id"] = segment_id
    item["source_evidence"] = str(segment.get("text") or "")[:180]
    return True

def clear_timestamp(item):
    for key in TOUCHED:
        item.pop(key, None)

def apply(recipe, result, segments):
    new = copy.deepcopy(recipe)
    ingredients_map = collect(result, "ingredients", len(new["ingredients"]), segments)
    steps_map = collect(result, "steps", len(new["steps"]), segments)
    for item in new["ingredients"] + new["steps"]:
        clear_timestamp(item)

    matched_ingredients = 0
    for index, item in enumerate(new["ingredients"]):
        if set_segment(item, ingredients_map.get(index), segments):
            matched_ingredients += 1

    matched_steps = 0
    rejected_order = []
    previous = -1
    for index, item in enumerate(new["steps"]):
        segment_id = steps_map.get(index)
        if segment_id is None:
            continue
        candidate = copy.deepcopy(item)
        if not set_segment(candidate, segment_id, segments):
            continue
        seconds = candidate["start_seconds"]
        if seconds < previous:
            rejected_order.append(index)
            continue
        new["steps"][index] = candidate
        previous = seconds
        matched_steps += 1

    report = {
        "ingredients_matched": matched_ingredients,
        "ingredients_total": len(new["ingredients"]),
        "steps_matched": matched_steps,
        "steps_total": len(new["steps"]),
        "steps_rejected_out_of_order": rejected_order,
        "unmatched_ingredients": [i for i, item in enumerate(new["ingredients"]) if "start_seconds" not in item],
        "unmatched_steps": [i for i, item in enumerate(new["steps"]) if "start_seconds" not in item],
    }
    return new, report

def same_except_timestamps(left, right):
    a, b = copy.deepcopy(left), copy.deepcopy(right)
    for recipe in (a, b):
        for group in ("ingredients", "steps"):
            for item in recipe.get(group, []):
                clear_timestamp(item)
    return a == b

def requested_ids():
    args = sys.argv[1:]
    if args:
        return set(args)
    env_id = os.environ.get("VIDEO_ID", "").strip()
    if env_id:
        return {env_id}
    if os.environ.get("GITHUB_EVENT_NAME") == "push":
        request_file = ROOT / "timestamp-refresh.json"
        if request_file.exists():
            request = json.loads(request_file.read_text(encoding="utf-8"))
            values = request.get("video_ids", []) if isinstance(request, dict) else []
            return {str(value) for value in values if re.fullmatch(r"[A-Za-z0-9_-]{11}", str(value))}
    return set()

def main():
    if not ex.KEY:
        sys.exit("GEMINI_API_KEY مش موجود")
    wanted = requested_ids()
    data = json.loads(DATA.read_text(encoding="utf-8"))
    report = []
    changed = False

    for idx, recipe in enumerate(data.get("recipes", [])):
        video_id = recipe.get("video_id")
        if not video_id or (wanted and video_id not in wanted):
            continue
        entry = {"recipe": recipe.get("id"), "video_id": video_id}
        print("إعادة مزامنة توقيتات: %s (%s)" % (recipe.get("title"), video_id))
        try:
            caption_data = fetch_caption_segments(recipe.get("source_url") or "https://www.youtube.com/watch?v=" + video_id)
            segments = caption_data["segments"]
            entry["caption_provider"] = caption_data.get("provider")
            entry["caption_language"] = caption_data.get("language")
            entry["caption_automatic"] = caption_data.get("automatic")
            response = ex.call_gemini(
                recipe.get("source_url") or "https://www.youtube.com/watch?v=" + video_id,
                prompt_for(recipe, segments)
            )
            mapping = ex.parse_response(response)
            updated, stats = apply(recipe, mapping, segments)
            entry.update(stats)
            if not same_except_timestamps(recipe, updated):
                raise RuntimeError("تغيرت بيانات خارج حقول التوقيت؛ تم رفض التعديل")
            if updated != recipe:
                data["recipes"][idx] = updated
                changed = True
            entry["status"] = "synced"
        except Exception as exc:
            entry["status"] = "failed"
            entry["error"] = str(exc)[:500]
        print("  -> %s | مكونات %s/%s | خطوات %s/%s" % (
            entry["status"], entry.get("ingredients_matched", 0), entry.get("ingredients_total", 0),
            entry.get("steps_matched", 0), entry.get("steps_total", 0)))
        report.append(entry)

    if changed:
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    run_id = re.sub(r"[^A-Za-z0-9_-]", "-", os.environ.get("GITHUB_RUN_ID", "local"))
    report_path = REPORT_DIR / ("backfill-" + run_id + ".json")
    report_path.write_text(json.dumps({"updated_at": now(), "method": "youtube_caption_segments", "results": report},
                                      ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as stream:
            stream.write("## إعادة مزامنة توقيتات الفيديو\n\n")
            for item in report:
                stream.write("- **%s**: %s — مكونات %s/%s، خطوات %s/%s\n" % (
                    item.get("recipe"), item.get("status"),
                    item.get("ingredients_matched", 0), item.get("ingredients_total", 0),
                    item.get("steps_matched", 0), item.get("steps_total", 0)))
            if not report:
                stream.write("- لم يتم العثور على وصفات مطابقة لمعرفات الفيديو المطلوبة.\n")

    failures = [item for item in report if item["status"] == "failed"]
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as stream:
            stream.write("has_failures=" + str(bool(failures)).lower() + "\n")
            stream.write("failed_count=" + str(len(failures)) + "\n")

if __name__ == "__main__":
    main()
