#!/usr/bin/env python3
"""
يضيف توقيتات الفيديو (start_seconds) للوصفات المنشورة اللي ناقصها، من غير ما يغيّر أي مقدار أو نص.

- بيكلّم Gemini بالفيديو + قوائم المكونات والخطوات المرقّمة، ويطلب منه التوقيت بس.
- بيكتب في الحقلين start_seconds و source_evidence فقط، ومش بيكتب فوق توقيت موجود.
- بعد التطبيق بيتأكد إن باقي بيانات الوصفة مطابقة تمامًا للأصل قبل الحفظ.
- توقيتات الخطوات لازم تكون متصاعدة؛ أي توقيت يرجع لورا بيتلغي. لو أكتر من 40% اتلغوا، الوصفة بتتخطى.

الاستخدام:  python3 tools/backfill_timestamps.py [VIDEO_ID ...]   (من غير معاملات = كل الوصفات الناقصة)
"""
import copy, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_recipes as ex  # نفس الاتصال بـ Gemini ونفس تحليل الرد

ROOT = ex.ROOT
DATA = ex.DATA
REPORT_DIR = ex.DRAFTS / "reports"
MAX_SECONDS = 36000
TOUCHED = ("start_seconds", "source_evidence")

PROMPT = """أمامك فيديو طبخ ووصفة مكتوبة منه. مهمتك الوحيدة: تحديد اللحظة التي يبدأ فيها الفيديو بذكر أو عرض كل عنصر في القوائم أدناه.
لا تغيّر أي نص، ولا تضف ولا تحذف عناصر، ولا تصحح مقادير.

- start_seconds: عدد صحيح بالثواني من بداية الفيديو، عند اللحظة التي يبدأ فيها المتحدث أو الشاشة بذكر هذا المكوّن (بكميته) أو هذه الخطوة.
- المكوّن المتكرر في أكثر من مجموعة (مثل الملح) له توقيته الخاص في كل مجموعة.
- لا تخمّن: لو العنصر غير مذكور فعليًا في الفيديو اترك start_seconds = null.
- ترتيب الخطوات في الفيديو هو ترتيب القائمة، فتوقيتاتها متصاعدة.
- source_evidence: مقتطف قصير حقيقي (حتى 12 كلمة) من كلام الفيديو عند هذه اللحظة، أو نص فارغ. لا تخترع اقتباسًا.

المكونات:
{ingredients}

الخطوات:
{steps}

أخرج JSON فقط بهذا الشكل (نفس أرقام [i]):
{{"ingredients":[{{"i":0,"start_seconds":null,"source_evidence":""}}],"steps":[{{"i":0,"start_seconds":null,"source_evidence":""}}]}}
"""

def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def prompt_for(recipe):
    ing = []
    for n, i in enumerate(recipe.get("ingredients", [])):
        qty = " ".join(str(x) for x in (i.get("amount"), i.get("unit")) if x not in (None, ""))
        ing.append("[%d] [%s] %s%s" % (n, i.get("group") or "-", i.get("name", ""), (" — " + qty) if qty else ""))
    stp = ["[%d] %s" % (n, s.get("text", "")) for n, s in enumerate(recipe.get("steps", []))]
    return PROMPT.format(ingredients="\n".join(ing), steps="\n".join(stp))

def clean_seconds(value):
    s = ex.positive_int(value)
    return s if s is not None and s <= MAX_SECONDS else None

def collect(result, key, count):
    """i -> (seconds, evidence) بعد تنضيف الرد."""
    out = {}
    for item in result.get(key, []) or []:
        if not isinstance(item, dict): continue
        try: i = int(item.get("i"))
        except (TypeError, ValueError): continue
        if not 0 <= i < count or i in out: continue
        out[i] = (clean_seconds(item.get("start_seconds")), str(item.get("source_evidence") or "").strip()[:180])
    return out

