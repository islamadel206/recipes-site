#!/usr/bin/env python3
"""Extract YouTube cooking videos into review-only recipe drafts."""
import json, os, re, sys, time
from datetime import datetime, timezone
from pathlib import Path
import requests
from timestamp_alignment import fetch_caption_segments, format_caption_context

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "recipes.json"
DRAFTS = ROOT / "drafts"
FAILURES = DRAFTS / "failures.json"
RUN_ID = re.sub(r"[^A-Za-z0-9_-]", "-", os.environ.get("GITHUB_RUN_ID", str(int(time.time()))))
REPORT = DRAFTS / "reports" / ("run-" + RUN_ID + ".json")
MODEL = os.environ.get("GEMINI_MODEL") or "gemini-3.8-flash"
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
KEY = os.environ.get("GEMINI_API_KEY", "")

PROMPT = """حلّل فيديو الطبخ والصوت والنص الظاهر وأخرج JSON فقط:
{
 "recipes":[{
  "id":"english-kebab-case","title":"اسم الأكلة","summary":"وصف موجز","category":"تصنيف عربي",
  "tags":[],"prep_min":null,"cook_min":null,"servings":null,"yield_label":"","difficulty":"سهل/متوسط/صعب/غير محدد",
  "equipment":[],
  "ingredients":[{"group":"المجموعة","name":"المكون","amount":null,"unit":"الوحدة كما قيلت","note":"",
   "caption_segment_id":null,"start_seconds":null,"source_evidence":""}],
  "steps":[{"section":"المرحلة","text":"الخطوة بالترتيب","uses_group":"اسم مجموعة المقادير المستخدمة كما هي، أو اتركه فارغًا","timer_min":null,"timer_max":null,
   "caption_segment_id":null,"start_seconds":null,"source_evidence":"","choice":"","option":""}],
  "tips":[],"variations":[],"storage":"","serving_tip":"","needs_review":[]
 }],
 "error":""
}

قواعد صارمة:
- اكتب باللهجة المصرية الطبيعية البسيطة، بجمل قصيرة ومباشرة، من غير فصحى رسمية أو حشو.
- لا تكرر مكونات التتبيلة أو الخلطة في كل خطوة. اذكرها مرة في المقادير، وبعدها قل مثلًا: "ضيف الفراخ للتتبيلة اللي جهزناها".
- استخدم uses_group لربط الخطوة باسم مجموعة المقادير كما هو مكتوب حرفيًا في group، ولا تخترع اسم مجموعة غير موجود.
- لا تخمّن مقدارًا أو وحدة أو مكوّنًا أو زمنًا أو عدد حصص. servings معناها عدد الأشخاص فقط؛ إن لم يذكر الفيديو عدد الأشخاص صراحة فالقيمة null.
- yield_label معناها ناتج الوصفة بالوحدات (مثل «بيتزتين» أو «رغيفين»)، اكتبها فقط لو العدد واضح من الفيديو، وما تستخدمهاش بدل عدد الأشخاص.
- المقدار غير المؤكد amount=null مع بيان سبب الالتباس في needs_review. لا تحوّل حسب الذوق/الحاجة إلى رقم.
- لو أرفقت أسفل التعليمات قائمة مقاطع ترجمة مرقمة: استخدم caption_segment_id فقط من القائمة، ولا تكتب start_seconds بنفسك. اختَر بداية ذكر المكوّن أو بداية شرح الخطوة، ولا تختَر مقطعًا لمجرد قربه الزمني. المكون المتكرر في مجموعات مختلفة له مقطع مستقل.
- لو لم تُرفق قائمة ترجمة: راجع فيديو YouTube نفسه واكتب start_seconds بالثواني من بداية الفيديو، ومعه source_evidence كاقتباس قصير مطابق للصوت أو وصف واضح للحظة ظهور المكوّن/تنفيذ الخطوة. لا تعتمد على ترتيب الوصفة ولا تخترع توقيتًا عند عدم التأكد؛ اتركه null عندها.
- أعد توقيتًا لكل مكوّن ولكل خطوة قدر الإمكان. توقيتات الخطوات لازم تكون متصاعدة أو متساوية حسب ترتيب التنفيذ في الفيديو.
- عند وجود ترجمة، النظام يحوّل segment_id إلى ثانية البداية وينقل نص الترجمة إلى source_evidence. عند عدم وجودها، يحتفظ النظام بالثواني والدليل اللذين استخرجهما Gemini من الفيديو.
- timer_min/max فقط عند وجود وقت صريح. احتفظ بالوحدات والكميات كما وردت، ولا تحوّلها.
- أسماء المجموعات والمراحل لازم تستخدم مفردات ثابتة كلما انطبقت، عشان كل الوصفات تبان بنفس الشكل. المجموعات: "التتبيلة"، "خليط البيض"، "التغليف" (أي خلطة جافة بتتغلف بيها الحاجة: بقسماط/دقيق/نشا/كرسبي/كورن فليكس)، "العجينة"، "الحشو"، "الصوص"، "للقلي" أو "للتسوية"، "التزيين"، "للتقديم". المراحل: "التتبيل"، "تجهيز التغليف"، "تغليف ..." (مثل "تغليف الفراخ")، "القلي" أو "التسوية"، "التقديم". لو الوصفة فيها تغليف (بقسماط أو دقيق أو نشا) لازم يكون فيها مجموعة مقادير اسمها "التغليف" ومرحلة تغليف مستقلة في الخطوات، حتى لو الفيديو سمّاها "تتبيلة جافة" أو "خلطة البانيه". استخدم أسماء الفيديو نفسها لأي مجموعة مالهاش مفردة ثابتة.
- رتّب الخطوات مثل الفيديو. استخدم choice وoption للبدائل الحقيقية فقط.
- لا تضف معلومات من معرفتك العامة. إذا كان الفيديو غير مفهوم أو ليس طبخًا، أعد recipes فارغة وerror واضحًا.
- لو الفيديو فيه عدة وصفات، أعدها كلها.
"""

