(async function () {
  "use strict";
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
  const number = (v) => v == null || v === "" ? null : (Number.isFinite(Number(v)) ? Number(v) : null);
  const toAr = (v, digits) => Number(v).toLocaleString("ar-EG", { maximumFractionDigits: digits == null ? 3 : digits });
  const FRACTIONS = [[0.125,"⅛"],[0.25,"¼"],[0.375,"⅜"],[0.5,"½"],[0.625,"⅝"],[0.75,"¾"],[0.875,"⅞"],[1/3,"⅓"],[2/3,"⅔"]];
  function fmt(v) {
    if (!Number.isFinite(v)) return "";
    const integer = Math.round(v);
    if (Math.abs(v - integer) < 0.00001) return toAr(integer, 0);
    const whole = Math.floor(v), fraction = v - whole;
    const match = FRACTIONS.find((x) => Math.abs(fraction - x[0]) < 0.00001);
    if (match) return (whole ? toAr(whole, 0) + " و" : "") + match[1];
    return toAr(v, 4);
  }
  const dur = (m) => {
    if (!Number.isFinite(m) || m < 0) return "غير محدد";
    if (m < 60) return toAr(m) + " دقيقة";
    const h = Math.floor(m / 60), rest = m % 60;
    const label = h === 1 ? "ساعة" : h === 2 ? "ساعتان" : h <= 10 ? toAr(h, 0) + " ساعات" : toAr(h, 0) + " ساعة";
    return rest ? label + " و" + toAr(rest) + " دقيقة" : label;
  };
  const sourceUrl = (r, seconds) => {
    if (!r.video_id || number(seconds) == null || seconds < 0) return "";
    return "https://www.youtube.com/watch?v=" + encodeURIComponent(r.video_id) + "&t=" + Math.floor(seconds) + "s";
  };
  const thumbnail = (r) => r.video_id ? "https://i.ytimg.com/vi/" + encodeURIComponent(r.video_id) + "/hqdefault.jpg" : "";

  let data;
  try {
    const response = await fetch("data/recipes.json", { cache: "no-cache" });
    if (!response.ok) throw new Error("HTTP " + response.status);
    data = await response.json();
    if (!data || !Array.isArray(data.recipes)) throw new Error("Invalid recipe data");
  } catch (_) {
    document.body.insertAdjacentHTML("beforeend", '<p class="empty">تعذّر تحميل مكتبة الوصفات. حاول تحديث الصفحة بعد قليل.</p>');
    return;
  }
  document.querySelectorAll("[data-site-name]").forEach((el) => { el.textContent = data.site.name || "مطبخنا"; });
  document.querySelectorAll("[data-site-tagline]").forEach((el) => { el.textContent = data.site.tagline || "وصفات بخطوات واضحة"; });

  const themeButton = document.getElementById("theme-toggle");
  if (themeButton) {
    try {
      const saved = localStorage.getItem("recipes-theme");
      if (saved === "dark" || saved === "light") document.documentElement.setAttribute("data-theme", saved);
    } catch (_) {}
    const updateLabel = () => {
      const dark = document.documentElement.getAttribute("data-theme") === "dark" ||
        (!document.documentElement.hasAttribute("data-theme") && window.matchMedia("(prefers-color-scheme: dark)").matches);
      themeButton.textContent = dark ? "☀ الوضع الفاتح" : "☾ الوضع الداكن";
    };
    updateLabel();
    themeButton.addEventListener("click", () => {
      const dark = document.documentElement.getAttribute("data-theme") === "dark" ||
        (!document.documentElement.hasAttribute("data-theme") && window.matchMedia("(prefers-color-scheme: dark)").matches);
      const next = dark ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      try { localStorage.setItem("recipes-theme", next); } catch (_) {}
      updateLabel();
    });
  }

  const list = document.getElementById("list");
  if (list) {
    const search = document.getElementById("search");
    const chips = document.getElementById("chips");
    const sort = document.getElementById("sort");
    const count = document.getElementById("recipe-count");
    const recipes = data.recipes.filter((r) => r && r.id && r.title);
    const categories = ["الكل"].concat(Array.from(new Set(recipes.map((r) => r.category).filter(Boolean))).sort((a,b) => a.localeCompare(b,"ar")));
    let category = "الكل";
    chips.innerHTML = categories.map((c) => '<button class="chip" type="button" aria-pressed="' + (c === category) +
      '" data-category="' + esc(c) + '">' + esc(c) + "</button>").join("");

    function render() {
      const q = (search.value || "").trim().toLocaleLowerCase("ar");
      let rows = recipes.filter((r) => {
        const text = [r.title,r.summary,r.category,(r.tags || []).join(" "),(r.ingredients || []).map((i) => i.name).join(" ")].join(" ").toLocaleLowerCase("ar");
        return (category === "الكل" || r.category === category) && (!q || text.includes(q));
      });
      const mode = sort ? sort.value : "title";
      rows.sort((a,b) => {
        if (mode === "duration") {
          const av = number(a.prep_min) == null || number(a.cook_min) == null ? Infinity : a.prep_min + a.cook_min;
          const bv = number(b.prep_min) == null || number(b.cook_min) == null ? Infinity : b.prep_min + b.cook_min;
          return av - bv || a.title.localeCompare(b.title,"ar");
        }
        if (mode === "category") return String(a.category || "").localeCompare(String(b.category || ""),"ar") || a.title.localeCompare(b.title,"ar");
        return a.title.localeCompare(b.title,"ar");
      });
      if (count) count.textContent = toAr(rows.length,0) + " وصفة";
      list.innerHTML = rows.length ? rows.map((r) => {
        const image = thumbnail(r);
        const prep = number(r.prep_min), cook = number(r.cook_min), servings = number(r.servings);
        const total = prep != null && cook != null ? toAr(prep + cook,0) + " دقيقة" : "الوقت غير محدد";
        const yieldText = servings != null ? toAr(servings,0) + " أشخاص" : "الحصص غير محددة";
        return '<a class="recipe-card" href="recipe.html?id=' + encodeURIComponent(r.id) + '">' +
          '<div class="recipe-card-image' + (image ? "" : " no-image") + '">' +
          (image ? '<img loading="lazy" src="' + esc(image) + '" alt="صورة من فيديو ' + esc(r.title) +
            '" onerror="this.remove();this.parentNode.classList.add(\'no-image\')">' : "") +
          '<span class="tag">' + esc(r.category || "متنوعة") + "</span></div>" +
          '<div class="recipe-card-body"><h2>' + esc(r.title) + "</h2><p>" + esc(r.summary) + "</p>" +
          '<div class="meta"><span>⏱ ' + total + '</span><span>🍽 ' + yieldText + '</span><span>' + esc(r.difficulty || "—") + "</span></div>" +
          ((r.tags || []).length ? '<div class="mini-tags">' + r.tags.slice(0,4).map((t) => "<span>#" + esc(t) + "</span>").join("") + "</div>" : "") +
          "</div></a>";
      }).join("") : '<div class="empty-state"><span>🍲</span><h2>مفيش وصفات مطابقة</h2><p>جرّب كلمة بحث مختلفة أو اختار تصنيف تاني.</p></div>';
    }
    search.addEventListener("input", render);
    if (sort) sort.addEventListener("change", render);
    chips.addEventListener("click", (e) => {
      const button = e.target.closest("[data-category]");
      if (!button) return;
      category = button.dataset.category;
      chips.querySelectorAll(".chip").forEach((el) => el.setAttribute("aria-pressed", String(el === button)));
      render();
    });
    render();
    return;
  }

  const root = document.getElementById("recipe");
  if (!root) return;
  const id = new URLSearchParams(location.search).get("id");
  const recipe = data.recipes.find((r) => r.id === id);
  if (!recipe) {
    root.innerHTML = '<div class="empty-state"><span>🥣</span><h2>الوصفة غير موجودة</h2><a class="chip" href="index.html">العودة للمكتبة</a></div>';
    return;
  }
  document.title = recipe.title + " | " + (data.site.name || "مطبخنا");
  const baseServings = number(recipe.servings);
  let servings = baseServings;
  const canScale = baseServings != null && baseServings > 0;
  const done = new Set();
  const selected = {};
  const jsonLd = {
    "@context":"https://schema.org","@type":"Recipe",name:recipe.title,description:recipe.summary,
    recipeCategory:recipe.category,inLanguage:"ar",keywords:(recipe.tags || []).join(", "),
    recipeIngredient:(recipe.ingredients || []).map((i) => [i.amount == null ? "" : i.amount,i.unit,i.name].filter(Boolean).join(" ")),
    recipeInstructions:(recipe.steps || []).map((s) => ({"@type":"HowToStep",text:s.text}))
  };
  if (baseServings != null) jsonLd.recipeYield = String(baseServings);
  if (number(recipe.prep_min) != null) jsonLd.prepTime = "PT" + recipe.prep_min + "M";
  if (number(recipe.cook_min) != null) jsonLd.cookTime = "PT" + recipe.cook_min + "M";
  if (number(recipe.prep_min) != null && number(recipe.cook_min) != null) jsonLd.totalTime = "PT" + (recipe.prep_min + recipe.cook_min) + "M";
  const ld = document.createElement("script");
  ld.type = "application/ld+json"; ld.textContent = JSON.stringify(jsonLd); document.head.appendChild(ld);

  function sourceDetails(item) {
    const url = sourceUrl(recipe,item.start_seconds);
    return (url ? '<a class="source-time" href="' + esc(url) + '" target="_blank" rel="noopener">راجع موضع المعلومة بالفيديو ↗</a>' : "") +
      (item.source_evidence ? '<small class="evidence-text">' + esc(item.source_evidence) + "</small>" : "");
  }
  function ingredientsHTML(factor) {
    const groups = new Map();
    (recipe.ingredients || []).forEach((i) => {
      const key = i.group || "";
      if (!groups.has(key)) groups.set(key,[]);
      groups.get(key).push(i);
    });
    const hasGroups = Array.from(groups.keys()).some(Boolean);
    return Array.from(groups.entries()).map(([group,items]) =>
      '<article class="card2"><header class="card2-h"><h3>' + esc(group || (hasGroups ? "مكونات أخرى" : "المقادير")) +
      '</h3><span class="count">' + toAr(items.length,0) + "</span></header><ul class=\"ing\">" +
      items.map((i) => {
        const amount = i.amount == null ? "" : fmt(i.amount * factor) + (i.unit ? " " : "");
        return "<li><div class=\"ingredient-name\"><span>" + esc(i.name) + (i.note ? ' <small>(' + esc(i.note) + ")</small>" : "") +
          "</span>" + sourceDetails(i) + "</div><span class=\"q\">" + esc(amount + (i.unit || "")) + "</span></li>";
      }).join("") + "</ul></article>"
    ).join("");
  }
  function stepCards() {
    const cards = [];
    (recipe.steps || []).forEach((raw,index) => {
      const step = Object.assign({},raw,{index});
      const last = cards[cards.length-1];
      if (step.choice) {
        if (last && last.type === "choice" && last.title === step.choice) {
          if (!last.options[step.option]) last.options[step.option] = [];
          last.options[step.option].push(step);
        } else {
          const options = {}; options[step.option || "طريقة أخرى"] = [step];
          cards.push({type:"choice",title:step.choice,options});
        }
      } else {
        const section = step.section || "";
        if (last && last.type === "section" && last.title === section) last.steps.push(step);
        else cards.push({type:"section",title:section,steps:[step]});
      }
    });
    let stage = 0, visibleNumber = 0;
    const renderStep = (s) => {
      visibleNumber++;
      const checked = done.has(s.index);
      const time = number(s.timer_min) == null ? "" :
        (number(s.timer_max) != null && s.timer_max !== s.timer_min ? dur(s.timer_min) + " إلى " + dur(s.timer_max) : dur(s.timer_min));
      const url = sourceUrl(recipe,s.start_seconds);
      return '<li data-step="' + s.index + '" class="' + (checked ? "done" : "") +
        '" tabindex="0" role="checkbox" aria-checked="' + checked + '"><span class="num">' +
        (checked ? "✓" : toAr(visibleNumber,0)) + '</span><div class="step-content"><span>' + esc(s.text) + "</span>" +
        (time ? '<small class="timer">⏲ ' + esc(time) + "</small>" : "") +
        (url ? '<a class="source-time" href="' + esc(url) + '" target="_blank" rel="noopener">شاهد هذه الخطوة في الفيديو ↗</a>' : "") +
        (s.source_evidence ? '<small class="evidence-text">' + esc(s.source_evidence) + "</small>" : "") +
        "</div></li>";
    };
    return cards.map((card) => {
      stage++;
      if (card.type === "choice") {
        const names = Object.keys(card.options);
        const current = selected[card.title] && card.options[selected[card.title]] ? selected[card.title] : names[0];
        return '<article class="card2 choice"><header class="card2-h"><span class="stage">' + toAr(stage,0) +
          '</span><h3>' + esc(card.title) + '</h3><span class="badge">اختر طريقة واحدة</span></header><div class="tabs" role="tablist">' +
          names.map((name) => '<button type="button" role="tab" class="tab" aria-selected="' + (name === current) +
            '" data-choice="' + esc(card.title) + '" data-option="' + esc(name) + '">' + esc(name) + "</button>").join("") +
          '</div><ol class="steps">' + card.options[current].map(renderStep).join("") + "</ol></article>";
      }
      return '<article class="card2">' + (card.title || cards.length > 1 ?
        '<header class="card2-h"><span class="stage">' + toAr(stage,0) + '</span><h3>' + esc(card.title || "الخطوات") +
        '</h3><span class="count">' + toAr(card.steps.filter((s) => done.has(s.index)).length,0) + "/" +
        toAr(card.steps.length,0) + "</span></header>" : "") +
        '<ol class="steps">' + card.steps.map(renderStep).join("") + "</ol></article>";
    }).join("");
  }
  function extrasHTML() {
    const card = (title,icon,body) => '<article class="card2 extra"><header class="card2-h"><span class="ico">' + icon +
      "</span><h3>" + title + "</h3></header>" + body + "</article>";
    const ul = (items) => '<ul class="tips">' + items.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul>";
    return [
      recipe.tips && recipe.tips.length ? card("نصائح","💡",ul(recipe.tips)) : "",
      recipe.variations && recipe.variations.length ? card("تنويعات","🔀",ul(recipe.variations)) : "",
      recipe.equipment && recipe.equipment.length ? card("الأدوات","🍳",ul(recipe.equipment)) : "",
      recipe.storage ? card("التخزين","🧊","<p>" + esc(recipe.storage) + "</p>") : "",
      recipe.serving_tip ? card("التقديم","🍽","<p>" + esc(recipe.serving_tip) + "</p>") : ""
    ].join("");
  }
  function draw() {
    const factor = canScale ? servings / baseServings : 1;
    const prep = number(recipe.prep_min), cook = number(recipe.cook_min);
    const reviews = Array.isArray(recipe.needs_review) ? recipe.needs_review : [];
    const image = thumbnail(recipe);
    root.innerHTML = '<a class="back" href="index.html">← العودة إلى كل الوصفات</a><section class="recipe-intro">' +
      (image ? '<div class="recipe-hero-image"><img src="' + esc(image) + '" alt="صورة من الفيديو الأصلي لوصفة ' + esc(recipe.title) +
        '" onerror="this.remove();this.parentNode.classList.add(\'no-image\')"></div>' : "") +
      '<div class="r-head"><span class="tag">' + esc(recipe.category || "متنوعة") + "</span><h1>" + esc(recipe.title) +
      "</h1><p>" + esc(recipe.summary) + "</p>" +
      ((recipe.tags || []).length ? '<div class="mini-tags">' + recipe.tags.map((x) => "<span>#" + esc(x) + "</span>").join("") + "</div>" : "") +
      "</div></section><div class=\"actions\"><button type=\"button\" class=\"chip\" id=\"print\">🖨 طباعة</button>" +
      '<button type="button" class="chip" id="share">🔗 مشاركة</button></div>' +
      '<div class="facts"><div class="fact"><b>' + (prep == null ? "غير محدد" : esc(toAr(prep,0) + " د")) +
      '</b><span>وقت التحضير</span></div><div class="fact"><b>' + (cook == null ? "غير محدد" : esc(toAr(cook,0) + " د")) +
      '</b><span>وقت الطهي</span></div><div class="fact"><b>' + (baseServings == null ? "غير محدد" : esc(toAr(baseServings,0))) +
      '</b><span>عدد الحصص</span></div><div class="fact"><b>' + esc(recipe.difficulty || "—") + "</b><span>المستوى</span></div></div>" +
      (reviews.length ? '<div class="notice"><b>نقاط تحتاج مراجعة:</b><ul>' + reviews.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul></div>" : "") +
      '<div class="cols"><aside class="stack"><div class="sec-h"><h2>المقادير</h2>' +
      (canScale ? '<div class="servings"><button type="button" id="minus" aria-label="تقليل الحصص">−</button><b>' +
        toAr(servings,0) + ' أشخاص</b><button type="button" id="plus" aria-label="زيادة الحصص">+</button></div>' :
        '<p class="hint">عدد الحصص غير موثّق؛ المقادير معروضة دون تغيير.</p>') +
      "</div>" + ingredientsHTML(factor) + '</aside><section class="stack"><div class="sec-h"><h2>طريقة التحضير</h2>' +
      '<p class="hint">اضغط على الخطوة لتعليمها كمنتهية</p></div>' + stepCards() + "</section></div>" +
      (extrasHTML() ? '<div class="sec-h"><h2>معلومات إضافية</h2></div><div class="extras">' + extrasHTML() + "</div>" : "") +
      (recipe.source_url ? '<p class="source"><a href="' + esc(recipe.source_url) + '" target="_blank" rel="noopener">مشاهدة الفيديو الأصلي على YouTube ↗</a></p>' : "");

    root.querySelectorAll(".steps li").forEach((li) => {
      const toggle = () => { const i = Number(li.dataset.step); if (done.has(i)) done.delete(i); else done.add(i); draw(); };
      li.addEventListener("click", toggle);
      li.addEventListener("keydown", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); toggle(); } });
    });
    root.querySelectorAll(".source-time").forEach((a) => a.addEventListener("click",(e) => e.stopPropagation()));
    root.querySelectorAll(".tab").forEach((b) => b.addEventListener("click",() => { selected[b.dataset.choice] = b.dataset.option; draw(); }));
    const print = document.getElementById("print");
    if (print) print.addEventListener("click",() => window.print());
    const share = document.getElementById("share");
    if (share) share.addEventListener("click",async () => {
      try {
        if (navigator.share) await navigator.share({title:recipe.title,url:location.href});
        else if (navigator.clipboard) { await navigator.clipboard.writeText(location.href); share.textContent = "✓ تم نسخ الرابط"; }
        else share.textContent = "انسخ الرابط من شريط العنوان";
      } catch (_) {}
    });
    const minus = document.getElementById("minus"), plus = document.getElementById("plus");
    if (minus) minus.addEventListener("click",() => { if (servings > 1) { servings--; draw(); } });
    if (plus) plus.addEventListener("click",() => { servings++; draw(); });
  }
  draw();
})();