def apply(recipe, result):
    """بيرجع (وصفة جديدة، تقرير). مفيش تعديل غير start_seconds/source_evidence."""
    new = copy.deepcopy(recipe)
    ing_map = collect(result, "ingredients", len(new["ingredients"]))
    stp_map = collect(result, "steps", len(new["steps"]))
    report = {"ingredients_added": 0, "steps_added": 0, "steps_dropped_non_monotonic": 0}

    for i, item in enumerate(new["ingredients"]):
        sec, ev = ing_map.get(i, (None, ""))
        if sec is None or item.get("start_seconds") is not None: continue
        item["start_seconds"] = sec
        if ev and not item.get("source_evidence"): item["source_evidence"] = ev
        report["ingredients_added"] += 1

    # الخطوات: التوقيتات لازم تتصاعد مع ترتيب الفيديو
    last, proposed = -1, 0
    for i, step in enumerate(new["steps"]):
        existing = step.get("start_seconds")
        if existing is not None:
            last = max(last, existing); continue
        sec, ev = stp_map.get(i, (None, ""))
        if sec is None: continue
        proposed += 1
        if sec < last:
            report["steps_dropped_non_monotonic"] += 1; continue
        step["start_seconds"] = sec; last = sec
        if ev and not step.get("source_evidence"): step["source_evidence"] = ev
        report["steps_added"] += 1
    report["unreliable"] = proposed >= 3 and report["steps_dropped_non_monotonic"] / proposed > 0.4
    return new, report

def strip(obj):
    """نسخة بدون الحقلين المسموح تعديلهما، للتأكد إن باقي الوصفة لم يتغير."""
    o = copy.deepcopy(obj)
    for group in ("ingredients", "steps"):
        for item in o.get(group, []):
            for k in TOUCHED: item.pop(k, None)
    return o

def missing(recipe):
    return any(x.get("start_seconds") is None for g in ("ingredients", "steps") for x in recipe.get(g, []))

def main():
    if not ex.KEY: sys.exit("GEMINI_API_KEY مش موجود")
    wanted = set(sys.argv[1:])
    data = json.loads(DATA.read_text(encoding="utf-8"))
    report, changed = [], False
    for idx, recipe in enumerate(data["recipes"]):
        vid = recipe.get("video_id")
        if not vid or (wanted and vid not in wanted) or not missing(recipe): continue
        print("جاري تحديد التوقيتات: %s (%s)" % (recipe.get("id"), vid))
        entry = {"recipe": recipe.get("id"), "video_id": vid}
        try:
            result = ex.parse_response(ex.call_gemini(recipe.get("source_url") or "https://www.youtube.com/watch?v=" + vid, prompt_for(recipe)))
            new, stats = apply(recipe, result)
            entry.update(stats)
            if stats["unreliable"]:
                entry["status"] = "skipped_unreliable"
            elif strip(new) != strip(recipe):
                entry["status"] = "refused_content_changed"   # أمان إضافي، مفروض ماتحصلش
            else:
                data["recipes"][idx] = new; changed = True; entry["status"] = "applied"
                entry["still_missing"] = [sum(1 for x in new[g] if x.get("start_seconds") is None) for g in ("ingredients", "steps")]
        except Exception as exc:
            entry["status"] = "failed"; entry["error"] = str(exc)[:400]
        print("  ->", entry["status"], {k: v for k, v in entry.items() if k not in ("recipe", "video_id", "status")})
        report.append(entry)
    if changed:
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    rid = re.sub(r"[^A-Za-z0-9_-]", "-", os.environ.get("GITHUB_RUN_ID", "local"))
    (REPORT_DIR / ("backfill-" + rid + ".json")).write_text(
        json.dumps({"updated_at": now(), "results": report}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    failed = [e for e in report if e["status"] in ("failed", "refused_content_changed")]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("## إضافة توقيتات الفيديو\n\n")
            for e in report: f.write("- `%s`: **%s**\n" % (e["recipe"], e["status"]))
            if not report: f.write("- كل الوصفات فيها توقيتات بالفعل.\n")
    if failed: sys.exit(1)

if __name__ == "__main__": main()
