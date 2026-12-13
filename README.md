# موقع الوصفات

موقع ثابت (HTML/CSS/JS) بالعربي. كل الوصفات في ملف واحد: `data/recipes.json`.

## الشغل مع الفيديوهات
1. حط اللينكات في `links.txt` (لينك في كل سطر).
2. على جهازك: `pip install yt-dlp` ثم `python tools/fetch_videos.py links.txt`
3. هيطلع مجلد `out/` (العنوان والوصف والترجمة). ارفعه لـ Claude.
4. Claude يحوّلها لوصفات في `data/recipes.json`، والمقادير غير الواضحة بتتحط في `needs_review`.
5. `python tools/validate.py` يفحص الملف، وأي push على `main` بينشر الموقع تلقائيًا (GitHub Pages).

## تشغيل محلي
`python -m http.server 8000` ثم افتح http://localhost:8000

## شكل الوصفة
`id, title, summary, category, prep_min, cook_min, servings, difficulty, source_url, ingredients[{name, amount, unit, note}], steps[{text, timer_min}], tips[], needs_review[]`
