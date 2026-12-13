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
    mi = sum(1 for i in ing if i.get("start_seconds") is None)
    ms = sum(1 for x in stp if x.get("start_seconds") is None)
    if mi or ms: return label + ": من غير توقيت: " + str(mi) + " من " + str(len(ing)) + " مكوّن، " + str(ms) + " من " + str(len(stp)) + " خطوة"
    return None

COATING_WORDS = ("بقسماط","كرسبي","بانيه","بانية","كورن فليكس","كورن فليكس")
def coating_warning(recipe,label):
    """تنبيه: فيه مكونات تغليف (بقسماط/كرسبي...) من غير مجموعة اسمها «التغليف»."""
    if not isinstance(recipe,dict): return None
    ing = [i for i in recipe.get("ingredients",[]) if isinstance(i,dict)]
    has_coating = any(any(w in str(i.get("name","")) for w in COATING_WORDS) for i in ing)
    has_group = any("التغليف" in str(i.get("group","")) for i in ing)
    if has_coating and not has_group: return label + ": فيه مكونات تغليف (بقسماط/كرسبي) من غير مجموعة اسمها «التغليف»"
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
        if step.get("source_evidence") is not None and not isinstance(step.get("source_evidence"),str):
            errors.append(where + ": source_evidence يجب أن يكون نصًا")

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
        for w in (timestamp_warning(recipe,"منشور (" + rid + ")"), coating_warning(recipe,"منشور (" + rid + ")")):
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
                for w in (timestamp_warning(recipe,"مسودة " + path.name + " (" + rid + ")"), coating_warning(recipe,"مسودة " + path.name + " (" + rid + ")")):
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