def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def video_id(url):
    match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", url)
    return match.group(1) if match else None

def call_gemini(url, prompt=None):
    if not KEY:
        raise RuntimeError("GEMINI_API_KEY غير موجود")
    body = {"model": MODEL, "input": [{"type":"text","text":prompt or PROMPT},{"type":"video","uri":url}]}
    last_error = None
    for attempt in range(4):
        try:
            response = requests.post(ENDPOINT,json=body,timeout=900,
                headers={"x-goog-api-key":KEY,"Content-Type":"application/json"})
            if response.status_code in (429,500,502,503,504):
                last_error = "HTTP " + str(response.status_code) + ": " + response.text[:300]
                wait = 15 * (attempt + 1)
                print("إعادة المحاولة بعد " + str(wait) + " ثانية")
                time.sleep(wait)
                continue
            if response.status_code != 200:
                raise RuntimeError("Gemini HTTP " + str(response.status_code) + ": " + response.text[:500])
            return response.json()
        except (requests.RequestException,ValueError) as exc:
            last_error = str(exc)
            if attempt < 3:
                time.sleep(15 * (attempt + 1))
    raise RuntimeError(last_error or "تعذر الاتصال بخدمة استخراج الفيديو")

def collect_text(obj, out):
    if isinstance(obj,dict):
        for key,value in obj.items():
            if key in ("text","output_text") and isinstance(value,str): out.append(value)
            else: collect_text(value,out)
    elif isinstance(obj,list):
        for value in obj: collect_text(value,out)

def parse_response(response):
    texts = []
    collect_text(response,texts)
    blob = re.sub(r"\`\`\`(?:json)?","","\n".join(texts),flags=re.I).strip()
    start,end = blob.find("{"),blob.rfind("}")
    if start < 0 or end < start: raise ValueError("رد Gemini لا يحتوي على JSON")
    result = json.loads(blob[start:end+1])
    if not isinstance(result,dict): raise ValueError("صيغة الرد غير متوقعة")
    return result

def positive_int(value):
    if value is None or isinstance(value,bool): return None
    try:
        number = float(value)
        return int(number) if number >= 0 and number.is_integer() else None
    except (TypeError,ValueError): return None

