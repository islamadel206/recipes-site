#!/usr/bin/env python3
"""Synchronize recipes from timestamped captions, falling back to Gemini video inspection."""
import copy, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_recipes as ex
from timestamp_alignment import fetch_caption_segments, format_caption_context

ROOT = ex.ROOT
DATA = ex.DATA
DRAFTS = ex.DRAFTS
REPORT_DIR = DRAFTS / "reports"
TOUCHED = ("start_seconds", "source_evidence", "timestamp_source", "timestamp_segment_id")
AUTO_TIMESTAMP_NOTE = "من غير توقيت متزامن موثق"

PROMPT = """مهمتك مطابقة كل مكوّن وكل خطوة مع مقطع ترجمة موجود بالفعل.
قواعد لا تتجاوزها:
- لا تكتب ثواني ولا timestamps من عندك؛ اختر segment_id فقط من قائمة المقاطع.
- اختر المقطع الذي يبدأ عنده ذكر المكوّن نفسه أو شرح الخطوة نفسها.
- المكوّنات المتكررة (مثل الملح) لها مقطع مستقل لكل مجموعة عند تكرار ذكرها.
- لا تختَر مقطعًا لمجرد قربه زمنيًا. لو النص لا يذكر المكوّن/الخطوة بوضوح، استخدم null.
- الخطوات لازم تكون بترتيب الفيديو. لا تغيّر ترتيبها المكتوب.
- لا تغيّر نص الوصفة أو المقادير أو ترتيبها.
- أعد JSON فقط:
{{"ingredients":[{{"i":0,"segment_id":null}}],"steps":[{{"i":0,"segment_id":null}}]}}

المقادير:
{ingredients}

الخطوات:
{steps}

مقاطع الترجمة المرقمة (اختر أرقامها كما هي):
{captions}
"""

