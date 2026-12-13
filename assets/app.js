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

  let data;
  try {
    data = await (await fetch("data/recipes.json")).json();
  } catch (e) {
    document.body.insertAdjacentHTML("beforeend", '<p class="empty">تعذّر تحميل الوصفات. شغّل الموقع عبر خادم محلي أو GitHub Pages.</p>');
    return;
  }
  document.querySelectorAll("[data-site-name]").forEach((el) => (el.textContent = data.site.name));
  document.querySelectorAll("[data-site-tagline]").forEach((el) => (el.textContent = data.site.tagline));
  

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
        (!q || (r.title + " " + r.summary + " " + r.ingredients.map((i) => i.name).join(" ")).toLowerCase().includes(q)));
      list.innerHTML = rows.length ? rows.map((r) => `
        <a class="card" href="recipe.html?id=${encodeURIComponent(r.id)}">
          ${r.sample ? '<span class="tag sample">تجريبية</span> ' : ""}<span class="tag">${esc(r.category)}</span>
          <h2>${esc(r.title)}</h2><p>${esc(r.summary)}</p>
          <div class="meta"><span>⏱ ${toAr((r.prep_min || 0) + (r.cook_min || 0))} د</span><span>🍽 ${toAr(r.servings)} أشخاص</span><span>${esc(r.difficulty)}</span></div>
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

  const root = document.getElementById("recipe");
  if (root) {
    const id = new URLSearchParams(location.search).get("id");
    const r = data.recipes.find((x) => x.id === id);
    if (!r) { root.innerHTML = '<p class="empty">الوصفة غير موجودة. <a href="index.html">ارجع للرئيسية</a></p>'; return; }
    document.title = r.title + " | " + data.site.name;
    let n = r.servings;
    const done = new Set();
    const iso = (m) => "PT" + (m || 0) + "M";
    const ld = document.createElement("script");
    ld.type = "application/ld+json";
    ld.textContent = JSON.stringify({
      "@context": "https://schema.org", "@type": "Recipe", name: r.title, description: r.summary,
      recipeCategory: r.category, recipeYield: String(r.servings), prepTime: iso(r.prep_min), cookTime: iso(r.cook_min),
      totalTime: iso((r.prep_min || 0) + (r.cook_min || 0)), inLanguage: "ar",
      recipeIngredient: r.ingredients.map((i) => [i.amount == null ? "" : i.amount, i.unit, i.name].filter((x) => x !== "").join(" ")),
      recipeInstructions: r.steps.map((st) => ({ "@type": "HowToStep", text: st.text })),
    });
    document.head.appendChild(ld);
    const draw = () => {
      const k = n / r.servings;
      root.innerHTML = `
        <a class="back" href="index.html">← كل الوصفات</a>
        <div class="r-head">
          ${r.sample ? '<span class="tag sample">وصفة تجريبية</span> ' : ""}<span class="tag">${esc(r.category)}</span>
          <h1>${esc(r.title)}</h1><p>${esc(r.summary)}</p>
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
          <aside class="panel">
            <h2>المقادير</h2>
            <div class="servings"><button id="minus" aria-label="أقل">−</button><b>${toAr(n)} أشخاص</b><button id="plus" aria-label="أكثر">+</button></div>
            <ul class="ing">${r.ingredients.map((i) => `<li><span>${esc(i.name)}${i.note ? " <small>(" + esc(i.note) + ")</small>" : ""}</span>
              <span class="q">${i.amount == null ? "" : fmt(i.amount * k) + " "}${esc(i.unit || "")}</span></li>`).join("")}</ul>
          </aside>
          <section class="panel">
            <h2>طريقة التحضير</h2>
            <p class="hint">اضغط على الخطوة لتعليمها كمنتهية</p><ol class="steps">${r.steps.map((s, idx) => `<li data-i="${idx}" class="${done.has(idx) ? "done" : ""}" tabindex="0" role="checkbox" aria-checked="${done.has(idx)}">${esc(s.text)}${s.timer_min ? `<br><span class="timer">⏲ ${toAr(s.timer_min)} دقيقة</span>` : ""}</li>`).join("")}</ol>
            ${r.tips?.length ? `<h2>نصائح</h2><ul class="tips">${r.tips.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
            ${r.source_url ? `<p><a href="${esc(r.source_url)}" target="_blank" rel="noopener">شاهد الفيديو الأصلي ↗</a></p>` : ""}
          </section>
        </div>`;
      const toggle = (li) => {
        const i = Number(li.dataset.i);
        done.has(i) ? done.delete(i) : done.add(i);
        li.classList.toggle("done", done.has(i));
        li.setAttribute("aria-checked", done.has(i));
      };
      root.querySelector(".steps").addEventListener("click", (e) => { const li = e.target.closest("li"); if (li) toggle(li); });
      root.querySelector(".steps").addEventListener("keydown", (e) => {
        if (e.key === " " || e.key === "Enter") { const li = e.target.closest("li"); if (li) { e.preventDefault(); toggle(li); } }
      });
      document.getElementById("print").onclick = () => window.print();
      document.getElementById("share").onclick = async () => {
        const data = { title: r.title, url: location.href };
        try { if (navigator.share) await navigator.share(data); else { await navigator.clipboard.writeText(location.href); document.getElementById("share").textContent = "✓ تم نسخ الرابط"; } } catch (_) {}
      };
      document.getElementById("minus").onclick = () => { if (n > 1) { n--; draw(); } };
      document.getElementById("plus").onclick = () => { n++; draw(); };
    };
    draw();
  }
})();