def amount_value(value):
    if value is None or isinstance(value,bool): return None
    try:
        number = float(value)
        if number <= 0: return None
        return int(number) if number.is_integer() else round(number,6)
    except (TypeError,ValueError): return None

def caption_fields(raw, caption_segments):
    if not isinstance(raw, dict) or not caption_segments:
        return {}
    segment_id = positive_int(raw.get("caption_segment_id"))
    if segment_id is None or segment_id >= len(caption_segments):
        return {}
    segment = caption_segments[segment_id]
    if segment.get("id") != segment_id:
        return {}
    return {"start_seconds": int(segment["start_seconds"]),
            "timestamp_source": "youtube_caption",
            "timestamp_segment_id": segment_id,
            "source_evidence": str(segment.get("text") or "")[:180]}

def gemini_video_fields(raw):
    if not isinstance(raw, dict):
        return {}
    seconds = positive_int(raw.get("start_seconds"))
    evidence = str(raw.get("source_evidence") or "").strip()
    if seconds is None or seconds > 36000 or not evidence:
        return {}
    return {"start_seconds": seconds, "timestamp_source": "gemini_video",
            "source_evidence": evidence[:180]}

def normalize_recipe(src,vid,url,used_ids,caption_segments=None):
    if not isinstance(src,dict): raise ValueError("عنصر وصفة غير صالح")
    slug = re.sub(r"[^a-z0-9]+","-",str(src.get("id","")).lower()).strip("-") or "recipe"
    rid = slug
    if rid in used_ids: rid = slug + "-" + vid[:5].lower()
    suffix = 2
    while rid in used_ids:
        rid = slug + "-" + vid[:5].lower() + "-" + str(suffix)
        suffix += 1
    used_ids.add(rid)

    ingredients = []
    for raw in src.get("ingredients",[]):
        if not isinstance(raw,dict): continue
        name = str(raw.get("name") or "").strip()
        if not name: continue
        item = {"name":name,"amount":amount_value(raw.get("amount")),"unit":str(raw.get("unit") or "").strip()}
        for key in ("group","note"):
            if str(raw.get(key) or "").strip(): item[key] = str(raw[key]).strip()
        item.update(caption_fields(raw, caption_segments) if caption_segments else gemini_video_fields(raw))
        ingredients.append(item)

    steps = []
    for raw in src.get("steps",[]):
        if isinstance(raw,dict): text = str(raw.get("text") or "").strip()
        else: text,raw = str(raw or "").strip(),{}
        if not text: continue
        step = {"text":text}
        for key in ("section","choice","option","uses_group"):
            if str(raw.get(key) or "").strip(): step[key] = str(raw[key]).strip()
        if bool(step.get("choice")) != bool(step.get("option")):
            step.pop("choice",None); step.pop("option",None)
        minimum,maximum = positive_int(raw.get("timer_min")),positive_int(raw.get("timer_max"))
        if minimum is not None and 0 < minimum <= 10080: step["timer_min"] = minimum
        if maximum is not None and 0 < maximum <= 10080 and (minimum is None or maximum >= minimum): step["timer_max"] = maximum
        step.update(caption_fields(raw, caption_segments) if caption_segments else gemini_video_fields(raw))
        steps.append(step)

    review = [str(x).strip() for x in src.get("needs_review",[]) if str(x).strip()]
    missing_timestamps = sum(1 for item in ingredients + steps
                             if item.get("timestamp_source") not in ("youtube_caption","gemini_video","manual_verified") or not str(item.get("source_evidence") or "").strip())
    if missing_timestamps:
        review.append("فيه %d مكوّن/خطوة من غير توقيت متزامن موثق؛ راجعهم قبل النشر." % missing_timestamps)
    recipe = {
        "id":rid,"title":str(src.get("title") or "").strip(),"summary":str(src.get("summary") or "").strip(),
        "category":str(src.get("category") or "متنوعة").strip() or "متنوعة",
        "prep_min":positive_int(src.get("prep_min")),"cook_min":positive_int(src.get("cook_min")),
        "servings":positive_int(src.get("servings")),"difficulty":str(src.get("difficulty") or "غير محدد").strip(),
        "source_url":url,"video_id":vid,"ingredients":ingredients,"steps":steps,
        "tags":[str(x).strip() for x in src.get("tags",[]) if str(x).strip()],
        "equipment":[str(x).strip() for x in src.get("equipment",[]) if str(x).strip()],
        "tips":[str(x).strip() for x in src.get("tips",[]) if str(x).strip()],
        "variations":[str(x).strip() for x in src.get("variations",[]) if str(x).strip()],
        "needs_review":review
    }
    for key in ("storage","serving_tip","yield_label"):
        if str(src.get(key) or "").strip(): recipe[key] = str(src[key]).strip()
    if not recipe["title"] or not recipe["summary"]: raise ValueError("الوصفة ناقصها الاسم أو الوصف")
    if not ingredients or not steps: raise ValueError("الوصفة لا تحتوي على مقادير وخطوات")
    return recipe

