# قواعد مشروع مطبخنا

## الهدف
استخراج وصفات دقيقة من فيديوهات YouTube عبر Gemini وGitHub Actions ثم مراجعتها قبل نشرها في موقع GitHub Pages.

## قواعد لا تقبل التنازل
- الدقة أهم من الاكتمال. ممنوع تخمين مقدار أو وحدة أو مكوّن أو زمن أو عدد حصص.
- إذا لم يذكر الفيديو مدة التحضير أو الطهي أو عدد الحصص صراحة، اترك الحقل null. لا تقدّرها من حجم الطبق أو سياق الفيديو.
- amount:null للمقادير غير المحددة، مع ملاحظة واضحة في needs_review إذا كان هناك التباس حقيقي.
- إذا كان المقدار حسب الذوق أو الحاجة، اتركه كما ورد ولا تحوّله إلى رقم.
- لا تخترع start_seconds أو source_evidence. التوقيت فقط عند معرفة موضع المعلومة داخل الفيديو بثقة؛ خلاف ذلك null أو فارغ.
- احتفظ بوحدات الفيديو نفسها. لا تحوّل الوحدات ولا تجمع المكونات المكررة من مجموعات مختلفة.
- ترتيب الخطوات مطابق للفيديو. البدائل الحقيقية فقط تستخدم choice وoption.
- أي نص أو مقدار غير واضح يبقى ضمن needs_review ولا يجوز اعتماد المسودة حتى تتم مراجعته.

## دورة النشر
1. links.txt قائمة إدخال الفيديوهات.
2. tools/extract_recipes.py ينشئ drafts/{video_id}.json بالحالة pending_review فقط.
3. الاستخراج لا يكتب مطلقًا في data/recipes.json.
4. المراجع يعدّل المسودة ويتحقق من needs_review قبل اعتمادها.
5. tools/approve_draft.py ينشر المسودة فقط بعد قرار Workflow يدوي والتحقق من خلو needs_review.
6. data/recipes.json يحتوي الوصفات المعتمدة المنشورة فقط.
7. لا تحذف بيانات منشورة أو تستبدلها لمجرد وصول مسودة أحدث.

## الحقول
- الوصفة: id,title,summary,category,prep_min,cook_min,servings,difficulty,source_url,video_id,ingredients,steps,needs_review.
- المكوّن: name,amount,unit مع الحقول الاختيارية group,note,start_seconds,source_evidence.
- الخطوة: text مع section,choice,option,timer_min,timer_max,start_seconds,source_evidence.
- prep_min,cook_min,servings,amount,timer_min,timer_max,start_seconds تقبل null عند غياب الدليل.

## التقارير وإعادة المحاولة
- drafts/failures.json يحفظ فشل كل رابط وعدد مرات المحاولة.
- عند إعادة تشغيل الاستخراج، أعد محاولة الفاشل فقط من دون تكرار المنشور أو المسودة المعلّقة.
- drafts/batch-report.json وملخص Actions يوضحان نتائج الدفعة.

## قبل أي نشر
نفّذ python3 tools/validate.py. وللتحقق من المسودات أيضًا استخدم python3 tools/validate.py --include-drafts.
