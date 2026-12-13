(async function () {
  "use strict";
  // لو الصفحة أو الـJS قديمين في كاش المتصفح (GitHub Pages بيخزّن 10 دقايق)، نكتشف ده ونعيد التحميل مرة واحدة.
  const myBuild = (() => { try { return new URL(document.currentScript.src).searchParams.get("v") || ""; } catch (_) { return ""; } })();
  if (myBuild && myBuild !== "__BUILD__") {
    fetch("version.json?_=" + Date.now(), { cache: "no-store" }).then((r) => r.ok ? r.json() : null).then((v) => {
      if (!v || !v.build || v.build === myBuild) return;
      let tried = null;
      try { tried = sessionStorage.getItem("reloaded-for"); } catch (_) {}
      if (tried === v.build) return; // جرّبنا قبل كده ومنعًا للتكرار
      try { sessionStorage.setItem("reloaded-for", v.build); } catch (_) {}
      location.reload();
    }).catch(() => {});
  }
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
  const num = (v) => v == null || v === "" ? null : (Number.isFinite(Number(v)) ? Number(v) : null);
  const ar = (v, digits) => Number(v).toLocaleString("ar-EG", { maximumFractionDigits: digits == null ? 3 : digits });
  // صيغ العدّ العربية: واحد / مثنى / 3-10 جمع / 11+ تمييز مفرد
  const counted = (n, forms) => {
    if (!Number.isInteger(n)) return ar(n) + " " + forms[3];
    if (n === 1) return forms[0];
    if (n === 2) return forms[1];
    return ar(n, 0) + " " + (n >= 3 && n <= 10 ? forms[2] : forms[3]);
  };
  const F_MIN = ["دقيقة واحدة","دقيقتين","دقائق","دقيقة"], F_HOUR = ["ساعة واحدة","ساعتين","ساعات","ساعة"];
  const F_SERV = ["فرد واحد","فردين","أفراد","فرد"], F_ING = ["مكوّن واحد","مكوّنان","مكونات","مكوّن"];
  const recipesCount = (n) => n === 0 ? "مفيش وصفات" : counted(n, ["وصفة واحدة","وصفتان","وصفات","وصفة"]);
  // تطبيع البحث: تشكيل، همزات، ياء/ألف مقصورة، تاء مربوطة
  const norm = (v) => String(v == null ? "" : v).toLocaleLowerCase("ar")
    .replace(/[\u064B-\u065F\u0670\u0640]/g,"").replace(/[أإآٱ]/g,"ا").replace(/ى/g,"ي").replace(/ة/g,"ه");
  const fractions = [[0.125,"⅛"],[0.25,"¼"],[0.375,"⅜"],[0.5,"½"],[0.625,"⅝"],[0.75,"¾"],[0.875,"⅞"],[1/3,"⅓"],[2/3,"⅔"]];
  function amountText(v) {
    if (!Number.isFinite(v)) return "";
    const wholeNumber = Math.round(v);
    if (Math.abs(v - wholeNumber) < 0.00001) return ar(wholeNumber, 0);
    const whole = Math.floor(v), part = v - whole;
    const found = fractions.find((x) => Math.abs(part - x[0]) < 0.00001);
    return found ? (whole ? ar(whole,0) + " و" : "") + found[1] : ar(v,4);
  }
  function duration(v) {
    if (!Number.isFinite(v) || v < 0) return "";
    if (v < 60) return counted(v, F_MIN);
    const hours = Math.floor(v / 60), rest = Math.round(v % 60);
    return counted(hours, F_HOUR) + (rest ? " و" + counted(rest, F_MIN) : "");
  }
  function durationRange(lo, hi) {
    return "من " + duration(lo) + " إلى " + duration(hi);
  }
  const thumbnail = (r) => r.video_id ? "https://i.ytimg.com/vi/" + encodeURIComponent(r.video_id) + "/hqdefault.jpg" : "";
  const videoSeconds = (value) => {
    const seconds = num(value);
    return seconds != null && seconds >= 0 && seconds <= 36000 ? Math.floor(seconds) : null;
  };
  const clock = (value) => {
    const seconds = videoSeconds(value);
    if (seconds == null) return "";
    const digits = "٠١٢٣٤٥٦٧٨٩";
    const pad = (number) => String(number).padStart(2,"0").replace(/[0-9]/g,(digit) => digits[Number(digit)]);
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const rest = seconds % 60;
    return hours ? pad(hours) + ":" + pad(minutes) + ":" + pad(rest) : pad(minutes) + ":" + pad(rest);
  };
  // نبدأ الفيديو قبل لحظة ذكر المكوّن/الخطوة حتى تظهر مقدمة الكلام كاملة.
  // نفس الزرار مستخدم في كل المقادير والخطوات، فالتقديم ده بيتطبق على كل الوصفات الحالية والجديدة.
  const SEEK_LEAD_SECONDS = 4;
  const seekButton = (r, item, label) => {
    const verified = item && ["youtube_caption","vidiq_transcript","gemini_video","manual_verified"].includes(item.timestamp_source);
    const sourceAt = verified ? videoSeconds(item.start_seconds) : null;
    const at = sourceAt == null ? null : Math.max(0, sourceAt - SEEK_LEAD_SECONDS);
    return r.video_id && at != null
      ? '<button type="button" class="source-time" data-seek="' + at + '" aria-label="' + esc(label + " عند " + clock(at)) + '" title="شغّل الفيديو من بداية الكلام">▶ <span>' + label + '</span><bdi class="clock" dir="ltr">' + clock(at) + "</bdi></button>"
      : "";
  };
  const timeLink = (r, seconds) => {
    const at = videoSeconds(seconds);
    return r.video_id && at != null
      ? "https://www.youtube.com/watch?v=" + encodeURIComponent(r.video_id) + "&t=" + at + "s"
      : "";
  };

  // لو صورة فشلت: نمسحها ونحط البديل (الأب بيتحفظ قبل المسح)
  document.addEventListener("error", (event) => {
    const img = event.target;
    if (!img || img.tagName !== "IMG" || !img.dataset.fallback) return;
    const parent = img.parentNode, kind = img.dataset.fallback;
    img.remove();
    if (!parent) return;
    parent.classList.add(kind);
    if (kind === "no-image") parent.insertAdjacentHTML("afterbegin", "<span>🍽</span>");
  }, true);

  let data;
  try {
    const response = await fetch("data/recipes.json", { cache: "no-cache" });
    if (!response.ok) throw new Error("HTTP " + response.status);
    data = await response.json();
    if (!data || !Array.isArray(data.recipes)) throw new Error("Invalid recipe data");
  } catch (_) {
    document.body.insertAdjacentHTML("beforeend", '<p class="empty">مش قادرين نحمّل الوصفات دلوقتي. جرّب تحدّث الصفحة.</p>');
    return;
  }
  document.querySelectorAll("[data-site-name]").forEach((el) => { el.textContent = data.site.name || "مطبخنا"; });
  document.querySelectorAll("[data-site-tagline]").forEach((el) => { el.textContent = data.site.tagline || "وصفات على مزاجك"; });

  const themeButton = document.getElementById("theme-toggle");
  if (themeButton) {
    try {
      const saved = localStorage.getItem("recipes-theme");
      if (saved === "dark" || saved === "light") document.documentElement.setAttribute("data-theme", saved);
    } catch (_) {}
    const setLabel = () => {
      const dark = document.documentElement.getAttribute("data-theme") === "dark" ||
        (!document.documentElement.hasAttribute("data-theme") && window.matchMedia("(prefers-color-scheme: dark)").matches);
      themeButton.textContent = dark ? "☀ نهاري" : "☾ ليلي";
    };
    setLabel();
    themeButton.addEventListener("click", () => {
      const dark = document.documentElement.getAttribute("data-theme") === "dark" ||
        (!document.documentElement.hasAttribute("data-theme") && window.matchMedia("(prefers-color-scheme: dark)").matches);
      const next = dark ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      try { localStorage.setItem("recipes-theme", next); } catch (_) {}
      setLabel();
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
    chips.innerHTML = categories.map((c) => '<button class="chip" type="button" aria-pressed="' + (c === category) + '" data-category="' + esc(c) + '">' + esc(c) + "</button>").join("");

    function render() {
      const query = norm((search.value || "").trim());
      let rows = recipes.filter((r) => {
        const content = norm([r.title,r.summary,r.category,(r.tags || []).join(" "),(r.ingredients || []).map((i) => i.name).join(" ")].join(" "));
        return (category === "الكل" || r.category === category) && (!query || content.includes(query));
      });
      const mode = sort ? sort.value : "title";
      rows.sort((a,b) => {
        if (mode === "duration") {
          const av = num(a.prep_min) == null || num(a.cook_min) == null ? Infinity : a.prep_min + a.cook_min;
          const bv = num(b.prep_min) == null || num(b.cook_min) == null ? Infinity : b.prep_min + b.cook_min;
          return av - bv || a.title.localeCompare(b.title,"ar");
        }
        if (mode === "category") return String(a.category || "").localeCompare(String(b.category || ""),"ar") || a.title.localeCompare(b.title,"ar");
        return a.title.localeCompare(b.title,"ar");
      });
      if (count) count.textContent = recipesCount(rows.length);
      list.innerHTML = rows.length ? rows.map((r) => {
        const image = thumbnail(r);
        const time = num(r.prep_min) != null && num(r.cook_min) != null ? duration(r.prep_min + r.cook_min) : "";
        const servings = num(r.servings) != null ? counted(r.servings, F_SERV) : "";
        const yieldLabel = typeof r.yield_label === "string" ? r.yield_label.trim() : "";
        const meta = [time ? "⏱ " + time : "", yieldLabel ? "🍕 " + yieldLabel : "", servings ? "🍽 " + servings : "", r.difficulty ? "✦ " + r.difficulty : ""].filter(Boolean);
        return '<a class="recipe-card" href="recipe.html?id=' + encodeURIComponent(r.id) + '">' +
          '<div class="recipe-card-image' + (image ? "" : " no-image") + '">' +
          (image ? '<img loading="lazy" src="' + esc(image) + '" alt="' + esc(r.title) + '" data-fallback="no-image">' : '<span>🍽</span>') +
          '<span class="tag">' + esc(r.category || "وصفات") + "</span></div>" +
          '<div class="recipe-card-body"><h2>' + esc(r.title) + "</h2><p>" + esc(r.summary || "") + "</p>" +
          (meta.length ? '<div class="meta">' + meta.map((m) => "<span>" + esc(m) + "</span>").join("") + "</div>" : "") +
          ((r.tags || []).length ? '<div class="mini-tags">' + r.tags.slice(0,3).map((t) => "<span>#" + esc(t) + "</span>").join("") + "</div>" : "") +
          '<span class="card-open">افتح الوصفة <b>←</b></span></div></a>';
      }).join("") : '<div class="empty-state"><span>🍲</span><h2>ملقيناش وصفة بالكلمة دي</h2><p>جرّب اسم أكلة أو مكوّن تاني.</p></div>';
    }
    search.addEventListener("input",render);
    if (sort) sort.addEventListener("change",render);
    chips.addEventListener("click",(event) => {
      const button = event.target.closest("[data-category]");
      if (!button) return;
      category = button.dataset.category;
      chips.querySelectorAll(".chip").forEach((item) => item.setAttribute("aria-pressed",String(item === button)));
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
    root.innerHTML = '<div class="empty-state"><span>🥣</span><h2>الوصفة مش موجودة</h2><a class="chip" href="index.html">ارجع للمكتبة</a></div>';
    return;
  }
  document.title = recipe.title + " | " + (data.site.name || "مطبخنا");
  const setMeta = (attr, key, content) => {
    let el = document.head.querySelector("meta[" + attr + '="' + key + '"]');
    if (!el) { el = document.createElement("meta"); el.setAttribute(attr, key); document.head.appendChild(el); }
    el.setAttribute("content", content);
  };
  if (recipe.summary) { setMeta("name", "description", recipe.summary); setMeta("property", "og:description", recipe.summary); }
  setMeta("property", "og:title", recipe.title);
  if (thumbnail(recipe)) setMeta("property", "og:image", thumbnail(recipe));
  // مشغّل فيديو عايم: كل أزرار التوقيت تستخدم نفس المشغّل داخل الصفحة.
  let player = null, playerReady = false, apiPromise = null, pendingSeek = null, dock = null;
  function loadYouTubeApi() {
    if (window.YT && window.YT.Player) return Promise.resolve();
    if (apiPromise) return apiPromise;
    apiPromise = new Promise((resolve,reject) => {
      let timeoutId = null, settled = false;
      const finish = (error) => {
        if (settled) return;
        settled = true;
        if (timeoutId) clearTimeout(timeoutId);
        if (error) reject(error); else resolve();
      };
      const previous = window.onYouTubeIframeAPIReady;
      window.onYouTubeIframeAPIReady = () => {
        try { if (typeof previous === "function") previous(); } catch (_) {}
        if (window.YT && window.YT.Player) finish();
        else finish(new Error("YouTube API did not initialize"));
      };
      const script = document.createElement("script");
      script.src = "https://www.youtube.com/iframe_api";
      script.async = true;
      script.onerror = () => finish(new Error("YouTube API is blocked"));
      timeoutId = setTimeout(() => {
        if (window.YT && window.YT.Player) finish();
        else finish(new Error("YouTube API timed out"));
      },12000);
      document.head.appendChild(script);
    }).catch((error) => {
      apiPromise = null;
      throw error;
    });
    return apiPromise;
  }
  function showDockFallback(box,message) {
    if (!box || box.hidden) return;
    const body = box.querySelector(".dock-body");
    if (!body) return;
    const fallbackSeconds = pendingSeek == null ? 0 : pendingSeek;
    const url = timeLink(recipe,fallbackSeconds) || recipe.source_url ||
      ("https://www.youtube.com/watch?v=" + encodeURIComponent(recipe.video_id));
    body.innerHTML = '<div class="dock-fallback" role="status"><p>' + esc(message || "مش قادرين نشغّل الفيديو داخل الصفحة.") +
      '</p><a href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">افتح الفيديو على يوتيوب ↗</a></div>';
  }
  function buildDock() {
    if (dock) return dock;
    dock = document.createElement("aside");
    dock.id = "video-dock";
    dock.setAttribute("aria-label","فيديو الوصفة");
    dock.innerHTML = '<div class="dock-head"><strong>' + esc(recipe.title) + '</strong><span class="dock-actions">' +
      '<a class="dock-link" href="' + esc(recipe.source_url || ("https://www.youtube.com/watch?v=" + encodeURIComponent(recipe.video_id))) + '" target="_blank" rel="noopener noreferrer">يوتيوب ↗</a>' +
      '<button type="button" id="dock-min" aria-label="تصغير الفيديو" title="تصغير">–</button>' +
      '<button type="button" id="dock-close" aria-label="إغلاق الفيديو" title="إغلاق">×</button></span></div>' +
      '<div class="dock-body"><div id="yt-player"></div></div>';
    document.body.appendChild(dock);
    dock.querySelector("#dock-min").addEventListener("click",() => {
      const minimized = dock.classList.toggle("min");
      document.body.classList.toggle("dock-min",minimized);
    });
    dock.querySelector("#dock-close").addEventListener("click",() => {
      pendingSeek = null;
      try { if (player && player.pauseVideo) player.pauseVideo(); } catch (_) {}
      dock.hidden = true;
      dock.classList.remove("min");
      document.body.classList.remove("has-dock","dock-min");
    });
    document.addEventListener("keydown",(event) => {
      if (event.key === "Escape" && dock && !dock.hidden) dock.querySelector("#dock-close").click();
    });
    return dock;
  }
  function openVideo(seconds,side) {
    if (!recipe.video_id) return;
    const box = buildDock();
    const at = seconds == null ? null : videoSeconds(seconds);
    if (at != null) pendingSeek = at;
    if (side) box.dataset.side = side;
    box.hidden = false;
    box.classList.remove("min");
    document.body.classList.remove("dock-min");
    document.body.classList.add("has-dock");
    if (player && playerReady) {
      if (pendingSeek != null) player.seekTo(pendingSeek,true);
      pendingSeek = null;
      player.playVideo();
      return;
    }
    loadYouTubeApi().then(() => {
      if (player || box.hidden) return;
      const body = box.querySelector(".dock-body");
      body.innerHTML = '<div id="yt-player"></div>';
      playerReady = false;
      player = new window.YT.Player("yt-player",{
        videoId:recipe.video_id,
        host:"https://www.youtube-nocookie.com",
        playerVars:{playsinline:1,rel:0,modestbranding:1,autoplay:0,start:Math.floor(pendingSeek || 0)},
        events:{
          onReady:(event) => {
            playerReady = true;
            if (box.hidden) { event.target.pauseVideo(); return; }
            if (pendingSeek != null) event.target.seekTo(pendingSeek,true);
            pendingSeek = null;
            event.target.playVideo();
          },
          onError:() => {
            player = null;
            playerReady = false;
            showDockFallback(box,"YouTube مش قادر يشغّل الفيديو هنا. افتحه مباشرة من الرابط.");
          }
        }
      });
    }).catch(() => {
      showDockFallback(box,"مشغّل YouTube مش متاح دلوقتي. تقدر تفتح الفيديو مباشرة.");
    });
  }

  const baseServings = num(recipe.servings);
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
  if (thumbnail(recipe)) jsonLd.image = [thumbnail(recipe)];
  if (recipe.approved_at) jsonLd.datePublished = String(recipe.approved_at).slice(0, 10);
  if (recipe.yield_label) jsonLd.recipeYield = String(recipe.yield_label);
  else if (baseServings != null) jsonLd.recipeYield = counted(baseServings,F_SERV);
  if (num(recipe.prep_min) != null) jsonLd.prepTime = "PT" + recipe.prep_min + "M";
  if (num(recipe.cook_min) != null) jsonLd.cookTime = "PT" + recipe.cook_min + "M";
  if (num(recipe.prep_min) != null && num(recipe.cook_min) != null) jsonLd.totalTime = "PT" + (recipe.prep_min + recipe.cook_min) + "M";
  const ld = document.createElement("script");
  ld.type = "application/ld+json"; ld.textContent = JSON.stringify(jsonLd); document.head.appendChild(ld);

  function factsHTML() {
    const facts = [];
    if (num(recipe.prep_min) != null) facts.push(["التحضير",duration(recipe.prep_min),"◷"]);
    if (num(recipe.cook_min) != null) facts.push(["الطبخ",duration(recipe.cook_min),"♨"]);
    if (recipe.yield_label) facts.push(["الناتج",String(recipe.yield_label),"🍕"]);
    if (baseServings != null) facts.push(["عدد الأفراد",counted(baseServings, F_SERV),"🍽"]);
    return facts.length
      ? '<div class="facts">' + facts.map((f) => '<div class="fact"><span>' + f[2] + '</span><div><small>' + esc(f[0]) + '</small><b>' + esc(f[1]) + "</b></div></div>").join("") + "</div>"
      : "";
  }

  function groupIngredients(factor) {
    const groups = new Map();
    (recipe.ingredients || []).forEach((item) => {
      const group = item.group || "مكونات تانية";
      if (!groups.has(group)) groups.set(group,[]);
      groups.get(group).push(item);
    });
    return Array.from(groups.entries()).map(([group,items]) =>
      '<article class="ingredient-group"><header><h3>' + esc(group) + '</h3><span>' + counted(items.length, F_ING) + "</span></header><ul>" +
      items.map((item) => {
        const amount = item.amount == null ? "" : amountText(item.amount * factor) + (item.unit ? " " : "");
        const detail = seekButton(recipe,item,"شوف الكمية");
        const note = item.note ? '<small class="ingredient-note">' + esc(item.note) + "</small>" : "";
        return '<li><div class="ingredient-label"><span>' + esc(item.name) + "</span>" + note + detail + "</div>" +
          '<strong class="ingredient-amount">' + esc(amount + (item.unit || "")) + "</strong></li>";
      }).join("") + "</ul></article>"
    ).join("");
  }

  let activeStepCount = 0, completedStepCount = 0;
  function stepCards() {
    const cards = [];
    (recipe.steps || []).forEach((raw,index) => {
      const step = Object.assign({},raw,{index});
      const last = cards[cards.length - 1];
      if (step.choice) {
        if (last && last.type === "choice" && last.title === step.choice) {
          if (!last.options[step.option]) last.options[step.option] = [];
          last.options[step.option].push(step);
        } else {
          const options = {};
          options[step.option || "طريقة تانية"] = [step];
          cards.push({type:"choice",title:step.choice,options});
        }
      } else {
        const section = step.section || "";
        if (last && last.type === "section" && last.title === section) last.steps.push(step);
        else cards.push({type:"section",title:section,steps:[step]});
      }
    });

    let stage = 0, visibleNumber = 0;
    activeStepCount = 0; completedStepCount = 0;
    const stepHTML = (step) => {
      visibleNumber++; activeStepCount++;
      const checked = done.has(step.index);
      if (checked) completedStepCount++;
      const timer = num(step.timer_min) == null ? "" :
        (num(step.timer_max) != null && step.timer_max !== step.timer_min
          ? durationRange(step.timer_min, step.timer_max) : duration(step.timer_min));
      const link = seekButton(recipe,step,"شوف الخطوة");
      const group = step.uses_group ? '<span class="used-group">استخدم: ' + esc(step.uses_group) + "</span>" : "";
      return '<li class="recipe-step ' + (checked ? "done" : "") + '" data-step="' + step.index +
        '" tabindex="0" role="checkbox" aria-checked="' + checked + '"><span class="step-number">' +
        (checked ? "✓" : ar(visibleNumber,0)) + '</span><div class="step-copy">' + group +
        '<span class="step-text">' + esc(step.text) + "</span>" +
        (timer ? '<small class="step-timer">⏱ ' + esc(timer) + "</small>" : "") +
        link +
        "</div></li>";
    };

    return cards.map((card) => {
      stage++;
      if (card.type === "choice") {
        const names = Object.keys(card.options);
        const current = selected[card.title] && card.options[selected[card.title]] ? selected[card.title] : names[0];
        return '<article class="step-group choice-group"><header class="step-group-head"><span class="stage-no">' + ar(stage,0) +
          '</span><div><h3>' + esc(card.title) + '</h3><small>اختار طريقة واحدة</small></div></header><div class="option-tabs">' +
          names.map((name) => '<button type="button" class="tab" aria-pressed="' + (name === current) +
            '" data-choice="' + esc(card.title) + '" data-option="' + esc(name) + '">' + esc(name) + "</button>").join("") +
          '</div><ol class="steps-list">' + card.options[current].map(stepHTML).join("") + "</ol></article>";
      }
      return '<article class="step-group">' +
        (card.title || cards.length > 1 ? '<header class="step-group-head"><span class="stage-no">' + ar(stage,0) +
          '</span><div><h3>' + esc(card.title || "الخطوات") + "</h3></div><small>" +
          ar(card.steps.filter((s) => done.has(s.index)).length,0) + " من " + ar(card.steps.length,0) + "</small></header>" : "") +
        '<ol class="steps-list">' + card.steps.map(stepHTML).join("") + "</ol></article>";
    }).join("");
  }

  function extrasHTML() {
    const card = (title,icon,body) => '<article class="extra-card"><span class="extra-icon">' + icon +
      '</span><div><h3>' + title + "</h3>" + body + "</div></article>";
    const ul = (items) => '<ul>' + items.map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul>";
    return [
      recipe.tips && recipe.tips.length ? card("نصايح سريعة","💡",ul(recipe.tips)) : "",
      recipe.variations && recipe.variations.length ? card("بدائل","↔",ul(recipe.variations)) : "",
      recipe.storage ? card("التخزين","❄","<p>" + esc(recipe.storage) + "</p>") : "",
      recipe.serving_tip ? card("التقديم","🍽","<p>" + esc(recipe.serving_tip) + "</p>") : "",
      recipe.equipment && recipe.equipment.length ? card("الأدوات","🍳",ul(recipe.equipment)) : ""
    ].join("");
  }

  function draw() {
    const factor = canScale ? servings / baseServings : 1;
    const image = thumbnail(recipe);
    const steps = stepCards();
    const progress = activeStepCount ? completedStepCount / activeStepCount * 100 : 0;

    root.innerHTML =
      '<a class="back-link" href="index.html">← كل الوصفات</a>' +
      '<section class="recipe-hero">' +
        (image ? '<div class="recipe-cover"><img src="' + esc(image) + '" alt="' + esc(recipe.title) +
          '" data-fallback="image-unavailable"></div>' : "") +
        '<div class="recipe-heading"><div class="recipe-kickers"><span class="tag">' + esc(recipe.category || "وصفات") +
          "</span>" + (recipe.difficulty ? '<span class="difficulty">✦ ' + esc(recipe.difficulty) + "</span>" : "") +
        "</div><h1>" + esc(recipe.title) + "</h1><p>" + esc(recipe.summary || "") + "</p>" +
        ((recipe.tags || []).length ? '<div class="mini-tags">' + recipe.tags.slice(0,4).map((x) => "<span>#" + esc(x) + "</span>").join("") + "</div>" : "") +
        '<div class="recipe-actions">' +
          (recipe.video_id ? '<button type="button" class="action-button video-action" data-seek="resume"><span aria-hidden="true">▶</span> مشاهدة الفيديو</button>'
            : recipe.source_url ? '<a class="action-button video-action" href="' + esc(recipe.source_url) + '" target="_blank" rel="noopener noreferrer"><span aria-hidden="true">▶</span> مشاهدة الفيديو</a>' : "") +
          '<button type="button" class="action-button" id="print">طباعة الوصفة</button>' +
          '<button type="button" class="action-button secondary" id="share">مشاركة</button></div></div>' +
      "</section>" + factsHTML() +
      '<div class="recipe-layout">' +
        '<aside class="ingredients-panel"><div class="panel-heading"><div><span class="section-kicker">جهّز كل حاجة الأول</span><h2>المقادير</h2></div>' +
          (canScale ? '<div class="servings-control"><button type="button" id="minus" aria-label="قلل الكمية">−</button><b>' +
            counted(servings, F_SERV) + '</b><button type="button" id="plus" aria-label="زوّد الكمية">+</button></div>' : "") +
        "</div>" + groupIngredients(factor) + "</aside>" +
        '<section class="instructions-panel"><div class="panel-heading instructions-heading"><div><span class="section-kicker">يلا نبدأ</span>' +
          '<h2>الخطوات</h2><p>علّم على كل خطوة لما تخلصها.</p></div><span class="progress-count" id="progress-count">' +
          ar(completedStepCount,0) + " من " + ar(activeStepCount,0) + "</span></div>" +
          '<div class="progress-track"><span id="progress-fill" style="width:' + progress + '%"></span></div>' +
          '<div id="step-groups">' + steps + "</div></section>" +
      "</div>" +
      (extrasHTML() ? '<section class="extras-section"><div class="panel-heading"><div><span class="section-kicker">على السريع</span><h2>حاجات تفيدك</h2></div></div>' +
        '<div class="extras-grid">' + extrasHTML() + "</div></section>" : "") +
      "";

    root.querySelectorAll(".recipe-step").forEach((li) => {
      const toggle = () => {
        const index = Number(li.dataset.step);
        if (done.has(index)) done.delete(index); else done.add(index);
        draw();
      };
      li.addEventListener("click",toggle);
      li.addEventListener("keydown",(event) => {
        if (event.key === " " || event.key === "Enter") { event.preventDefault(); toggle(); }
      });
    });
    root.querySelectorAll("[data-seek]").forEach((button) => button.addEventListener("click",(event) => {
      event.stopPropagation();
      const value = button.dataset.seek;
      // الدوك بيظهر في الجانب المقابل للمكان اللي بتقرأ فيه (المقادير يمين، الخطوات شمال)
      const side = button.closest(".ingredients-panel") ? "left" : button.closest(".instructions-panel") ? "right" : null;
      openVideo(value === "resume" ? null : Number(value), side);
    }));
    root.querySelectorAll(".tab").forEach((button) => button.addEventListener("click",() => {
      selected[button.dataset.choice] = button.dataset.option;
      draw();
    }));
    const print = document.getElementById("print");
    if (print) print.addEventListener("click",() => window.print());
    const share = document.getElementById("share");
    if (share) share.addEventListener("click",async () => {
      try {
        if (navigator.share) await navigator.share({title:recipe.title,url:location.href});
        else if (navigator.clipboard) { await navigator.clipboard.writeText(location.href); share.textContent = "اتنسخ الرابط ✓"; }
        else share.textContent = "انسخ الرابط من شريط العنوان";
      } catch (_) {}
    });
    const minus = document.getElementById("minus"), plus = document.getElementById("plus");
    if (minus) minus.addEventListener("click",() => { if (servings > 1) { servings--; draw(); } });
    if (plus) plus.addEventListener("click",() => { servings++; draw(); });
  }
  draw();
})();