def timestamp_coverage(recipes):
    """كم مكوّن/خطوة له توقيت في الفيديو (للتقارير والتنبيه)."""
    ing = [i for r in recipes for i in r.get("ingredients",[])]
    stp = [x for r in recipes for x in r.get("steps",[])]
    return {"ingredients":[sum(1 for i in ing if i.get("timestamp_source") in ("youtube_caption","gemini_video","manual_verified") and i.get("start_seconds") is not None),len(ing)],
            "steps":[sum(1 for x in stp if x.get("timestamp_source") in ("youtube_caption","gemini_video","manual_verified") and x.get("start_seconds") is not None),len(stp)]}

def read_failures():
    if not FAILURES.exists(): return {}
    try: raw = json.loads(FAILURES.read_text(encoding="utf-8"))
    except Exception: return {}
    if not isinstance(raw,dict): return {}
    converted = {}
    for key,value in raw.items():
        if isinstance(value,dict):
            record = value
        else:
            record = {"video_id":video_id(key),"url":key,"error":str(value),"attempts":1,"updated_at":now()}
        # توحيد مفاتيح سجل الإصدارات القديمة (التي كانت تستخدم الرابط) إلى video_id.
        canonical_key = record.get("video_id") or key
        converted[canonical_key] = record
    return converted

def write_outputs(failed,pending):
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output,"a",encoding="utf-8") as f:
            f.write("has_failures=" + str(bool(failed)).lower() + "\n")
            f.write("failed_count=" + str(failed) + "\n")
            f.write("pending_count=" + str(pending) + "\n")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary,"a",encoding="utf-8") as f:
            f.write("## تقرير استخراج الوصفات\n\n")
            f.write("- مسودات جديدة: **" + str(pending) + "**\n")
            f.write("- روابط فاشلة: **" + str(failed) + "**\n")
            f.write("- لم يتم نشر أي وصفة تلقائيًا.\n")

