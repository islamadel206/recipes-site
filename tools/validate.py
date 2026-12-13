#!/usr/bin/env python3
"""Validate published recipes and, optionally, pending review drafts."""
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "recipes.json"
DRAFT_DIR = ROOT / "drafts"
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

def is_number(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool)

def timestamp_warning(recipe,label):
    """تنبيه (مش خطأ): وصفة من فيديو وفيها مكونات/خطوات من غير توقيت."""
    if not isinstance(recipe,dict) or not recipe.get("video_id"): return None
    ing = [i for i in recipe.get("ingredients",[]) if isinstance(i,dict)]
    stp = [x for x in recipe.get("steps",[]) if isinstance(x,dict)]
    mi = sum(1 for item in ing if item.get("timestamp_source") not in ("youtube_caption","manual_verified") or item.get("start_seconds") is None)
    ms = sum(1 for item in stp if item.get("timestamp_source") not in ("youtube_caption","manual_verified") or item.get("start_seconds") is None)
    if mi or ms: return label + ": توقيتات غير موثقة/ناقصة: " + str(mi) + " من " + str(len(ing)) + " مكوّن، " + str(ms) + " من " + str(len(stp)) + " خطوة"
    return None

COATING_WORDS = ("بقسماط","كرسبي","كورن فليكس","بانكو","فتات خبز","خلطة تغليف","دقيق للتغليف","نشا للتغليف")
def coating_issues(recipe,label):
    """يتأكد من وجود مجموعة تغليف ومرحلة تغليف فعلية، مش مجرد تجهيز الخلطة."""
    if not isinstance(recipe,dict): return []
    ingredients = [i for i in recipe.get("ingredients",[]) if isinstance(i,dict)]
    steps = [s for s in recipe.get("steps",[]) if isinstance(s,dict)]
    has_group = any("التغليف" in str(i.get("group","")) for i in ingredients)
    has_explicit_coating = any(any(word in str(i.get("name","")) for word in COATING_WORDS) for i in ingredients)
    has_coating_action = any(
        any(word in str(s.get("text","")) for word in ("غلف","تغليف","غطي الفراخ","غطي الدجاج"))
        for s in steps
    )
    has_generic_coating = any(
        str(i.get("name","")).strip() in ("دقيق","نشا") and
        ("تغليف" in str(i.get("group","")) or "تغليف" in str(i.get("note","")) or has_coating_action)
        for i in ingredients
    )
    has_coating = has_group or has_explicit_coating or has_generic_coating
    if not has_coating: return []
    issues = []
    if not has_group:
        issues.append(label + ": فيه مكونات تغليف لكن مفيش مجموعة مقادير باسم «التغليف».")
    has_dedicated_stage = any(
        "تغليف" in str(step.get("section","")) and "تجهيز" not in str(step.get("section",""))
        for step in steps
    )
    if not has_dedicated_stage:
        issues.append(label + ": لازم يكون فيه مرحلة مستقلة لتغليف الأكل في الخطوات (مش مرحلة تجهيز خلطة التغليف بس).")
    return issues

def timestamp_order_issues(recipe,label):
    """توقيتات الخطوات لازم تمشي مع ترتيبها في الفيديو، مع السماح بتوقيتات متساوية."""
    if not isinstance(recipe,dict): return []
    issues,previous = [],None
    for index,step in enumerate(recipe.get("steps",[]),1):
        if not isinstance(step,dict): continue
        seconds = step.get("start_seconds")
        if step.get("timestamp_source") not in ("youtube_caption","manual_verified"): continue
        if not is_number(seconds) or seconds < 0 or not float(seconds).is_integer(): continue
        if previous is not None and seconds < previous:
            issues.append(label + " / الخطوة " + str(index) + ": توقيت الفيديو رجع للخلف؛ راجع start_seconds مقارنة بالخطوة السابقة.")
        previous = seconds
    return issues

def timestamp_evidence_warning(recipe,label):
    """تنبيه لو فيه توقيت محفوظ من غير دليل نصي يساعد على مراجعته."""
    if not isinstance(recipe,dict) or not recipe.get("video_id"): return None
    items = [item for key in ("ingredients","steps") for item in recipe.get(key,[]) if isinstance(item,dict)]
    missing = sum(1 for item in items if item.get("start_seconds") is not None and (
        item.get("timestamp_source") not in ("youtube_caption","manual_verified") or
        not str(item.get("source_evidence") or "").strip() or
        (item.get("timestamp_source") == "youtube_caption" and not isinstance(item.get("timestamp_segment_id"), int))
    ))
    if missing:
        return label + ": فيه " + str(missing) + " توقيت من غير source_evidence."
    return None

