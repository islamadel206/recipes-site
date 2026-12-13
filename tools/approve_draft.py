#!/usr/bin/env python3
"""Manually approve or reject an extracted video draft."""
import argparse, json, re, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRAFTS = ROOT / "drafts"
DATA = ROOT / "data" / "recipes.json"

TIMESTAMP_SOURCES = ("youtube_caption", "gemini_video", "manual_verified")

def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--video-id",required=True)
    parser.add_argument("--decision",choices=("approve","reject"),required=True)
    parser.add_argument("--reason",default="")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}",args.video_id): sys.exit("video_id يجب أن يكون 11 حرفًا صالحًا.")
    path = DRAFTS / (args.video_id + ".json")
    if not path.exists(): sys.exit("المسودة غير موجودة: " + str(path.relative_to(ROOT)))
    draft = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(draft,dict) or draft.get("status") != "pending_review":
        sys.exit("الملف ليس مسودة في حالة pending_review.")
    recipes = draft.get("recipes")
    if not isinstance(recipes,list) or not recipes: sys.exit("المسودة لا تحتوي على وصفات.")

    if args.decision == "reject":
        draft["status"] = "rejected"
        draft["rejected_at"] = now()
        draft["rejection_reason"] = args.reason.strip()
        destination = DRAFTS / "rejected" / (args.video_id + ".json")
        destination.parent.mkdir(parents=True,exist_ok=True)
        destination.write_text(json.dumps(draft,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        path.unlink()
        print("تم رفض المسودة وأرشفتها في " + str(destination.relative_to(ROOT)))
        return

    unresolved = []
    for recipe in recipes:
        if not isinstance(recipe,dict): sys.exit("المسودة تحتوي على وصفة غير سليمة.")
        title = str(recipe.get("title") or recipe.get("id"))
        for note in recipe.get("needs_review",[]): unresolved.append(title + ": " + str(note))
        for group in ("ingredients", "steps"):
            for index, item in enumerate(recipe.get(group, []), 1):
                if item.get("timestamp_source") not in TIMESTAMP_SOURCES or item.get("start_seconds") is None:
                    unresolved.append("%s: %s رقم %d محتاج توقيت متراجع من الفيديو." % (title, "المكوّن" if group == "ingredients" else "الخطوة", index))
                elif not str(item.get("source_evidence") or "").strip():
                    unresolved.append("%s: %s رقم %d ناقصه دليل التوقيت." % (title, "المكوّن" if group == "ingredients" else "الخطوة", index))
    if unresolved:
        print("لا يمكن الاعتماد قبل حل نقاط المراجعة في ملف المسودة:")
        for note in unresolved: print("- " + note)
        sys.exit(1)

    data = json.loads(DATA.read_text(encoding="utf-8"))
    published = data.get("recipes",[])
    ids = {r.get("id") for r in published}
    videos = {r.get("video_id") for r in published if r.get("video_id")}
    if args.video_id in videos:
        sys.exit("هذا الفيديو لديه وصفة منشورة بالفعل؛ تم منع النشر المكرر.")
    conflicts = [r.get("id") for r in recipes if r.get("id") in ids]
    if conflicts: sys.exit("معرّفات موجودة بالفعل في المكتبة: " + ", ".join(conflicts))
    approved_at = now()
    for recipe in recipes:
        recipe["review_status"] = "approved"
        recipe["approved_at"] = approved_at
        published.append(recipe)
    data["recipes"] = published
    DATA.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    draft["status"] = "approved"
    draft["approved_at"] = approved_at
    archive = DRAFTS / "approved" / (args.video_id + ".json")
    archive.parent.mkdir(parents=True,exist_ok=True)
    archive.write_text(json.dumps(draft,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    path.unlink()
    print("تم نشر " + str(len(recipes)) + " وصفة وأرشفة ملف المراجعة.")

if __name__ == "__main__": main()
