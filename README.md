# موقع الوصفات

موقع ثابت (HTML/CSS/JS) بالعربي. كل الوصفات في `data/recipes.json`، ومنشور على GitHub Pages.

## إضافة وصفات من فيديوهات (كله تلقائي على GitHub، مفيش حاجة على جهازك)
1. **مرة واحدة:** اعمل مفتاح مجاني من https://aistudio.google.com/apikey، وضيفه في المستودع:
   Settings ← Secrets and variables ← Actions ← New repository secret، الاسم `GEMINI_API_KEY`.
2. حط لينكات يوتيوب في `links.txt` (لينك في كل سطر) واعمل Commit من موقع GitHub.
3. الـ workflow "Extract recipes from videos" بيشتغل لوحده: Gemini يسمع الفيديو ويطلع الوصفة، وتتضاف في `data/recipes.json`، والموقع يتحدّث.
   (ممكن تشغّله يدويًا من تبويب Actions.)
4. أي حاجة مش واضحة في الفيديو بتظهر في صندوق "للمراجعة" في صفحة الوصفة. راجعها مع الفيديو وعدّل الملف.

الفيديوهات لازم تكون **عامة** (مش خاصة ولا غير مدرجة). لو فيديو فشل، السبب في `drafts/failures.json`.

## تشغيل محلي (اختياري)
`python -m http.server 8000` ثم افتح http://localhost:8000

## شكل الوصفة
`id, title, summary, category, prep_min, cook_min, servings, difficulty, source_url, video_id, ingredients[{group, name, amount, unit, note}], steps[{section, choice, option, text, timer_min, timer_max}], tags[], equipment[], tips[], variations[], storage, serving_tip, needs_review[]`
