(async function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toAr = (n) => Number(n).toLocaleString("ar-EG", { maximumFractionDigits: 2 });
  const FRACS = { 0.25: "¼", 0.5: "½", 0.75: "¾", 0.33: "⅓", 0.67: "⅔" };
  function fmt(n) {
    if (n < 10) n = Math.max(0.25, Math.round(n * 4) / 4); // أقرب ربع للكوب والملاعق
    const whole = Math.floor(n), frac = Math.round((n - whole) * 100) / 100;
    const f = FRACS[frac];
    if (f) return (whole ? toAr(whole) + " و" : "") + f;
    return toAr(Math.round(n * 100) / 100);
  }
  const dur = (m) => {
    if (m < 60) return `${toAr(m)} دقيقة`;
    const h = Math.floor(m / 60), r = m % 60;
    const hw = h === 1 ? "ساعة" : h === 2 ? "ساعتين" : h <= 10 ? `${toAr(h)} ساعات` : `${toAr(h)} ساعة`;
    return r ? `${hw} و${toAr(r)} دقيقة` : hw;
  };
  const timerText = (s) => {
    if (!s.timer_min) return "";
    if (s.timer_max && s.timer_max !== s.timer_min)
      return s.timer_max < 60 ? `${toAr(s.timer_min)}–${toAr(s.timer_max)} دقيقة` : `${dur(s.timer_min)} إلى ${dur(s.timer_max)}`;
    return dur(s.timer_min);
  };

  let data;
  try {
    data = await (await fetch("data/recipes.json", { cache: "no-cache" })).json();
  } catch (e) {
    document.body.insertAdjacentHTML("beforeend", '<p class="empty">تعذّر تحميل الوصفات. شغّل الموقع عبر خادم محلي أو GitHub Pages.</p>');
    return;
  }
  document.querySelectorAll("[data-site-name]").forEach((el) => (el.textContent = data.site.name));
  document.querySelectorAll("[data-site-tagline]").forEach((el) => (el.textContent = data.site.tagline));

  /* ---------- الصفحة الرئيسية ---------- */
  const list = document.getElementById("list");
  if (list) {
    const search = document.getElementById("search");
    const chips = document.getElementById("chips");
    const cats = ["الكل", ...new Set(data.recipes.map((r) => r.category).filter(Boolean))];
    let cat = "الكل";
    chips.innerHTML = cats.map((c) => `<button class="chip" aria-pressed="${c === cat}" data-c="${esc(c)}">${esc(c)}</button>`).join("");
    const render = () => {
      const q = search.value.trim().toLowerCase();
      const rows = data.recipes.filter((r) => (cat === "الكل" || r.category === cat) &&
        (!q || (r.title + " " + r.summary + " " + (r.tags || []).join(" ") + " " + r.ingredients.map((i) => i.name).join(" ")).toLowerCase().includes(q)));
      list.innerHTML = rows.length ? rows.map((r) => `
        <a class="card" href="recipe.html?id=${encodeURIComponent(r.id)}">
          ${r.sample ? '<span class="tag sample">تجريبية</span> ' : ""}<span class="tag">${esc(r.category)}</span>
          <h2>${esc(r.title)}</h2><p>${esc(r.summary)}</p>
          <div class="meta"><span>⏱ ${toAr((r.prep_min || 0) + (r.cook_min || 0))} د</span><span>🍽 ${toAr(r.servings)} أشخاص</span><span>${esc(r.difficulty)}</span></div>
          ${(r.tags || []).length ? `<div class="mini-tags">${r.tags.slice(0, 4).map((t) => `<span>#${esc(t)}</span>`).join("")}</div>` : ""}
        </a>`).join("") : '<p class="empty">مفيش وصفات مطابقة.</p>';
    };
    search.addEventListener("input", render);
    chips.addEventListener("click", (e) => {
      const b = e.target.closest(".chip"); if (!b) return;
      cat = b.dataset.c;
      chips.querySelectorAll(".chip").forEach((x) => x.setAttribute("aria-pressed", x === b));
      render();
    });
    render();
    return;
  }

  /* ---------- صفحة الوصفة ---------- */
  const root = document.getElementById("recipe");
  if (!root) return;
  const id = new URLSearchParams(location.search).get("id");
  const r = data.recipes.find((x) => x.id === id);
  if (!r) { root.innerHTML = '<p class="empty">الوصفة غير موجودة. <a href="index.html">ارجع للرئيسية</a></p>'; return; }
  document.title = r.title + " | " + data.site.name;

  let n = r.servings;
  const done = new Set();
  const chosen = {}; // اختيار البديل لكل مجموعة بدائل

  // بيانات منظمة لمحركات البحث
  const iso = (m) => "PT" + (m || 0) + "M";
  const ld = document.createElement("script");
  ld.type = "application/ld+json";
  ld.textContent = JSON.stringify({
    "@context": "https://schema.org", "@type": "Recipe", name: r.title, description: r.summary,
    recipeCategory: r.category, recipeYield: String(r.servings), prepTime: iso(r.prep_min), cookTime: iso(r.cook_min),
    totalTime: iso((r.prep_min || 0) + (r.cook_min || 0)), inLanguage: "ar", keywords: (r.tags || []).join(", "),
    recipeIngredient: r.ingredients.map((i) => [i.amount == null ? "" : i.amount, i.unit, i.name].filter((x) => x !== "").join(" ")),
    recipeInstructions: r.steps.map((st) => ({ "@type": "HowToStep", text: st.text })),
  });
  document.head.appendChild(ld);

  // ---------- كروت المكونات: كارت لكل مجموعة ----------
  function ingredientsHTML(k) {
    const groups = new Map();
    r.ingredients.forEach((i) => { const g = i.group || ""; if (!groups.has(g)) groups.set(g, []); groups.get(g).push(i); });
    const grouped = [...groups.keys()].some((g) => g);
    return [...groups.entries()].map(([g, items]) => `
      <article class="card2">
        <header class="card2-h"><h3>${esc(g || (grouped ? "مكونات أخرى" : "المكونات"))}</h3><span class="count">${toAr(items.length)}</span></header>
        <ul class="ing">${items.map((i) => `<li><span>${esc(i.name)}${i.note ? " <small>(" + esc(i.note) + ")</small>" : ""}</span>
          <span class="q">${i.amount == null ? "" : fmt(i.amount * k) + " "}${esc(i.unit || "")}</span></li>`).join("")}</ul>
      </article>`).join("");
  }

  // ---------- كروت الخطوات: كارت لكل مرحلة، وكارت للبدائل ----------
  function stepsHTML() {
    // تجميع: مراحل (قسم) وبدائل (choice)
    const cards = [];
    r.steps.forEach((s, idx) => {
      const step = { ...s, idx };
      const last = cards[cards.length - 1];
      if (s.choice) {
        if (last && last.type === "choice" && last.title === s.choice) (last.options[s.option] ||= []).push(step);
        else cards.push({ type: "choice", title: s.choice, options: { [s.option]: [step] } });
      } else {
        const sec = s.section || "";
        if (last && last.type === "sec" && last.title === sec) last.steps.push(step);
        else cards.push({ type: "sec", title: sec, steps: [step] });
      }
    });
    let num = 0, stage = 0;
    const li = (s) => {
      num++;
      const t = timerText(s);
      return `<li data-i="${s.idx}" class="${done.has(s.idx) ? "done" : ""}" tabindex="0" role="checkbox" aria-checked="${done.has(s.idx)}">
        <span class="num">${done.has(s.idx) ? "✓" : toAr(num)}</span>
        <div>${esc(s.text)}${t ? `<br><span class="timer">⏲ ${t}</span>` : ""}</div></li>`;
    };
    const prog = (steps) => `<span class="count">${toAr(steps.filter((x) => done.has(x.idx)).length)}/${toAr(steps.length)}</span>`;
    const multi = cards.length > 1;
    return cards.map((c) => {
      if (c.type === "choice") {
        stage++;
        const names = Object.keys(c.options);
        const cur = chosen[c.title] && c.options[chosen[c.title]] ? chosen[c.title] : names[0];
        const steps = c.options[cur];
        return `<article class="card2 choice">
          <header class="card2-h"><span class="stage">${toAr(stage)}</span><h3>${esc(c.title)}</h3><span class="badge">اختر طريقة واحدة</span></header>
          <div class="tabs" role="tablist">${names.map((o) => `<button role="tab" class="tab" aria-selected="${o === cur}" data-choice="${esc(c.title)}" data-opt="${esc(o)}">${esc(o)}</button>`).join("")}</div>
          <ol class="steps">${steps.map(li).join("")}</ol></article>`;
      }
      stage++;
      return `<article class="card2">
        ${c.title || multi ? `<header class="card2-h"><span class="stage">${toAr(stage)}</span><h3>${esc(c.title || "خطوات")}</h3>${prog(c.steps)}</header>` : ""}
        <ol class="steps">${c.steps.map(li).join("")}</ol></article>`;
    }).join("");
  }

  function extrasHTML() {
    const card = (title, icon, body) => `<article class="card2 extra"><header class="card2-h"><span class="ico">${icon}</span><h3>${title}</h3></header>${body}</article>`;
    const ul = (arr) => `<ul class="tips">${arr.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>`;
    return [
      r.tips?.length ? card("نصائح", "💡", ul(r.tips)) : "",
      r.variations?.length ? card("تنويعات", "🔀", ul(r.variations)) : "",
      r.equipment?.length ? card("الأدوات", "🍳", ul(r.equipment)) : "",
      r.storage ? card("التخزين", "🧊", `<p>${esc(r.storage)}</p>`) : "",
      r.serving_tip ? card("التقديم", "🍽", `<p>${esc(r.serving_tip)}</p>`) : "",
    ].join("");
  }

  const draw = () => {
    const k = n / r.servings;
    const extras = extrasHTML();
    root.innerHTML = `
      <a class="back" href="index.html">← كل الوصفات</a>
      <div class="r-head">
        ${r.sample ? '<span class="tag sample">وصفة تجريبية</span> ' : ""}<span class="tag">${esc(r.category)}</span>
        <h1>${esc(r.title)}</h1><p>${esc(r.summary)}</p>
        ${(r.tags || []).length ? `<div class="mini-tags">${r.tags.map((t) => `<span>#${esc(t)}</span>`).join("")}</div>` : ""}
      </div>
      <div class="actions">
        <button class="chip" id="print">🖨 طباعة</button>
        <button class="chip" id="share">🔗 مشاركة</button>
      </div>
      <div class="facts">
        <div class="fact"><b>${toAr(r.prep_min)} د</b><span>تحضير</span></div>
        <div class="fact"><b>${toAr(r.cook_min)} د</b><span>طبخ</span></div>
        <div class="fact"><b>${toAr(r.servings)}</b><span>أشخاص</span></div>
        <div class="fact"><b>${esc(r.difficulty)}</b><span>المستوى</span></div>
      </div>
      ${r.needs_review?.length ? `<div class="notice"><b>للمراجعة:</b> ${r.needs_review.map(esc).join(" • ")}</div>` : ""}
      <div class="cols">
        <aside class="stack">
          <div class="sec-h"><h2>المقادير</h2>
            <div class="servings"><button id="minus" aria-label="أقل">−</button><b>${toAr(n)} أشخاص</b><button id="plus" aria-label="أكثر">+</button></div></div>
          ${ingredientsHTML(k)}
        </aside>
        <section class="stack">
          <div class="sec-h"><h2>طريقة التحضير</h2><p class="hint">اضغط على الخطوة لتعليمها كمنتهية</p></div>
          ${stepsHTML()}
        </section>
      </div>
      ${extras ? `<div class="sec-h"><h2>معلومات إضافية</h2></div><div class="extras">${extras}</div>` : ""}
      ${r.source_url ? `<p class="source"><a href="${esc(r.source_url)}" target="_blank" rel="noopener">شاهد الفيديو الأصلي ↗</a></p>` : ""}`;

    const toggle = (el) => {
      const i = Number(el.dataset.i);
      done.has(i) ? done.delete(i) : done.add(i);
      draw();
    };
    root.querySelectorAll(".steps li").forEach((el) => {
      el.addEventListener("click", () => toggle(el));
      el.addEventListener("keydown", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); toggle(el); } });
    });
    root.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => { chosen[b.dataset.choice] = b.dataset.opt; draw(); }));
    document.getElementById("print").onclick = () => window.print();
    document.getElementById("share").onclick = async () => {
      const d = { title: r.title, url: location.href };
      try { if (navigator.share) await navigator.share(d); else { await navigator.clipboard.writeText(location.href); document.getElementById("share").textContent = "✓ تم نسخ الرابط"; } } catch (_) {}
    };
    document.getElementById("minus").onclick = () => { if (n > 1) { n--; draw(); } };
    document.getElementById("plus").onclick = () => { n++; draw(); };
  };
  draw();
})();
