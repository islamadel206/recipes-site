#!/usr/bin/env python3
"""فحص data/recipes.json قبل النشر: بيتأكد إن كل وصفة كاملة ومفيش id مكرر."""
import json
import sys
from pathlib import Path

data = json.loads((Path(__file__).parent.parent / "data" / "recipes.json").read_text(encoding="utf-8"))
errors, seen = [], set()
REQUIRED = ["id", "title", "summary", "category", "prep_min", "cook_min", "servings", "difficulty", "ingredients", "steps"]
for r in data["recipes"]:
    rid = r.get("id", "?")
    for k in REQUIRED:
        if k not in r:
            errors.append(f"{rid}: ناقص الحقل {k}")
    if rid in seen:
        errors.append(f"{rid}: id مكرر")
    seen.add(rid)
    if not r.get("ingredients"):
        errors.append(f"{rid}: مفيش مقادير")
    if not r.get("steps"):
        errors.append(f"{rid}: مفيش خطوات")
    for i in r.get("ingredients", []):
        if "name" not in i or "unit" not in i:
            errors.append(f"{rid}: مكوّن ناقص name/unit: {i}")
    for n, st in enumerate(r.get("steps", []), 1):
        if bool(st.get("choice")) != bool(st.get("option")):
            errors.append(f"{rid}: الخطوة {n} لازم يكون فيها choice و option مع بعض")
        if st.get("timer_max") and st.get("timer_max") < st.get("timer_min", 0):
            errors.append(f"{rid}: الخطوة {n} timer_max أصغر من timer_min")
    for k in ("tags", "equipment", "variations", "tips", "needs_review"):
        if k in r and not isinstance(r[k], list):
            errors.append(f"{rid}: الحقل {k} لازم يكون قائمة")
if errors:
    print("\n".join(errors))
    sys.exit(1)
print(f"OK — {len(data['recipes'])} وصفة سليمة")