def main():
    if not KEY: sys.exit("GEMINI_API_KEY مش موجود في GitHub Secrets")
    DRAFTS.mkdir(parents=True,exist_ok=True)
    data = json.loads(DATA.read_text(encoding="utf-8"))
    links = []
    for line in (ROOT / "links.txt").read_text(encoding="utf-8").splitlines():
        value = line.strip()
        if value and not value.startswith("#") and value not in links: links.append(value)
    published = {r.get("video_id") for r in data.get("recipes",[]) if r.get("video_id")}
    pending = set()
    for path in DRAFTS.glob("*.json"):
        if path.name in ("failures.json","batch-report.json"): continue
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(item,dict) and item.get("status") == "pending_review":
                pending.add(str(item.get("video_id") or path.stem))
        except Exception: continue
    failures = read_failures()
    # لا تترك فشلًا قديمًا عالقًا بعد حذف الرابط أو تصحيحه في links.txt.
    active_video_ids = {video_id(url) for url in links if video_id(url)}
    for failure_key, record in list(failures.items()):
        if failure_key.startswith("invalid-"):
            try:
                position = int(failure_key.split("-", 1)[1]) - 1
            except ValueError:
                position = -1
            still_invalid = 0 <= position < len(links) and video_id(links[position]) is None
            if not still_invalid:
                failures.pop(failure_key, None)
        else:
            failed_video_id = record.get("video_id") if isinstance(record, dict) else None
            failed_video_id = failed_video_id or failure_key
            if failed_video_id not in active_video_ids:
                failures.pop(failure_key, None)
    new_drafts = skipped = attempted = 0
    used_ids = {r.get("id") for r in data.get("recipes",[])}
    for index,url in enumerate(links,1):
        vid = video_id(url)
        if not vid:
            key = "invalid-" + str(index)
            old = failures.get(key,{})
            failures[key] = {"video_id":None,"url":url,"error":"رابط YouTube غير صالح أو لا يتضمن معرّف فيديو واضح.",
                "attempts":int(old.get("attempts",0))+1,"updated_at":now()}
            print("رابط غير صالح: " + url)
            continue
        if vid in published or vid in pending:
            skipped += 1
            print("موجود بالفعل أو ينتظر المراجعة: " + vid)
            continue
        attempted += 1
        print("جاري تحليل الفيديو: " + vid)
        try:
            caption_data = None
            try:
                caption_data = fetch_caption_segments(url)
                caption_segments = caption_data["segments"]
                print("تم تحميل %d مقطع ترجمة من %s (%s)." % (
                    len(caption_segments), caption_data.get("provider"),
                    caption_data.get("language") or "لغة غير محددة"))
            except Exception as caption_exc:
                caption_segments = []
                print("تنبيه: لا توجد ترجمة مؤقتة موثوقة: " + str(caption_exc)[:220])
            prompt = PROMPT
            if caption_segments:
                prompt += "\n\nمقاطع الترجمة المؤقتة المرقمة. استخدم أرقام [id] فقط في caption_segment_id:\n" + format_caption_context(caption_segments)
            parsed = parse_response(call_gemini(url,prompt))
            items = parsed.get("recipes",[])
            if not isinstance(items,list) or not items: raise ValueError(str(parsed.get("error") or "لم يتم العثور على وصفة"))
            recipes = [normalize_recipe(item,vid,url,used_ids,caption_segments) for item in items]
            coverage = timestamp_coverage(recipes)
            envelope = {"schema_version":2,"status":"pending_review","video_id":vid,"source_url":url,
                "model":MODEL,"created_at":now(),"timestamp_coverage":coverage,
                "timestamp_method":"youtube_caption_segments" if caption_segments else "gemini_video",
                "caption_provider":caption_data.get("provider") if caption_data else None,
                "caption_language":caption_data.get("language") if caption_data else None,
                "recipes":recipes}
            print("تغطية التوقيتات: مكونات " + "/".join(map(str,coverage["ingredients"])) +
                  "، خطوات " + "/".join(map(str,coverage["steps"])))
            (DRAFTS / (vid + ".json")).write_text(json.dumps(envelope,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            failures.pop(vid,None); pending.add(vid); new_drafts += 1
            print("تم إنشاء مسودة للمراجعة: " + str(len(recipes)) + " وصفة")
        except Exception as exc:
            old = failures.get(vid,{})
            failures[vid] = {"video_id":vid,"url":url,"error":str(exc)[:700],
                "attempts":int(old.get("attempts",0))+1,"updated_at":now()}
            print("فشل: " + str(exc)[:300])
    if failures: FAILURES.write_text(json.dumps(failures,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    else: FAILURES.unlink(missing_ok=True)
    REPORT.parent.mkdir(parents=True,exist_ok=True)
    REPORT.write_text(json.dumps({"run_id":RUN_ID,"updated_at":now(),"links_count":len(links),"attempted":attempted,
        "new_drafts":new_drafts,"skipped_existing_or_pending":skipped,"failed":len(failures),
        "pending_total":len(pending)},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    write_outputs(len(failures),new_drafts)
    print("\nانتهى الاستخراج: " + str(new_drafts) + " مسودة جديدة، " + str(len(failures)) +
        " فشل محفوظ، " + str(skipped) + " تخطّي.")
    print("إعادة التشغيل ستعيد محاولة الروابط الفاشلة وتتخطى المسودات الموجودة. لم يتم تعديل ملف النشر.")

if __name__ == "__main__": main()