GEMINI_VIDEO_PROMPT = """راجع فيديو YouTube المرفق نفسه من البداية للنهاية. استخرج موضع ظهور/ذكر كل مكوّن وكل خطوة اعتمادًا على الفيديو والصوت، وليس على تخمين أو ترتيب قائمة المقادير.
أعد JSON فقط بالشكل التالي:
{{"ingredients":[{{"i":0,"start_seconds":0,"source_evidence":"اقتباس قصير مطابق لما قيل أو وصف واضح لما ظهر"}}],"steps":[{{"i":0,"start_seconds":0,"source_evidence":"اقتباس قصير مطابق لشرح الخطوة"}}]}}

قواعد إلزامية:
- start_seconds هو عدد صحيح بالثواني محسوب من بداية الفيديو نفسه، وليس رقم الدقيقة فقط ولا توقيتًا تقديريًا من ترتيب الوصفة.
- لكل مكوّن اختر أول لحظة يذكره فيها الشيف بالاسم أو يذكر كميته في المجموعة الخاصة به. لو المكوّن لا يُذكر صوتيًا، استخدم أول لحظة يظهر فيها بوضوح أثناء إضافته أو استخدامه. المكوّن المتكرر في مجموعتين له توقيت مستقل لكل ظهور.
- لكل خطوة اختر بداية تنفيذها الفعلية أو بداية شرحها المباشر، وليس توقيت المكوّنات الموجودة فيها فقط.
- source_evidence لازم يكون دليلًا قصيرًا من الصوت/الفيديو يثبت الاختيار، لا تعيد صياغة نص الوصفة ولا تخترع اقتباسًا.
- افحص التوقيت من شريط الفيديو نفسه. لا تستخدم 0 أو توقيتًا افتراضيًا. لا تخترع ثانية غير متأكد منها؛ استخدم null والدليل فارغًا عند عدم القدرة على تحديدها.
- أعد عنصرًا لكل رقم في القوائم، وبنفس الفهرس i، ولا تحذف أي مكوّن أو خطوة.
- توقيتات الخطوات يجب أن تكون متصاعدة أو متساوية حسب ترتيب الخطوات. لا تغيّر ترتيب الوصفة.
- لا تغيّر أي نص أو مقدار أو وحدة أو خطوة؛ أعد التوقيتات والأدلة فقط.

المقادير (الفهرس يبدأ من صفر):
{ingredients}

الخطوات (الفهرس يبدأ من صفر):
{steps}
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

    # Preserve manually verified and original Gemini extraction timestamps.
    # A source-timed caption match can replace these below.
    preserved = ("manual_verified", "gemini_video", "youtube_caption", "vidiq_transcript")
    for item in new["ingredients"] + new["steps"]:
        if item.get("timestamp_source") not in preserved:
            clear_timestamp(item)

    matched_ingredients = 0
    for index, item in enumerate(new["ingredients"]):
        if item.get("timestamp_source") in ("manual_verified", "gemini_video", "youtube_caption", "vidiq_transcript") and item.get("start_seconds") is not None and str(item.get("source_evidence") or "").strip():
            matched_ingredients += 1
        elif set_segment(item, ingredients_map.get(index), segments):
            matched_ingredients += 1

    matched_steps = 0
    rejected_order = []
    previous = -1
    for index, item in enumerate(new["steps"]):
        if item.get("timestamp_source") in ("manual_verified", "gemini_video", "vidiq_transcript") and item.get("start_seconds") is not None and str(item.get("source_evidence") or "").strip():
            candidate_seconds = item["start_seconds"]
            if candidate_seconds < previous:
                rejected_order.append(index)
            else:
                matched_steps += 1
                previous = candidate_seconds
            continue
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
        "unmatched_ingredients": [i for i, item in enumerate(new["ingredients"])
                                  if item.get("timestamp_source") not in ("youtube_caption","vidiq_transcript","gemini_video","manual_verified") or item.get("start_seconds") is None],
        "unmatched_steps": [i for i, item in enumerate(new["steps"])
                            if item.get("timestamp_source") not in ("youtube_caption","vidiq_transcript","gemini_video","manual_verified") or item.get("start_seconds") is None],
    }
    return new, report

def update_timestamp_review(recipe):
    notes = recipe.get("needs_review", [])
    if not isinstance(notes, list):
        notes = []
    notes = [note for note in notes
             if not (isinstance(note, str) and note.startswith("فيه ") and AUTO_TIMESTAMP_NOTE in note)]
    missing = sum(1 for item in recipe.get("ingredients", []) + recipe.get("steps", [])
                  if item.get("timestamp_source") not in ("youtube_caption","vidiq_transcript","gemini_video","manual_verified")
                  or item.get("start_seconds") is None
                  or not str(item.get("source_evidence") or "").strip())
    if missing:
        notes.append("فيه %d مكوّن/خطوة %s؛ راجعهم قبل النشر." % (missing, AUTO_TIMESTAMP_NOTE))
    recipe["needs_review"] = notes

def strip_timestamp_notes(recipe):
    clone = copy.deepcopy(recipe)
    for item in clone.get("ingredients", []) + clone.get("steps", []):
        clear_timestamp(item)
    clone["needs_review"] = [
        note for note in clone.get("needs_review", [])
        if not (isinstance(note, str) and note.startswith("فيه ") and AUTO_TIMESTAMP_NOTE in note)
    ]
    return clone

def same_except_timestamps(left, right):
    return strip_timestamp_notes(left) == strip_timestamp_notes(right)

def map_recipe(recipe, url, segments):
    response = ex.call_gemini(url, prompt_for(recipe, segments))
    mapping = ex.parse_response(response)
    updated, stats = apply(recipe, mapping, segments)
    if not same_except_timestamps(recipe, updated):
        raise RuntimeError("تغيرت بيانات خارج حقول التوقيت؛ تم رفض التعديل")
    update_timestamp_review(updated)
    return updated, stats

def prompt_for_gemini(recipe):
    ingredients = []
    for index, item in enumerate(recipe.get("ingredients", [])):
        group = item.get("group") or "-"
        ingredients.append("[%d] المجموعة=%s | %s" % (index, group, item.get("name", "")))
    steps = ["[%d] %s" % (index, item.get("text", "")) for index, item in enumerate(recipe.get("steps", []))]
    return GEMINI_VIDEO_PROMPT.format(ingredients="\n".join(ingredients), steps="\n".join(steps))

def collect_gemini(result, key, count):
    out = {}
    for item in result.get(key, []) or []:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("i"))
        except (TypeError, ValueError):
            continue
        seconds = ex.positive_int(item.get("start_seconds"))
        evidence = str(item.get("source_evidence") or "").strip()
        if 0 <= index < count and seconds is not None and seconds <= 36000 and evidence and index not in out:
            out[index] = {"start_seconds": seconds, "source_evidence": evidence[:180]}
    return out

def apply_gemini(recipe, result):
    """Apply second-level timings returned by Gemini after inspecting the actual video."""
    new = copy.deepcopy(recipe)
    trusted = ("youtube_caption", "vidiq_transcript", "gemini_video", "manual_verified")
    for item in new.get("ingredients", []) + new.get("steps", []):
        # Legacy records with a Gemini time and evidence predate timestamp_source.
        if item.get("timestamp_source") is None and item.get("start_seconds") is not None and str(item.get("source_evidence") or "").strip():
            item["timestamp_source"] = "gemini_video"
        elif item.get("timestamp_source") not in trusted:
            clear_timestamp(item)

    ingredient_map = collect_gemini(result, "ingredients", len(new.get("ingredients", [])))
    step_map = collect_gemini(result, "steps", len(new.get("steps", [])))

    matched_ingredients = 0
    for index, item in enumerate(new.get("ingredients", [])):
        if item.get("timestamp_source") in trusted and item.get("start_seconds") is not None and str(item.get("source_evidence") or "").strip():
            matched_ingredients += 1
            continue
        mapped = ingredient_map.get(index)
        if mapped:
            item.update(mapped)
            item["timestamp_source"] = "gemini_video"
            matched_ingredients += 1

    matched_steps = 0
    rejected_order = []
    previous = -1
    for index, item in enumerate(new.get("steps", [])):
        mapped = None
        if item.get("timestamp_source") in trusted and item.get("start_seconds") is not None and str(item.get("source_evidence") or "").strip():
            mapped = {"start_seconds": item["start_seconds"], "source_evidence": item["source_evidence"]}
            source = item.get("timestamp_source")
        else:
            mapped = step_map.get(index)
            source = "gemini_video" if mapped else None
        if not mapped:
            continue
        seconds = mapped["start_seconds"]
        if seconds < previous:
            rejected_order.append(index)
            if source == "gemini_video":
                clear_timestamp(item)
            continue
        if source == "gemini_video":
            item.update(mapped)
            item["timestamp_source"] = "gemini_video"
        matched_steps += 1
        previous = seconds

    valid = ("youtube_caption", "vidiq_transcript", "gemini_video", "manual_verified")
    stats = {
        "ingredients_matched": matched_ingredients,
        "ingredients_total": len(new.get("ingredients", [])),
        "steps_matched": matched_steps,
        "steps_total": len(new.get("steps", [])),
        "steps_rejected_out_of_order": rejected_order,
        "unmatched_ingredients": [i for i, item in enumerate(new.get("ingredients", []))
                                  if item.get("timestamp_source") not in valid or item.get("start_seconds") is None
                                  or not str(item.get("source_evidence") or "").strip()],
        "unmatched_steps": [i for i, item in enumerate(new.get("steps", []))
                            if item.get("timestamp_source") not in valid or item.get("start_seconds") is None
                            or not str(item.get("source_evidence") or "").strip()],
    }
    return new, stats

def map_gemini_video(recipe, url):
    response = ex.parse_response(ex.call_gemini(url, prompt_for_gemini(recipe)))
    updated, stats = apply_gemini(recipe, response)
    if not same_except_timestamps(recipe, updated):
        raise RuntimeError("تغيرت بيانات خارج حقول التوقيت؛ تم رفض التعديل")
    update_timestamp_review(updated)
    return updated, stats

def event_changed_paths():
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path or not Path(event_path).is_file():
        return set()
    try:
        event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    except Exception:
        return set()
    paths = set()
    for commit in event.get("commits", []) or []:
        paths.update(commit.get("added", []) or [])
        paths.update(commit.get("modified", []) or [])
    head_commit = event.get("head_commit") or {}
    paths.update(head_commit.get("added", []) or [])
    paths.update(head_commit.get("modified", []) or [])
    return {str(path) for path in paths}

def requested_ids():
    args = sys.argv[1:]
    if args:
        return set(args)
    env_id = os.environ.get("VIDEO_ID", "").strip()
    if env_id:
        return {env_id}
    if os.environ.get("GITHUB_EVENT_NAME") != "push":
        return set()

    changed_paths = event_changed_paths()
    caption_ids = set()
    for path in changed_paths:
        match = re.fullmatch(r"captions/([A-Za-z0-9_-]{11})\.(?:srt|vtt)", path, re.I)
        if match:
            caption_ids.add(match.group(1))

    refresh_ids = set()
    if "timestamp-refresh.json" in changed_paths:
        request_file = ROOT / "timestamp-refresh.json"
        if request_file.exists():
            try:
                request = json.loads(request_file.read_text(encoding="utf-8"))
                values = request.get("video_ids", []) if isinstance(request, dict) else []
                refresh_ids = {str(value) for value in values
                               if re.fullmatch(r"[A-Za-z0-9_-]{11}", str(value))}
            except Exception:
                refresh_ids = set()
    return caption_ids | refresh_ids

def timestamp_stats(recipe):
    valid = ("youtube_caption", "vidiq_transcript", "gemini_video", "manual_verified")
    ingredients = recipe.get("ingredients", [])
    steps = recipe.get("steps", [])
    missing_ingredients = [i for i, item in enumerate(ingredients)
                           if item.get("timestamp_source") not in valid
                           or item.get("start_seconds") is None
                           or not str(item.get("source_evidence") or "").strip()]
    missing_steps = [i for i, item in enumerate(steps)
                     if item.get("timestamp_source") not in valid
                     or item.get("start_seconds") is None
                     or not str(item.get("source_evidence") or "").strip()]
    rejected_order = []
    previous = -1
    for index, item in enumerate(steps):
        seconds = item.get("start_seconds")
        if item.get("timestamp_source") not in valid or seconds is None:
            continue
        if seconds < previous:
            rejected_order.append(index)
        else:
            previous = seconds
    return {
        "ingredients_matched": len(ingredients) - len(missing_ingredients),
        "ingredients_total": len(ingredients),
        "steps_matched": len(steps) - len(missing_steps),
        "steps_total": len(steps),
        "steps_rejected_out_of_order": rejected_order,
        "unmatched_ingredients": missing_ingredients,
        "unmatched_steps": missing_steps
    }

def timestamps_complete(recipe):
    stats = timestamp_stats(recipe)
    return not stats["unmatched_ingredients"] and not stats["unmatched_steps"] and not stats["steps_rejected_out_of_order"]

def main():
    if not ex.KEY:
        sys.exit("GEMINI_API_KEY مش موجود")
    wanted = requested_ids()
    data = json.loads(DATA.read_text(encoding="utf-8"))
    report = []
    changed_data = False
    changed_drafts = False
    captions_cache = {}
    published_ids = {recipe.get("video_id") for recipe in data.get("recipes", [])
                     if isinstance(recipe, dict) and recipe.get("video_id")}

    def captions_for(video_id, url):
        if video_id not in captions_cache:
            captions_cache[video_id] = fetch_caption_segments(url)
        return captions_cache[video_id]

    def run_one(recipe, video_id, url, recipe_label):
        entry = {"recipe": recipe.get("id"), "title": recipe.get("title"),
                 "video_id": video_id, "location": recipe_label}
        try:
            try:
                caption_data = captions_for(video_id, url)
                segments = caption_data["segments"]
                entry["caption_provider"] = caption_data.get("provider")
                entry["caption_file"] = caption_data.get("caption_file")
                entry["caption_language"] = caption_data.get("language")
                updated, stats = map_recipe(recipe, url, segments)
                entry["timestamp_method"] = "youtube_caption"
                if stats["unmatched_ingredients"] or stats["unmatched_steps"]:
                    print("  -> الترجمة لم تطابق كل العناصر؛ Gemini سيكمل العناصر الناقصة من الفيديو نفسه.")
                    updated, stats = map_gemini_video(updated, url)
                    entry["timestamp_method"] = "youtube_caption+gemini_video"
            except Exception as caption_exc:
                entry["caption_error"] = str(caption_exc)[:400]
                if timestamps_complete(recipe):
                    updated = recipe
                    stats = timestamp_stats(recipe)
                    entry["timestamp_method"] = "existing_gemini_preserved"
                    print("  -> الترجمة غير متاحة؛ تم الاحتفاظ بتوقيتات Gemini الأصلية المكتملة بدون إعادة تخمين.")
                else:
                    print("  -> الترجمة غير متاحة؛ Gemini سيملأ التوقيتات الناقصة فقط ويترك الموجود كما هو.")
                    updated, stats = map_gemini_video(recipe, url)
                    entry["timestamp_method"] = "gemini_video_missing_only"
            entry.update(stats)
            complete = not stats["unmatched_ingredients"] and not stats["unmatched_steps"] and not stats.get("steps_rejected_out_of_order")
            entry["status"] = "synced" if complete else "partial"
            return updated, entry, True
        except Exception as exc:
            entry["status"] = "failed"
            entry["error"] = str(exc)[:600]
            return recipe, entry, False

    # Sync the public recipes first.
    for index, recipe in enumerate(data.get("recipes", [])):
        video_id = recipe.get("video_id")
        if not video_id or (wanted and video_id not in wanted):
            continue
        url = recipe.get("source_url") or "https://www.youtube.com/watch?v=" + video_id
        print("مزامنة وصفة منشورة: %s (%s)" % (recipe.get("title"), video_id))
        updated, entry, fetched = run_one(recipe, video_id, url, "published")
        if fetched and updated != recipe:
            data["recipes"][index] = updated
            changed_data = True
        report.append(entry)
        print("  -> %s | مكونات %s/%s | خطوات %s/%s" % (
            entry["status"], entry.get("ingredients_matched", 0), entry.get("ingredients_total", 0),
            entry.get("steps_matched", 0), entry.get("steps_total", 0)))

    # Sync pending drafts too, so a caption file uploaded with a new recipe can
    # give it the same verified timing process before approval.
    for draft_path in sorted(DRAFTS.glob("*.json")):
        if draft_path.name in ("failures.json", "batch-report.json"):
            continue
        try:
            draft = json.loads(draft_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(draft, dict) or draft.get("status") != "pending_review":
            continue
        video_id = str(draft.get("video_id") or draft_path.stem)
        if video_id in published_ids or (wanted and video_id not in wanted):
            continue
        recipes = draft.get("recipes")
        if not isinstance(recipes, list) or not recipes:
            continue
        url = draft.get("source_url") or "https://www.youtube.com/watch?v=" + video_id
        draft_changed = False
        for index, recipe in enumerate(recipes):
            if not isinstance(recipe, dict):
                continue
            print("مزامنة مسودة: %s (%s)" % (recipe.get("title"), video_id))
            updated, entry, fetched = run_one(recipe, video_id, url, "draft:" + draft_path.name)
            if fetched and updated != recipe:
                recipes[index] = updated
                draft_changed = True
            report.append(entry)
            print("  -> %s | مكونات %s/%s | خطوات %s/%s" % (
                entry["status"], entry.get("ingredients_matched", 0), entry.get("ingredients_total", 0),
                entry.get("steps_matched", 0), entry.get("steps_total", 0)))
        if draft_changed:
            draft["recipes"] = recipes
            ingredient_items = [item for recipe in recipes for item in recipe.get("ingredients", [])]
            step_items = [item for recipe in recipes for item in recipe.get("steps", [])]
            draft["timestamp_coverage"] = {
                "ingredients": [sum(1 for item in ingredient_items if item.get("timestamp_source") in ("youtube_caption","vidiq_transcript","manual_verified") and item.get("start_seconds") is not None), len(ingredient_items)],
                "steps": [sum(1 for item in step_items if item.get("timestamp_source") in ("youtube_caption","vidiq_transcript","manual_verified") and item.get("start_seconds") is not None), len(step_items)]
            }
            draft["timestamp_method"] = "uploaded_caption_file_or_caption_provider"
            draft["timestamp_synced_at"] = now()
            draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            changed_drafts = True

    if changed_data:
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    run_id = re.sub(r"[^A-Za-z0-9_-]", "-", os.environ.get("GITHUB_RUN_ID", "local"))
    report_path = REPORT_DIR / ("backfill-" + run_id + ".json")
    report_path.write_text(json.dumps({"updated_at": now(), "method": "timestamped_caption_alignment",
                                       "results": report}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as stream:
            stream.write("## مزامنة توقيتات الفيديو\n\n")
            for item in report:
                stream.write("- **%s** (%s): %s — مكونات %s/%s، خطوات %s/%s\n" % (
                    item.get("title") or item.get("recipe"), item.get("location"), item.get("status"),
                    item.get("ingredients_matched", 0), item.get("ingredients_total", 0),
                    item.get("steps_matched", 0), item.get("steps_total", 0)))
            if not report:
                stream.write("- لا توجد وصفات تطابق الفيديوهات المطلوبة.\n")

    failures = [item for item in report if item.get("status") != "synced"]
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as stream:
            stream.write("has_failures=" + str(bool(failures)).lower() + "\n")
            stream.write("failed_count=" + str(len(failures)) + "\n")
            stream.write("changed_data=" + str(changed_data).lower() + "\n")
            stream.write("changed_drafts=" + str(changed_drafts).lower() + "\n")

if __name__ == "__main__":
    main()
