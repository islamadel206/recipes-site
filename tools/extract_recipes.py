#!/usr/bin/env python3
"""
يحوّل فيديوهات يوتيوب (من links.txt) إلى وصفات في data/recipes.json باستخدام Gemini.
بيتشغل تلقائيًا من GitHub Actions. محتاج متغير البيئة GEMINI_API_KEY.

القواعد (نفس CLAUDE.md): الدقة أهم من الاكتمال، ممنوع التخمين، وأي حاجة مش واضحة بتتكتب في needs_review.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "recipes.json"
DRAFTS = ROOT / "drafts"
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
KEY = os.environ.get("GEMINI_API_KEY", "")

PROMPT = """أنت بتستخرج وصفات طبخ من فيديو. اسمع الفيديو واقرأ أي نص بيظهر فيه بعناية، وارجع JSON فقط (من غير أي شرح ولا علامات ```).

الشكل المطلوب:
{"recipes":[{
 "id":"english-kebab-case-short",
 "title":"اسم الأكلة بالعربي",
 "summary":"جملة أو جملتين تصف الأكلة",
 "category":"تصنيف عربي قصير (مثل: أرز ومعكرونة، لحوم، دجاج، سمك، شوربة، حلويات، مخبوزات، سلطات، مشروبات)",
 "tags":["كلمات مفتاحية قصيرة: طريقة الطهي، النكهة، المناسبة... (3 إلى 6)"],
 "prep_min":عدد صحيح,
 "cook_min":عدد صحيح,
 "servings":عدد صحيح,
 "difficulty":"سهل أو متوسط أو صعب",
 "equipment":["أدوات مذكورة في الفيديو فقط"],
 "ingredients":[{"group":"اسم المجموعة","name":"اسم المكوّن بدون ذكر المجموعة","amount":رقم أو null,"unit":"كوب/ملعقة كبيرة/ملعقة صغيرة/جرام/كيلو/مل/لتر/حبة/فص/حسب الذوق/...","note":"اختياري"}],
 "steps":[{"section":"اسم القسم","text":"خطوة واحدة واضحة","timer_min":رقم اختياري,"timer_max":رقم اختياري}],
 "tips":["نصائح قالها صاحب الفيديو"],
 "variations":["تنويعات أو بدائل ذكرها صاحب الفيديو للوصفة نفسها"],
 "storage":"طريقة التخزين لو ذُكرت، وإلا اتركها فارغة",
 "serving_tip":"طريقة التقديم لو ذُكرت، وإلا اتركها فارغة",
 "needs_review":["أي حاجة مش واضحة أو مش متأكد منها"]
}]}

التمييز بين الأجزاء (مهم جدًا):
- المكونات: لازم كل مكوّن يكون في "group" يوضح استخدامه، مثل: "التتبيلة"، "الحشو"، "الصلصة"، "العجينة"، "خليط البيض"، "خليط التغطية"، "التزيين"، "للقلي"، "للتقديم". لو الوصفة بسيطة وبمجموعة واحدة، سيب group فاضي لكل المكونات.
- اسم المكوّن يكون نظيف: "ملح" مش "ملح للتتبيلة". لو نفس المكوّن (مثل الملح) بيدخل في أكتر من مجموعة، كرره في كل مجموعة بكميته الخاصة.
- الخطوات: قسّمها بـ "section" بنفس أسماء أجزاء الوصفة (مثل: "التتبيل"، "تجهيز العجينة"، "التغطية"، "التسوية"، "التقديم"). الخطوات المتتالية في نفس القسم تاخد نفس الاسم.
- لو الفيديو بيقدم طريقتين بديلتين لنفس المرحلة (مثل قلي أو فرن، أو طريقة تقليدية وطريقة سريعة)، اجعل كل خطوة من خطواتها فيها "choice":"اسم المرحلة" (مثل "طريقة التسوية") و"option":"اسم البديل" (مثل "بالقلي")، وتبقى خطواتها متتالية. الخطوات اللي بدون choice بتتنفذ كلها دايمًا.
- لو الوقت مدى (مثل 4 إلى 7 دقائق): timer_min=4 و timer_max=7.

قواعد صارمة:
- المقادير لازم تكون بالظبط زي ما قالها أو كتبها صاحب الفيديو، بنفس الوحدات. ممنوع تخمن أو تضيف مكوّن أو كمية ما اتذكرتش.
- لو كمية أو وقت مش واضح أو مذكور بشكل غامض: حط amount = null (أو سيب timer_min) واكتب السبب في needs_review.
- الخطوات بنفس ترتيب الفيديو، كل خطوة جملة واضحة بالعربي الفصيح المبسط.
- لو prep_min أو cook_min أو servings مش مذكورين: قدّرهم من الفيديو وسجل في needs_review إنها تقديرية.
- لو الفيديو فيه أكتر من وصفة، ارجع كل واحدة في مصفوفة recipes.
- لو الفيديو مش وصفة طبخ أو ماقدرتش تفهمه: ارجع {"recipes":[],"error":"السبب"}.
"""


def call_gemini(url: str) -> str:
    body = {
        "model": MODEL,
        "input": [
            {"type": "text", "text": PROMPT},
            {"type": "video", "uri": url},
        ],
    }
    for attempt in range(4):
        r = requests.post(ENDPOINT, json=body, timeout=900,
                          headers={"x-goog-api-key": KEY, "Content-Type": "application/json"})
        if r.status_code in (429, 500, 502, 503, 504):
            wait = 20 * (attempt + 1)
            print(f"   HTTP {r.status_code}، إعادة المحاولة بعد {wait}ث")
            time.sleep(wait)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
        return json.dumps(r.json(), ensure_ascii=False)
    raise RuntimeError("فشلت كل المحاولات")


def collect_text(obj, out):
    """بيجمع كل قيم الحقول 'text' / 'output_text' من الرد مهما كان شكله."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("text", "output_text") and isinstance(v, str):
                out.append(v)
            else:
                collect_text(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_text(v, out)


def parse_recipes(raw_response: str) -> dict:
    texts = []
    collect_text(json.loads(raw_response), texts)
    blob = "\n".join(texts)
    blob = re.sub(r"```(?:json)?", "", blob)
    start, end = blob.find("{"), blob.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("مفيش JSON في رد Gemini: " + blob[:300])
    return json.loads(blob[start:end + 1])


def num(v, default=0):
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return default


def normalize(r: dict, vid: str, url: str, existing_ids: set) -> dict:
    slug = re.sub(r"[^a-z0-9]+", "-", str(r.get("id", "")).lower()).strip("-") or "recipe"
    rid = slug if slug not in existing_ids else f"{slug}-{vid[:5].lower()}"
    ings = []
    for i in r.get("ingredients", []):
        amount = i.get("amount")
        try:
            amount = None if amount is None else float(amount)
            if amount is not None and amount.is_integer():
                amount = int(amount)
        except (TypeError, ValueError):
            amount = None
        item = {"name": str(i.get("name", "")).strip(), "amount": amount, "unit": str(i.get("unit") or "").strip()}
        if str(i.get("group") or "").strip():
            item["group"] = str(i["group"]).strip()
        if i.get("note"):
            item["note"] = str(i["note"]).strip()
        if item["name"]:
            ings.append(item)
    steps = []
    for s in r.get("steps", []):
        text = (s.get("text") if isinstance(s, dict) else str(s)) or ""
        if text.strip():
            step = {"text": text.strip()}
            if isinstance(s, dict):
                if str(s.get("section") or "").strip():
                    step["section"] = str(s["section"]).strip()
                if str(s.get("choice") or "").strip() and str(s.get("option") or "").strip():
                    step["choice"] = str(s["choice"]).strip()
                    step["option"] = str(s["option"]).strip()
                if s.get("timer_min"):
                    step["timer_min"] = num(s["timer_min"])
                if s.get("timer_max") and num(s["timer_max"]) > step.get("timer_min", 0):
                    step["timer_max"] = num(s["timer_max"])
            steps.append(step)
    rec = {
        "id": rid,
        "title": str(r.get("title", "")).strip(),
        "summary": str(r.get("summary", "")).strip(),
        "category": str(r.get("category", "متنوعة")).strip() or "متنوعة",
        "prep_min": num(r.get("prep_min")),
        "cook_min": num(r.get("cook_min")),
        "servings": max(1, num(r.get("servings"), 4)),
        "difficulty": str(r.get("difficulty", "متوسط")).strip() or "متوسط",
        "source_url": url,
        "video_id": vid,
        "ingredients": ings,
        "steps": steps,
        "tags": [str(t).strip() for t in r.get("tags", []) if str(t).strip()],
        "equipment": [str(t).strip() for t in r.get("equipment", []) if str(t).strip()],
        "tips": [str(t) for t in r.get("tips", []) if str(t).strip()],
        "variations": [str(t) for t in r.get("variations", []) if str(t).strip()],
        "needs_review": [str(t) for t in r.get("needs_review", []) if str(t).strip()],
    }
    for k in ("storage", "serving_tip"):
        if str(r.get(k) or "").strip():
            rec[k] = str(r[k]).strip()
    return rec


def video_id(url: str):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([\w-]{11})", url)
    return m.group(1) if m else None


def main():
    if not KEY:
        sys.exit("GEMINI_API_KEY مش موجود. ضيفه في Settings > Secrets and variables > Actions.")
    DRAFTS.mkdir(exist_ok=True)
    data = json.loads(DATA.read_text(encoding="utf-8"))
    links = [l.strip() for l in (ROOT / "links.txt").read_text(encoding="utf-8").splitlines()
             if l.strip() and not l.startswith("#")]
    done_vids = {r.get("video_id") for r in data["recipes"]}
    failures = {}
    added = 0
    for n, url in enumerate(links, 1):
        vid = video_id(url)
        if not vid:
            print(f"[{n}/{len(links)}] لينك غير صالح: {url}")
            continue
        if vid in done_vids or (DRAFTS / f"{vid}.json").exists():
            print(f"[{n}/{len(links)}] موجود بالفعل: {vid}")
            continue
        print(f"[{n}/{len(links)}] جاري المعالجة: {url}")
        try:
            raw = call_gemini(url)
            (DRAFTS / f"{vid}.raw.json").write_text(raw, encoding="utf-8")
            parsed = parse_recipes(raw)
            recipes = parsed.get("recipes", [])
            if not recipes:
                raise ValueError(parsed.get("error", "مفيش وصفة في الفيديو"))
            ids = {r["id"] for r in data["recipes"]}
            for r in recipes:
                rec = normalize(r, vid, url, ids)
                if not rec["ingredients"] or not rec["steps"]:
                    raise ValueError(f"وصفة ناقصة (مقادير أو خطوات): {rec['title']}")
                data["recipes"].append(rec)
                ids.add(rec["id"])
                added += 1
            (DRAFTS / f"{vid}.json").write_text(json.dumps(recipes, ensure_ascii=False, indent=2), encoding="utf-8")
            (DRAFTS / f"{vid}.raw.json").unlink(missing_ok=True)
        except Exception as e:
            print(f"   فشل: {str(e)[:300]}")
            failures[url] = str(e)[:500]

    if added:
        data["recipes"] = [r for r in data["recipes"] if not r.get("sample")]
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fpath = DRAFTS / "failures.json"
    if failures:
        fpath.write_text(json.dumps(failures, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        fpath.unlink(missing_ok=True)
    print(f"\nاتضافت {added} وصفة، وفشل {len(failures)} فيديو.")
    if failures and not added:
        sys.exit(1)


if __name__ == "__main__":
    main()