def validate_recipe(recipe,label,errors):
    if not isinstance(recipe,dict):
        errors.append(label + ": الوصفة يجب أن تكون كائن JSON"); return
    for key in ("id","title","summary","category","difficulty","ingredients","steps"):
        if key not in recipe: errors.append(label + ": حقل مفقود: " + key)
    rid = str(recipe.get("id") or "")
    if not ID_RE.fullmatch(rid): errors.append(label + ": id غير صالح")
    for key in ("title","summary","category"):
        if not isinstance(recipe.get(key),str) or not recipe.get(key,"").strip():
            errors.append(label + ": " + key + " فارغ أو ليس نصًا")
    for key in ("prep_min","cook_min","servings"):
        value = recipe.get(key)
        if value is not None and (not is_number(value) or value < 0 or not float(value).is_integer()):
            errors.append(label + ": " + key + " يجب أن يكون عددًا صحيحًا أو null")
    if recipe.get("servings") is not None and recipe["servings"] < 1:
        errors.append(label + ": servings يجب أن يكون 1 أو أكثر أو null")
    if "yield_label" in recipe and (not isinstance(recipe["yield_label"],str) or not recipe["yield_label"].strip()):
        errors.append(label + ": yield_label لازم يكون نصًا واضحًا أو يتشال من الوصفة.")

    ingredients = recipe.get("ingredients")
    if not isinstance(ingredients,list) or not ingredients:
        errors.append(label + ": لا توجد قائمة مقادير"); ingredients = []
    for n,item in enumerate(ingredients,1):
        where = label + " / المكوّن " + str(n)
        if not isinstance(item,dict): errors.append(where + ": صيغة غير صحيحة"); continue
        if not isinstance(item.get("name"),str) or not item.get("name","").strip(): errors.append(where + ": الاسم مفقود")
        if not isinstance(item.get("unit"),str): errors.append(where + ": الوحدة يجب أن تكون نصًا")
        amount = item.get("amount")
        if amount is not None and (not is_number(amount) or amount <= 0): errors.append(where + ": المقدار يجب أن يكون رقمًا موجبًا أو null")
        seconds = item.get("start_seconds")
        if seconds is not None and (not is_number(seconds) or seconds < 0 or not float(seconds).is_integer() or seconds > 36000):
            errors.append(where + ": start_seconds غير صالح")
        source = item.get("timestamp_source")
        if source is not None and source not in ("youtube_caption","manual_verified"):
            errors.append(where + ": timestamp_source غير معروف")
        if source == "youtube_caption":
            if not isinstance(item.get("timestamp_segment_id"), int) or not str(item.get("source_evidence") or "").strip():
                errors.append(where + ": توقيت الترجمة لازم يكون له segment_id ودليل نصي")
        elif source == "manual_verified":
            if not str(item.get("source_evidence") or "").strip():
                errors.append(where + ": التوقيت اليدوي لازم يكون له دليل مراجعة")
        elif item.get("timestamp_segment_id") is not None:
            errors.append(where + ": timestamp_segment_id موجود من غير مصدر توقيت موثق")
        if item.get("source_evidence") is not None and not isinstance(item.get("source_evidence"),str):
            errors.append(where + ": source_evidence يجب أن يكون نصًا")

    steps = recipe.get("steps")
    if not isinstance(steps,list) or not steps: errors.append(label + ": لا توجد خطوات"); steps = []
    for n,step in enumerate(steps,1):
        where = label + " / الخطوة " + str(n)
        if not isinstance(step,dict): errors.append(where + ": صيغة غير صحيحة"); continue
        if not isinstance(step.get("text"),str) or not step.get("text","").strip(): errors.append(where + ": نص الخطوة مفقود")
        if bool(step.get("choice")) != bool(step.get("option")): errors.append(where + ": choice و option يجب أن يظهرا معًا")
        minimum,maximum = step.get("timer_min"),step.get("timer_max")
        for key,value in (("timer_min",minimum),("timer_max",maximum)):
            if value is not None and (not is_number(value) or value <= 0 or not float(value).is_integer() or value > 10080):
                errors.append(where + ": " + key + " غير صالح")
        if maximum is not None and minimum is not None and maximum < minimum: errors.append(where + ": timer_max أصغر من timer_min")
        seconds = step.get("start_seconds")
        if seconds is not None and (not is_number(seconds) or seconds < 0 or not float(seconds).is_integer() or seconds > 36000):
            errors.append(where + ": start_seconds غير صالح")
        source = step.get("timestamp_source")
        if source is not None and source not in ("youtube_caption","manual_verified"):
            errors.append(where + ": timestamp_source غير معروف")
        if source == "youtube_caption":
            if not isinstance(step.get("timestamp_segment_id"), int) or not str(step.get("source_evidence") or "").strip():
                errors.append(where + ": توقيت الترجمة لازم يكون له segment_id ودليل نصي")
        elif source == "manual_verified":
            if not str(step.get("source_evidence") or "").strip():
                errors.append(where + ": التوقيت اليدوي لازم يكون له دليل مراجعة")
        elif step.get("timestamp_segment_id") is not None:
            errors.append(where + ": timestamp_segment_id موجود من غير مصدر توقيت موثق")
        if step.get("source_evidence") is not None and not isinstance(step.get("source_evidence"),str):
            errors.append(where + ": source_evidence يجب أن يكون نصًا")

    errors.extend(timestamp_order_issues(recipe,label))
    errors.extend(coating_issues(recipe,label))
    for key in ("tags","equipment","variations","tips","needs_review"):
        if key in recipe and not isinstance(recipe[key],list): errors.append(label + ": " + key + " يجب أن يكون قائمة")
    ingredient_groups = {item.get("group") for item in ingredients if isinstance(item,dict) and item.get("group")}
    for n,step in enumerate(steps,1):
        if isinstance(step,dict) and step.get("uses_group"):
            if not isinstance(step["uses_group"],str) or step["uses_group"] not in ingredient_groups:
                errors.append(label + " / الخطوة " + str(n) + ": uses_group لازم يطابق مجموعة موجودة في المقادير")
    if recipe.get("source_url") and not str(recipe["source_url"]).startswith(("https://www.youtube.com/", "https://youtube.com/", "https://youtu.be/")):
        errors.append(label + ": source_url ليس رابط YouTube صالحًا")
    if recipe.get("video_id") and not re.fullmatch(r"[A-Za-z0-9_-]{11}",str(recipe["video_id"])):
        errors.append(label + ": video_id غير صالح")
    if recipe.get("video_id") and recipe.get("source_url"):
        match = re.search(r"(?:v=|youtu\\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})",str(recipe["source_url"]))
        if match and match.group(1) != recipe["video_id"]:
            errors.append(label + ": video_id لا يطابق الفيديو الموجود في source_url.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-drafts",action="store_true")
    args = parser.parse_args()
    errors = []; warnings = []
    try: data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except Exception as exc: sys.exit("تعذر قراءة ملف الوصفات: " + str(exc))
    if not isinstance(data,dict) or not isinstance(data.get("recipes"),list): sys.exit("صيغة recipes.json غير صالحة")
    seen = set()
    published_video_ids = {r.get("video_id") for r in data["recipes"] if isinstance(r,dict)}
    for n,recipe in enumerate(data["recipes"],1):
        rid = str(recipe.get("id") or "?") if isinstance(recipe,dict) else "?"
        validate_recipe(recipe,"منشور #" + str(n) + " (" + rid + ")",errors)
        for w in (timestamp_warning(recipe,"منشور (" + rid + ")"), timestamp_evidence_warning(recipe,"منشور (" + rid + ")")):
            if w: warnings.append(w)
        if rid in seen: errors.append(rid + ": id مكرر في المكتبة المنشورة")
        seen.add(rid)

    draft_total = 0
    if args.include_drafts:
        for path in sorted(DRAFT_DIR.glob("*.json")):
            if path.name in ("failures.json","batch-report.json") or path.stem in published_video_ids:
                continue
            try: draft = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc: errors.append(path.name + ": JSON غير صالح: " + str(exc)); continue
            if isinstance(draft,list): recipes = draft
            elif isinstance(draft,dict):
                if draft.get("status") != "pending_review": errors.append(path.name + ": الحالة ليست pending_review")
                recipes = draft.get("recipes",[])
            else: errors.append(path.name + ": تنسيق المسودة غير صالح"); continue
            if not isinstance(recipes,list) or not recipes: errors.append(path.name + ": لا توجد وصفات"); continue
            local = set()
            for n,recipe in enumerate(recipes,1):
                rid = str(recipe.get("id") or "?") if isinstance(recipe,dict) else "?"
                validate_recipe(recipe,"مسودة " + path.name + " #" + str(n),errors)
                for w in (timestamp_warning(recipe,"مسودة " + path.name + " (" + rid + ")"), timestamp_evidence_warning(recipe,"مسودة " + path.name + " (" + rid + ")")):
                    if w: warnings.append(w)
                if rid in local: errors.append(path.name + ": id مكرر داخل المسودة " + rid)
                local.add(rid)
            draft_total += len(recipes)
    if errors:
        print("\n".join(errors)); sys.exit(1)
    for w in warnings: print("تنبيه — " + w)
    print("OK — " + str(len(data["recipes"])) + " وصفة منشورة سليمة" +
        ("، و" + str(draft_total) + " وصفة مسودة سليمة" if args.include_drafts else ""))

if __name__ == "__main__": main()
