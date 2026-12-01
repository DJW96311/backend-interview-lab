(() => {
  "use strict";
  const $ = (selector, scope = document) => scope.querySelector(selector);
  const main = $("#main");
  const safe = (value) =>
    String(value ?? "").replace(
      /[&<>"']/g,
      (char) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[char],
    );
  const attr = safe;
  const pictograms = {
    home: "M3 4h7v7H3z M14 4h7v4h-7z M14 12h7v8h-7z M3 15h7v5H3z",
    path: "M5 4h14v16H5z M8 8h8 M8 12h8 M8 16h5",
    concepts: "M9 3h6v5H9z M2 16h6v5H2z M16 16h6v5h-6z M12 8v4 M5 16v-4h14v4",
    plan: "M4 6h16v15H4z M7 3v5 M17 3v5 M4 11h16 M8 15h3",
    review: "M3 11a9 9 0 1 1 2.8 7 M3 5v6h6 M12 7v5l3 2",
    workshop: "M8 3h8 M10 3v6L4 19q-.5 2 2 2h12q2.5 0 2-2l-6-10V3 M7 15h10",
    coverage: "M3 4h6q2 0 3 2 1-2 3-2h6v15h-6q-2 0-3 2-1-2-3-2H3z M12 6v15",
    chinese: "M3 5h14v10H9l-4 3v-3H3z M18 9h3v11h-7l-3 2v-4",
    settings: "M3 7h8 M15 7h6 M3 17h3 M10 17h11 M11 4h4v6h-4z M6 14h4v6H6z",
    clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l3 2",
    layers: "m12 3 9 5-9 5-9-5z M3 12l9 5 9-5 M3 16l9 5 9-5",
    bars: "M5 20V12 M12 20V4 M19 20V8",
    donut: "M12 3v9h9a9 9 0 1 1-9-9 M16 3.8a9 9 0 0 1 4.3 4.3",
    grid: "M3 4h7v7H3z M14 4h7v7h-7z M3 15h7v5H3z M14 15h7v5h-7z",
  };
  const icon = (name, cls = "") => {
    const symbol = { arrow: "→", right: "›", back: "←", external: "↗" }[name];
    if (symbol) return `<span class="direction ${cls}" aria-hidden="true">${symbol}</span>`;
    const path = pictograms[name];
    return path
      ? `<svg class="ui-icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`
      : "";
  };
  const navigation = [
    ["home", "学习工作台"],
    ["path", "课程路线"],
    ["concepts", "知识全景"],
    ["plan", "学习计划"],
    ["review", "复习与记录"],
    ["workshop", "实战工坊"],
    ["coverage", "原文通读"],
    ["chinese", "中文社区资料"],
  ];
  const names = {
    ...Object.fromEntries(navigation.map(([k, v]) => [k, v])),
    lesson: "逐题练习",
    learn: "图解课堂",
    settings: "学习设置",
    plan: "学习计划",
  };
  const stageNames = {
    learning: "学习中",
    review: "待巩固",
    mastered: "已掌握",
  };
  const ratings = ["暂不掌握", "需要提示", "能解释", "能迁移"];
  const navHref = (key) => {
    if (key === "chinese") return "/coverage?collection=cn";
    return ["workshop", "coverage"].includes(key) ? "/" + key : `#${key}`;
  };
  $("#nav").innerHTML = navigation
    .map(
      ([key, label]) =>
        `<a href="${navHref(key)}" data-nav="${key}" class="nav-item">${icon(key)}<span>${label}</span></a>`,
    )
    .join("");
  $("#settings-link").innerHTML = icon("settings") + "<span>学习设置</span>";
  $("#settings-link").dataset.nav = "settings";
  $("#mobile-menu").textContent = "目录";
  const desktop = window.matchMedia("(min-width:721px)");
  const sidebar = $("#sidebar");
  const menu = $("#mobile-menu");
  const setMenu = (open, restoreFocus = false) => {
    document.body.classList.toggle("nav-open", open);
    $("#side-overlay").hidden = !open;
    $(".workspace").inert = open;
    sidebar.inert = !open && !desktop.matches;
    menu.setAttribute("aria-expanded", String(open));
    if (open) (sidebar.querySelector("[aria-current=page]") || $("#close-menu")).focus();
    if (restoreFocus && !desktop.matches) menu.focus();
  };
  setMenu(false);
  menu.addEventListener("click", () => setMenu(true));
  $("#close-menu").addEventListener("click", () => setMenu(false, true));
  $("#side-overlay").addEventListener("click", () => setMenu(false, true));
  sidebar.addEventListener("click", (event) => {
    if (document.body.classList.contains("nav-open") && event.target.closest("a")) {
      setMenu(false, true);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (!document.body.classList.contains("nav-open")) return;
    if (event.key === "Escape") setMenu(false, true);
    if (event.key !== "Tab") return;
    const links = [...sidebar.querySelectorAll("a, button")];
    const first = links[0], last = links.at(-1);
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
  desktop.addEventListener("change", () => setMenu(false));
  $(".skip").addEventListener("click", (event) => {
    event.preventDefault();
    main.focus();
  });

  let state = null,
    lessonById = new Map(),
    sourceById = new Map(),
    timer,
    refreshRequest = 0;
  const resultByLesson = new Map();
  let openFollowup = "",
    coach = null,
    coachBusy = false,
    coachError = "";
  const inflight = new Set(),
    requestIds = new Map();
  const route = () => {
    const [view = "home", encoded = "", practice = "question"] = location.hash
      .slice(1)
      .split("/");
    let id;
    try {
      id = decodeURIComponent(encoded);
    } catch {
      id = "";
    }
    return {
      view: view || "home",
      id,
      practice: ["question", "followup", "transfer"].includes(practice)
        ? practice
        : "question",
    };
  };
  const lessonHref = (id, practice = "question") =>
    `#lesson/${encodeURIComponent(id)}/${practice}`;
  const safeUrl = (value) => {
    try {
      const u = new URL(value);
      return u.protocol === "https:" ? attr(u.href) : "#";
    } catch {
      return "#";
    }
  };
  const today = () => state.today;
  const prettyDate = (date, full = false) => {
    if (!date) return "—";
    const d = new Date(`${date.slice(0, 10)}T12:00:00`);
    return Number.isNaN(+d)
      ? safe(date)
      : new Intl.DateTimeFormat("zh-CN", {
          ...(full ? { year: "numeric", weekday: "short" } : {}),
          month: "long",
          day: "numeric",
        }).format(d);
  };
  const info = (id) => lessonById.get(String(id));
  const progress = (id) => state.progress?.[id];
  const attempts = (id) =>
    (state.attempts || [])
      .filter((a) => id === undefined || String(a.lesson_id) === String(id))
      .sort((a, b) => b.id - a.id);
  const plan = () =>
    [...(state.plan || [])].sort((a, b) => a.date.localeCompare(b.date));
  const dueReviews = () =>
    Object.entries(state.progress || {}).filter(
      ([, v]) => v.due_date && v.due_date <= today(),
    );
  const button = (label, href, ico = "arrow", style = "outline") =>
    `<a class="btn ${style}" href="${attr(href)}">${icon(ico)}${safe(label)}</a>`;
  function pageHead(title, subtitle, action = "") {
    return `<div class="page-head"><div><h1>${safe(title)}</h1>${subtitle ? `<p class="subtitle">${safe(subtitle)}</p>` : ""}</div>${action}</div>`;
  }
  function tag(label, cls = "") {
    return `<span class="tag ${cls}">${safe(label)}</span>`;
  }
  function hint(message) {
    return `<div class="notice">${icon("bulb")}<span>${safe(message)}</span></div>`;
  }
  function toast(message) {
    clearTimeout(timer);
    $("#toast").textContent = message;
    timer = setTimeout(() => ($("#toast").textContent = ""), 3500);
  }
  async function api(url, method = "GET", data) {
    let response;
    try {
      response = await fetch(url, {
        method,
        headers: data ? { "Content-Type": "application/json" } : {},
        body: data ? JSON.stringify(data) : undefined,
        cache: "no-store",
      });
    } catch {
      throw Error("无法连接本机服务，请确认服务正在运行后重试。");
    }
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = payload.detail;
      throw Error(
        typeof detail === "string"
          ? detail
          : Array.isArray(detail)
            ? detail.map((row) => row.msg).join("；")
            : `请求失败（${response.status}）`,
      );
    }
    return payload;
  }
  async function refresh({ preserveClassroom = false } = {}) {
    const sequence = ++refreshRequest;
    const next = await api("/api/state");
    if (sequence !== refreshRequest) return;
    state = next;
    coach = null;
    coachError = "";
    lessonById = new Map();
    sourceById = new Map((state.sources || []).map((s) => [String(s.id), s]));
    (state.modules || []).forEach((m, mi) =>
      (m.lessons || []).forEach((l, li) =>
        lessonById.set(String(l.id), { l, m, mi, li }),
      ),
    );
    $("#top-date").textContent = prettyDate(state.today, true);
    if (!preserveClassroom || !["learn", "lesson"].includes(route().view)) render();
  }
  const learningHref = (id) => "#learn/" + encodeURIComponent(id);
  const reader = window.createLessonReader({
    safe,
    info,
    api,
    learningHref,
    lessonHref,
    pageHead,
    button,
    main,
    source: (id) => sourceById.get(id),
    sourceRow,
    lessons: () => [...lessonById.values()],
  });
  const atlas = window.createKnowledgeAtlas({
    main, api, safe, info, progress, render, aliases: reader.aliases,
    lessons: () => [...lessonById.values()], modules: () => state.modules, source: id => sourceById.get(id),
  });
  function interactionHref(id, item = plan().find((row) => row.lesson_id === id)) {
    if (item?.basis === "board") return "/boards/" + encodeURIComponent(id) + "?retry=1";
    if (item?.basis === "prediction") return "/?redo=prediction" + learningHref(id);
    if (item?.interaction !== "transfer") return learningHref(id);
    const seen = new Set(attempts(id).map(a => a.prompt));
    const lesson = info(id)?.l;
    if (lesson && seen.has(lesson.transfer)) {
      const follow = attempts(id).find(a => a.followup)?.followup || lesson.followup;
      if (follow && !seen.has(follow)) return lessonHref(id, "followup");
      if (!seen.has(lesson.question)) return lessonHref(id, "question");
    }
    return lessonHref(id, "transfer");
  }
  function taskRow(p, showReason = false) {
    const entry = info(p.lesson_id);
    if (!entry) return "";
    const { l, m } = entry;
    return `<a class="task" href="${attr(interactionHref(l.id, p))}"><span><span class="task-title">${safe(l.title)}</span><span class="task-sub">${tag(p.basis === "board" ? "操作卡巩固" : p.basis === "prediction" ? "课堂巩固" : p.kind === "review" ? "复习" : "新学", p.kind === "review" ? "review" : "")} ${safe(m.title)} · ${safe(p.minutes)} 分钟</span>${showReason || p.basis ? `<span class="task-sub">${safe(p.reason)}</span>` : ""}</span>${icon("right", "ico-end")}</a>`;
  }
  function moduleTrail(entry) {
    const { m, li } = entry;
    const start = Math.max(0, Math.min(li - 1, m.lessons.length - 3));
    const nearby = m.lessons.slice(start, start + 3);
    const nodes = nearby
      .map((lesson, i) => {
        const active = start + i === li;
        return `<li class="trail-step${active ? " here" : ""}"><a href="${attr(learningHref(lesson.id))}" ${active ? 'aria-current="step"' : ""}><span class="trail-dot">${String(start + i + 1).padStart(2, "0")}</span><span class="trail-name">${safe(lesson.title)}</span></a></li>`;
      })
      .join("");
    return `<figure class="module-trail"><figcaption><span>${icon("path")} 模块内路线</span><a href="#path/${encodeURIComponent(m.id)}">全部 ${m.lessons.length} 节 ↗</a></figcaption>
        <div class="trail-plot"><svg class="trail-wire" viewBox="0 0 600 160" preserveAspectRatio="none" aria-hidden="true"><path d="M100 110 C195 110 205 77 300 77 S405 44 500 44"/></svg><ol>${nodes}</ol></div></figure>`;
  }
  function weekDays(days) {
    const start = new Date(today() + "T00:00:00Z");
    return Array.from({ length: 7 }, (_, i) => {
      const day = new Date(start);
      day.setUTCDate(start.getUTCDate() + i);
      const date = day.toISOString().slice(0, 10);
      const items = days.get(date) || [];
      const weekday = day.getUTCDay();
      const budget =
        weekday === 0 || weekday === 6
          ? state.settings.weekend_minutes
          : state.settings.weekday_minutes;
      const review = items.reduce((n, p) => n + (p.kind === "review" ? p.minutes : 0), 0);
      const total = items.reduce((n, p) => n + p.minutes, 0);
      return { date, weekday, items, count: items.length, budget, review, total };
    });
  }
  function planByDay(schedule) {
    const days = new Map();
    for (const item of schedule) {
      if (!days.has(item.date)) days.set(item.date, []);
      days.get(item.date).push(item);
    }
    return days;
  }
  function weekChart(days) {
    const week = weekDays(days);
    const total = week.reduce((n, day) => n + day.total, 0);
    const max = Math.max(1, ...week.map((d) => d.total));
    const cols = week
      .map((d, i) => {
        const name = i ? "周" + "日一二三四五六"[d.weekday] : "今天";
        return `<a class="week-col" href="#plan/${d.date}" aria-label="${d.date}，排课 ${d.total} 分钟">
          <b>${d.total}</b><span class="col-space" aria-hidden="true"><i style="--height:${(100 * d.total) / max}%;--review:${d.total ? (100 * d.review) / d.total : 0}%"></i></span><small>${name}</small></a>`;
      })
      .join("");
    return `<section class="studio-card week-card"><header><h2>${icon("bars")} 未来七天</h2><a class="card-link" href="#plan">学习计划 ↗</a></header>
        <div class="chart-caption"><strong>${total} <small>分钟</small></strong><span>计划学习量</span></div>
        <div class="week-columns">${cols}</div><div class="chart-key"><span><i class="new-key"></i>新课</span><span><i class="review-key"></i>复习</span></div></section>`;
  }
  function progressChart(all) {
    const numbers = { mastered: 0, learning: 0, unstarted: 0 };
    all.forEach(({ l }) => {
      const stage = progress(l.id)?.stage;
      numbers[stage === "mastered" ? "mastered" : stage ? "learning" : "unstarted"]++;
    });
    const total = all.length;
    const first = total ? (100 * numbers.mastered) / total : 0;
    const studied = total - numbers.unstarted;
    const after = total ? (100 * studied) / total : 0;
    const rows = [
      ["mastered", "已掌握"],
      ["learning", "练习中"],
      ["unstarted", "待学习"],
    ]
      .map(
        ([key, label]) =>
          `<div><dt><i class="key-${key}"></i>${label}</dt><dd>${numbers[key]}<small>节</small></dd></div>`,
      )
      .join("");
    return `<section class="studio-card progress-card"><header><h2>${icon("donut")} 课程进度</h2><a class="card-link" href="#concepts">知识全景 ↗</a></header>
        <div class="progress-body"><div class="progress-ring" style="--mastered:${first}%;--studied:${after}%" aria-hidden="true"><div><strong>${total}</strong><span>总课时</span></div></div><dl class="progress-key" aria-label="共 ${total} 课时">${rows}</dl></div></section>`;
  }
  function dashboard() {
    const all = [...lessonById.values()];
    const schedule = plan();
    const daily = schedule.filter((p) => p.date <= today());
    const planned = daily[0] || schedule[0];
    const first = planned ? info(planned.lesson_id) : all.find(({ l }) => !progress(l.id)) || all[0];
    const future = planned && planned.date > today();
    const extra = daily.slice(1);
    return `<div class="studio-heading"><h1>学习工作台</h1><span class="studio-date">${icon("plan")}${prettyDate(today(), true)}</span></div>
        ${
          first
            ? `<section class="course-hero"><div class="hero-copy"><p class="hero-kicker"><i></i>${future ? "下次学习" : planned?.kind === "review" ? "今日复习" : "今日课程"}</p>
        <h2>${safe(first.l.title)}</h2><div class="hero-meta"><span>${icon("layers")}${safe(first.m.title)}</span><span>${icon("clock")}${safe(planned?.minutes ?? 15)} 分钟</span>${future ? `<span>${prettyDate(planned.date)}</span>` : ""}</div>
        ${planned?.basis ? `<p>${safe(planned.reason)}</p>` : ""}
        <a class="hero-start" href="${attr(interactionHref(first.l.id, planned))}">${planned?.basis === "board" ? "重做操作卡" : planned?.basis === "prediction" ? "开始课堂巩固" : planned?.kind === "review" ? "开始复习" : "进入图解课堂"} <span aria-hidden="true">→</span></a></div>${moduleTrail(first)}</section>`
            : '<p class="empty">暂无课程。</p>'
        }
        <div class="studio-charts">${weekChart(planByDay(schedule))}${progressChart(all)}</div>
        ${extra.length ? `<section class="studio-card today-extra"><header><h2>今天的其他安排</h2><a class="card-link" href="#plan">全部计划 ↗</a></header>${extra.map((p) => taskRow(p)).join("")}</section>` : ""}
        ${state.revision_note ? `<details class="plan-note"><summary>最近的计划调整</summary>${hint(state.revision_note)}</details>` : ""}`;
  }
  function workedGuide(m) {
    const g = m.guide;
    if (!g) return "";
    const content = (value) =>
      Array.isArray(value)
        ? value.map((x) => safe(x)).join("<br>")
        : safe(value);
    return `<details class="guide worked"><summary>跟着做一遍 · ${safe(g.title)}</summary><div class="lesson-text">${content(g.scenario)}</div><pre><code>${content(g.example)}</code></pre><div class="lesson-text"><b>一起推演</b><br>${content(g.walkthrough)}</div><div class="lesson-text"><b>自己试试</b><br>${content(g.check)}</div></details>`;
  }
  function routeMatches(query, showAll = false) {
    const keyword = query.trim().toLocaleLowerCase();
    const found = [...lessonById.values()].filter(({ l, m }) =>
      [m.title, l.title, l.question, ...reader.aliases(l.id)]
        .join(" ")
        .toLocaleLowerCase()
        .includes(keyword),
    );
    const rows = (showAll ? found : found.slice(0, 12))
      .map(
        ({ l, m }) =>
          `<a class="path-result" href="${attr(learningHref(l.id))}"><strong>${safe(l.title)}</strong><span>${safe(m.title)}</span>${icon("right")}</a>`,
      )
      .join("");
    return `<div class="result-caption" role="status">${found.length ? "找到 " + found.length + " 节课" : "没有匹配的课时"}</div>${rows}${!showAll && found.length > 12 ? '<button type="button" data-more-lessons>显示全部</button>' : ""}`;
  }
  function pathView(moduleId) {
    const module =
      state.modules.find((m) => m.id === moduleId) ||
      info(plan()[0]?.lesson_id)?.m ||
      state.modules[0];
    if (!module) return pageHead("课程路线", "") + '<p class="empty">暂无课程。</p>';
    const query = history.state?.courseQuery || "";
    const modules = state.modules
      .map(
        (m, i) =>
          `<a href="#path/${encodeURIComponent(m.id)}" ${m === module ? 'aria-current="page"' : ""}><span>${String(i + 1).padStart(2, "0")}</span>${safe(m.title)}</a>`,
      )
      .join("");
    const rows = module.lessons
      .map((l, i) => {
        const stage = progress(l.id)?.stage;
        return `<li><a href="${attr(learningHref(l.id))}"><span class="unit-index">${String(i + 1).padStart(2, "0")}</span><strong>${safe(l.title)}</strong>${tag(stageNames[stage] || "未开始", stage || "")}${icon("right")}</a></li>`;
      })
      .join("");
    const mastered = module.lessons.filter((l) => progress(l.id)?.stage === "mastered").length;
    return (
      pageHead("课程路线", "", button("知识全景", "#concepts", "concepts")) +
      `<label class="path-search"><span>搜索课时</span><input id="course-query" type="search" value="${attr(query)}" placeholder="输入课程名、问题或术语"></label>
        <section id="catalog-hits" class="studio-card" ${query ? "" : "hidden"}>${query ? routeMatches(query) : ""}</section>
        <div id="catalog-browser" ${query ? "hidden" : ""}><section class="catalog-modules"><h2>模块目录 <small>${state.modules.length}</small></h2>
        <nav aria-label="选择课程模块">${modules}</nav></section><section class="catalog-lessons"><header><div><h2 tabindex="-1">${safe(module.title)}</h2><p>${module.lessons.length} 节课 · 已掌握 ${mastered} 节</p></div>
        <a class="card-link" href="#concepts/${encodeURIComponent(module.id)}">看模块图 ↗</a></header>
        <ol>${rows}</ol><details class="guide"><summary>模块简介</summary><p>${safe(module.summary)}</p></details>${workedGuide(module)}</section></div>`
    );
  }
  function sourceRow(s, showPath = false) {
    const local = s.doc_id
      ? "/library/doc/" + encodeURIComponent(s.doc_id)
      : "";
    const file = s.url.split("/blob/")[1]?.split("/").slice(1).join("/");
    return `<div class="source" data-search-row data-query="${attr([s.title, s.repo, file].join(" "))}"><h3><a href="${local || safeUrl(s.url)}">${safe(s.title)} ${icon("book")}</a></h3><small>${safe(s.repo)} · ${local ? "本地归档" : "GitHub"}</small>${showPath && file ? `<code>${safe(file)}</code>` : ""}${s.date ? `<a class="link" href="/library/source/${encodeURIComponent(s.id)}">本地原引用版本 · ${safe(s.date)}</a>　` : ""}<a class="link" href="${safeUrl(s.url)}" target="_blank" rel="noopener noreferrer">${s.date ? "原引用版本 · " + safe(s.date) : "查看 GitHub 固定版本"} ↗</a></div>`;
  }
  function sourcesView() {
    return (
      pageHead(
        "资料索引",
        `${state.sources.length} 份课堂引用资料。进入原文通读可查完整目录及近一年变动。`,
        button("原文通读", "/coverage", "source"),
      ) +
      `<div class="toolbar"><label class="search">搜索资料<input data-search="sources" aria-label="搜索资料" placeholder="搜索主题、仓库或文件名"></label></div><section class="panel">${state.sources.map((s) => sourceRow(s, true)).join("")}<p id="search-empty" class="empty" hidden>没有匹配的资料。</p></section>`
    );
  }
  function historyRow(a, linkLesson = false) {
    const entry = info(a.lesson_id);
    return `<details class="history-item"><summary>${linkLesson ? safe(entry?.l.title || a.lesson_id) : safe(ratings[a.score])} · ${safe(String(a.created_at).replace("T", " ").slice(0, 16))}</summary><small>${safe(ratings[a.score])} · ${a.mode === "ai" ? "AI 评阅" : "自评"}</small>${a.prompt ? `<p class="lesson-text"><b>题目</b>　${safe(a.prompt)}</p>` : ""}<p class="lesson-text"><b>我的回答</b>　${safe(a.answer)}</p><p class="lesson-text"><b>反馈</b>　${safe(a.feedback)}</p>${a.followup ? `<p class="lesson-text"><b>追问</b>　${safe(a.followup)}</p>` : ""}${linkLesson ? `<a class="link" href="${attr(lessonHref(a.lesson_id, "transfer"))}">做迁移练习 ${icon("arrow")}</a>` : ""}</details>`;
  }
  const draftKey = (id, prompt) => `stack-studio.draft.v1.${id}.${prompt}`;
  function loadDraft(key) {
    try {
      return localStorage.getItem(key) || "";
    } catch {
      return "";
    }
  }
  function setDraft(key, value) {
    try {
      if (value) localStorage.setItem(key, value);
      else localStorage.removeItem(key);
    } catch {
      /* Inputs remain available in this tab. */
    }
  }
  function lessonView(id, practice) {
    const entry = info(id);
    if (!entry)
      return pageHead(
        "未找到练习",
        "请从课程路线选择一节练习。",
        button("课程路线", "#path", "back"),
      );
    const { l, m, mi, li } = entry;
    const history = attempts(id),
      result = resultByLesson.get(id);
    const follow = history.find((a) => a.followup)?.followup || l.followup;
    if (practice === "followup" && !openFollowup) openFollowup = follow;
    const prompt =
      (practice === "transfer"
        ? l.transfer
        : practice === "followup"
          ? openFollowup
          : l.question) || l.question;
    const generalRubric = [
      "先直接回答这次追问，并说明结论成立的条件。",
      "讲清关键机制，用例子、代码或可观察到的结果支撑判断。",
      "指出一个边界条件，说明会怎样验证或改进。",
    ];
    const points =
      practice === "question"
        ? l.points
        : practice === "transfer"
          ? l.transfer_points || generalRubric
          : prompt === l.followup && l.followup_points
            ? l.followup_points
            : generalRubric;
    const dk = draftKey(id, prompt),
      recent = history[0],
      scheduled = plan().find((p) => String(p.lesson_id) === id);
    const sourceHTML = (l.sources || [])
      .map((s) => sourceById.get(String(s)))
      .filter(Boolean)
      .map((s) => sourceRow(s))
      .join("");
    const position = Array.from(lessonById.keys()),
      next = position[position.indexOf(id) + 1];
    const show = result && result.prompt === prompt;
    return (
      pageHead(
        l.title,
        `模块 ${String(mi + 1).padStart(2, "0")} · ${m.title}　/　第 ${li + 1} 节`,
        button("课程路线", `#path/${encodeURIComponent(m.id)}`, "back"),
      ) +
      `<div class="detail-grid"><div class="lesson-main"><section class="panel"><div class="tabs" aria-label="练习类型">${[
        ["question", "场景题"],
        ["followup", "面试追问"],
        ["transfer", "迁移练习"],
      ]
        .map(
          ([k, t]) =>
            `<a class="pill-button ${practice === k ? "selected" : ""}" href="${attr(lessonHref(id, k))}" ${practice === k ? 'aria-current="page"' : ""}>${t}</a>`,
        )
        .join(
          "",
        )}</div>${history.some(a => a.prompt === prompt) ? '<p class="help">同题复述 · 可以对照上次的解释。</p>' : '<p class="help">这是你首次正式作答这道题。</p>'}<h2 class="lesson-prompt lesson-text">${safe(prompt)}</h2>${button("从零学 · 图文讲解", learningHref(id), "book")}<details class="guide"><summary>${practice === "question" ? "先教我" : "回顾原题原理"}</summary><div class="lesson-text">${safe(l.teach)}</div></details>${li === 0 ? workedGuide(m) : ""}<form id="answer-form" data-lesson="${attr(id)}" data-prompt="${attr(prompt)}"><label class="small-head" for="answer">我的回答</label><textarea class="writing-area" id="answer" aria-describedby="answer-help answer-error" required minlength="1" maxlength="12000" placeholder="可用自己的话说明概念、实现策略和异常处理。涉及算法时，可写思路或伪代码。">${safe(loadDraft(dk))}</textarea><p class="help" id="answer-help">草稿自动保存在此浏览器。提交后可在答题记录中回看。</p><div class="btn-row"><button class="btn primary" type="button" id="self-review">${icon("checklist")}对照要点自评</button>${state.ai.configured ? `<button class="btn outline" type="submit" data-mode="ai" ${inflight.has(id) ? "disabled" : ""}>${icon("bolt")}请 AI 评阅</button>` : `<a class="link" href="#settings">配置 AI 评阅 ${icon("right")}</a>`}</div><div id="self-panel" class="feedback" hidden><h3>对照本轮要点</h3><ul>${(points || []).map((t) => `<li>${safe(t)}</li>`).join("")}</ul><p class="help">根据本次独立表达程度选择评分，提交后更新复习安排。</p><div class="btn-row">${ratings.map((r, i) => `<button type="submit" data-mode="self" data-score="${i}" class="pill-button">${i} · ${r}</button>`).join("")}</div></div><div id="answer-error" role="alert"></div></form>${show ? `<div class="feedback" id="last-feedback"><h3>${result.mode === "ai" ? "AI 反馈" : "已记录本次作答"}　${tag(ratings[result.score])}</h3><p class="lesson-text">${safe(result.feedback)}</p>${result.followup ? `<p class="lesson-text"><b>追问</b>　${safe(result.followup)}</p>` : ""}<p class="help">下次复习 ${prettyDate(progress(id)?.due_date)} · ${safe(scheduled?.reason || state.revision_note || "已更新学习计划")}</p><div class="btn-row">${practice !== "followup" ? button("回答追问", lessonHref(id, "followup"), "chat") : result.followup && result.followup !== prompt ? `<button type="button" class="btn outline" id="next-followup">${icon("chat")}回答新追问</button>` : ""}${practice !== "transfer" ? button("换个场景再答", lessonHref(id, "transfer"), "bolt") : ""}${next ? button("下一节图解课", learningHref(next), "arrow") : ""}</div></div>` : ""}</section><section class="panel"><h2>本节答题记录</h2>${history.length ? history.map((a) => historyRow(a)).join("") : "<div class='empty'>提交第一份回答后，可在这里查看自己的原话与反馈。</div>"}</section></div><aside class="lesson-side"><section class="panel"><h2>学习安排</h2>${tag(stageNames[progress(id)?.stage] || "未开始")}<p class="help">${recent ? `上次表现 · ${safe(ratings[recent.score])}` : "完成练习后会生成复习安排。"}</p>${scheduled ? hint(`${prettyDate(scheduled.date)} · ${scheduled.reason}`) : ""}<form id="schedule-form" data-lesson="${attr(id)}"><label class="field" style="margin-top:12px">手动安排日期<input type="date" name="date" required min="${attr(today())}" value="${attr(scheduled?.date || today())}"></label><div class="btn-row"><button class="btn outline" type="submit">保存日期</button><button class="link" id="auto-schedule" type="button">恢复自动</button></div></form></section><section class="panel"><h2>本节资料</h2>${sourceHTML || "<small>本节为原创综合练习。</small>"}</section></aside></div>`
    );
  }
  function scoredHistory(records) {
    if (!records.length) return '<p class="empty">完成一次练习后，这里会显示作答与反馈。</p>';
    const counts = ratings.map((_, i) => records.filter((r) => r.score === i).length);
    const selected = history.state?.scoreFilter;
    const filtered = Number.isInteger(selected)
      ? records.filter((r) => r.score === selected)
      : records;
    const buttons = counts
      .map(
        (count, i) =>
          `<button type="button" data-score-filter="${i}" aria-pressed="${selected === i}"><span>${safe(ratings[i])}</span><i aria-hidden="true"><b style="width:${(100 * count) / records.length}%"></b></i><strong>${count} 次</strong></button>`,
      )
      .join("");
    return `<figure class="score-chart"><figcaption>作答评分分布</figcaption>${buttons}</figure>
        <div class="review-records"><header><h2>${Number.isInteger(selected) ? safe(ratings[selected]) : "作答记录"}</h2>${Number.isInteger(selected) ? '<button type="button" data-score-filter="all">显示全部</button>' : ""}</header>${filtered.map((a) => historyRow(a, true)).join("") || '<p class="empty">暂无此评分的作答。</p>'}</div>`;
  }
  function reviewView(tab) {
    const hist = attempts(),
      due = dueReviews().sort((a, b) =>
        a[1].due_date.localeCompare(b[1].due_date),
      );
    const tricky = Object.entries(state.progress || {}).filter(
      ([, p]) => p.score <= 1,
    );
    const active = ["due", "weak", "history"].includes(tab) ? tab : "due";
    const rows = active === "weak" ? tricky : due;
    return (
      pageHead("复习与记录", "", button("查看练习复盘", "/replay", "layers")) +
      `<div class="tabs">${[
        ["due", "到期复习", due.length],
        ["weak", "薄弱练习", tricky.length],
        ["history", "全部作答", hist.length],
      ]
        .map(
          ([k, v, n]) =>
            `<a class="pill-button ${active === k ? "selected" : ""}" href="#review/${k}" ${active === k ? 'aria-current="page"' : ""}>${v} ${n}</a>`,
        )
        .join(
          "",
        )}</div><section class="panel">${active === "history" ? scoredHistory(hist) : rows.length ? rows.map(([id, p]) => `<a class="task" href="${attr(interactionHref(id))}"><span><span class="task-title">${safe(info(id)?.l.title || id)}</span><span class="task-sub">${safe(ratings[p.score])} · 复习日 ${prettyDate(p.due_date)}</span></span>${icon("right", "ico-end")}</a>`).join("") : `<p class="empty">${active === "weak" ? "目前没有需要提示的练习。" : "今天没有到期的复习。已练习的题目会在安排的日期出现。"}</p>`}</section>`
    );
  }
  function coachPanel() {
    const options = (coach?.items || []).filter((item) => info(item.lesson_id));
    return `<section class="panel"><div class="panel-head"><h2>AI 学习建议</h2>${state.ai.configured ? `<button class="btn outline" id="ask-coach" ${coachBusy ? "disabled" : ""}>${icon("bolt")}${coachBusy ? "正在分析…" : coach ? "重新分析" : "分析当前计划"}</button>` : `<a class="link" href="#settings">配置 DeepSeek ${icon("right")}</a>`}</div><p class="module-intro">${state.ai.configured ? "根据你的作答和时间预算推荐接下来的课。" : "配置 DeepSeek 后可获取个性化建议。"}</p>${coachError ? `<p class="error" role="alert">${safe(coachError)}</p>` : ""}${coach ? `<p class="lesson-text">${safe(coach.summary)}</p>` : ""}${options.map((item) => `<a class="task" href="${attr(lessonHref(item.lesson_id))}"><span><b class="task-title">${safe(info(item.lesson_id).l.title)}</b><span class="task-sub">${prettyDate(item.date)} · ${safe(item.reason)}</span></span>${icon("right", "ico-end")}</a>`).join("")}</section>`;
  }
  function planWeek(days, selected) {
    const week = weekDays(days);
    const active = week.find((day) => day.date === selected) || week[0];
    const scale = Math.max(1, ...week.map((day) => Math.max(day.budget, day.total)));
    const width = (minutes) => ((100 * minutes) / scale).toFixed(2) + "%";
    const rows = week
      .map(({ date, weekday, budget, review, total }, i) => {
        const label =
          (i === 0 ? "今天" : "周" + "日一二三四五六"[weekday]) +
          " " +
          date.slice(5).replace("-", "/");
        return `<a class="week-axis" href="#plan/${date}" ${date === active.date ? 'aria-current="date"' : ""}>
          <span>${label}</span><span class="plan-week-track" aria-hidden="true"><i class="plan-week-new" style="width:${width(total - review)}"></i><i class="plan-week-review" style="width:${width(review)}"></i><i class="plan-week-budget" style="left:${width(budget)}"></i></span><span class="plan-week-total">${total} / ${budget} 分</span></a>`;
      })
      .join("");
    return `<div class="week-layout"><section class="studio-card plan-week"><header><h2>${icon("bars")} 七天学习量</h2></header>
        <div class="plan-week-key"><span><i class="plan-week-new"></i>新课</span><span><i class="plan-week-review"></i>复习</span><span><i class="plan-week-budget"></i>每日预算</span></div>${rows}</section>
        <div class="agenda-stack"><section class="studio-card day-agenda"><header><h2 tabindex="-1">${active.date === today() ? "今日安排" : prettyDate(active.date) + "的安排"}</h2></header><p class="agenda-total">${active.count} 节 · ${active.total} 分钟</p>
        ${active.total > active.budget ? `<p class="notice">超过当日预算 ${active.total - active.budget} 分钟</p>` : ""}
        ${active.items.map((p) => taskRow(p, true)).join("") || '<p class="empty">当天没有排课。</p>'}</section>${coachPanel()}</div></div>`;
  }
  function planView(selected) {
    const days = planByDay(plan());
    const months = new Map();
    for (const [date, items] of days) {
      const key = date.slice(0, 7);
      if (!months.has(key)) months.set(key, []);
      months.get(key).push([date, items]);
    }
    const calendar = [...months]
      .map(([month, dates]) => {
        const rows = dates
          .map(
            ([date, items]) =>
              `<details id="plan-day-${attr(date)}" class="plan-group"><summary>${prettyDate(date)}<span class="count">${items.length} 节 · ${items.reduce((sum, p) => sum + p.minutes, 0)} 分钟</span>${icon("right", "caret")}</summary>${items.map((p) => taskRow(p, true)).join("")}</details>`,
          )
          .join("");
        return `<details class="plan-month"><summary>${month.slice(0, 4)} 年 ${Number(month.slice(5))} 月<span>${dates.length} 个学习日</span></summary>${rows}</details>`;
      })
      .join("");
    return (
      pageHead("学习计划", "", button("学习设置", "#settings", "settings")) +
      planWeek(days, selected) +
      `<section class="panel"><h2>按月查排期</h2>${state.revision_note ? hint(state.revision_note) : ""}${calendar || '<p class="empty">目前没有待安排的课。</p>'}</section>`
    );
  }
  function settingsView() {
    const s = state.settings;
    return (
      pageHead("学习设置", "调整可投入的时间和面试目标，系统会据此更新排期。") +
      `<div class="settings-grid"><section class="panel"><h2>备考节奏</h2><p><a class="link" href="/memory">查看学习经历、纠正老师的教学偏好 →</a></p><form id="settings-form"><div class="fields"><label class="field">工作日 · 分钟 / 天<input name="weekday_minutes" type="number" min="10" max="480" step="1" required value="${attr(s.weekday_minutes)}"></label><label class="field">周末 · 分钟 / 天<input name="weekend_minutes" type="number" min="10" max="480" step="1" required value="${attr(s.weekend_minutes)}"></label></div><label class="field">目标面试日（可选）<input name="goal_date" type="date" min="${attr(today())}" value="${attr(s.goal_date || "")}"></label><p class="help">未设日期时，持续按你的学习节奏安排。</p><div class="btn-row"><button class="btn primary" type="submit">保存学习设置</button></div></form></section><section class="panel"><h2>AI 评阅</h2>${tag(state.ai.configured ? "密钥已配置" : "待配置", state.ai.configured ? "mastered" : "")}<p class="module-intro" style="margin-top:12px">当前模型 <b class="mono">${safe(state.ai.model)}</b></p><p class="help">在项目的 <code>.env</code> 中设置 <code>DEEPSEEK_API_KEY</code>，刷新页面后生效。点击「请 AI 评阅」会将本题题目、要点和作答发给模型。</p><p class="help">使用「对照要点自评」也能保存作答并更新复习计划。</p></section></div>`
    );
  }
  function render() {
    if (!state) return;
    const { view, id, practice } = route();
    main.dataset.view = view;
    const tab = ["lesson", "learn"].includes(view)
      ? "path"
      : view;
    document.querySelectorAll("[data-nav]").forEach((link) => {
      const match = link.dataset.nav === tab;
      link.classList.toggle("active", match);
      if (match) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    $("#breadcrumb").textContent = names[view] || names.home;
    document.title = `${names[view] || names.home} · 栈间`;
    const pages = {
      home: dashboard,
      path: () => pathView(id),
      lesson: () => lessonView(id, practice),
      learn: () => reader.page(id),
      concepts: () => atlas.page(id),
      review: () => reviewView(id),
      sources: sourcesView,
      settings: settingsView,
      plan: () => planView(id),
    };
    main.innerHTML = (pages[view] || dashboard)();
    if (view === "path") {
      const nav = main.querySelector(".catalog-modules nav");
      const selected = nav?.querySelector('[aria-current]');
      if (selected && nav.clientHeight) nav.scrollTop=Math.max(0, selected.offsetTop - nav.clientHeight/2);
    }
  }
  function showError(form, error) {
    const slot =
      form.querySelector("[role=alert]") ||
      form.appendChild(document.createElement("div"));
    slot.setAttribute("role", "alert");
    slot.className = "error";
    slot.textContent = error.message || String(error);
  }
  function toggleBusy(form, busy) {
    form.querySelectorAll("button").forEach((b) => (b.disabled = busy));
  }
  main.addEventListener("input", (event) => {
    const t = event.target;
    if (t.id === "answer") {
      const f = t.form;
      setDraft(draftKey(f.dataset.lesson, f.dataset.prompt), t.value);
    }
    if (t.id === "course-query") {
      const q=t.value.trim();
      history.replaceState({...history.state,courseQuery:q},"");
      const hits=main.querySelector("#catalog-hits");
      hits.hidden=!q; hits.innerHTML=q?routeMatches(q):"";
      main.querySelector("#catalog-browser").hidden=Boolean(q);
      return;
    }
    if (t.dataset.search) {
      const q = t.value.trim().toLocaleLowerCase();
      const rows = [...main.querySelectorAll("[data-search-row]")];
      rows.forEach(
        (row) =>
          (row.hidden = !row.dataset.query.toLocaleLowerCase().includes(q)),
      );
      $("#search-empty").hidden = rows.some((row) => !row.hidden);
    }
  });
  main.addEventListener("click", async (event) => {
    const btn = event.target.closest("button");
    if (!btn) return;
    if (btn.hasAttribute("data-score-filter")) {
      const selected=Number(btn.dataset.scoreFilter);
      const scoreFilter=Number.isInteger(selected) && history.state?.scoreFilter!==selected ? selected : null;
      history.replaceState({...history.state, scoreFilter}, "");
      render();
      main.querySelector('[data-score-filter="'+(Number.isInteger(selected)?selected:0)+'"]')?.focus({preventScroll:true});
      return;
    }
    if (btn.hasAttribute("data-more-lessons")) {
      const list=main.querySelector("#catalog-hits");
      const shown=list.querySelectorAll("a").length;
      list.innerHTML=routeMatches(main.querySelector("#course-query").value,true);
      list.querySelectorAll("a")[shown]?.focus();
      return;
    }
    if (btn.id === "next-followup") {
      openFollowup = resultByLesson.get(route().id)?.followup || "";
      render();
      $("#answer")?.focus();
    } else if (btn.id === "ask-coach") {
      if (coachBusy) return;
      coachBusy = true;
      coachError = "";
      render();
      try {
        coach = await api("/api/coach-plan", "POST");
      } catch (e) {
        coachError = e.message;
      } finally {
        coachBusy = false;
        if (route().view === "plan") render();
      }
    } else if (btn.id === "self-review") {
      $("#self-panel").hidden = !$("#self-panel").hidden;
      btn.setAttribute("aria-expanded", String(!$("#self-panel").hidden));
      if (!$("#self-panel").hidden)
        $("#self-panel").scrollIntoView({ block: "nearest" });
    } else if (btn.id === "auto-schedule") {
      const f = btn.form;
      toggleBusy(f, true);
      try {
        await api(
          `/api/schedule/${encodeURIComponent(f.dataset.lesson)}`,
          "PUT",
          { date: null },
        );
        await refresh();
        toast("已恢复自动排期");
      } catch (e) {
        showError(f, e);
      } finally {
        toggleBusy(f, false);
      }
    }
  });
  main.addEventListener("submit", async (event) => {
    event.preventDefault();
    const f = event.target,
      data = new FormData(f),
      submitter = event.submitter;
    toggleBusy(f, true);
    try {
      if (f.id === "answer-form") {
        const answer = f.querySelector("textarea").value.trim(),
          id = f.dataset.lesson,
          prompt = f.dataset.prompt;
        if (!answer) throw Error("先写下你的回答，再提交评阅。");
        if (inflight.has(id)) throw Error("这道题的回答正在提交，请稍候。");
        const mode = submitter?.dataset.mode;
        if (!mode) throw Error("请选择自评分数，或点击「请 AI 评阅」。");
        const score = Number(submitter.dataset.score);
        const key = JSON.stringify([
          id,
          prompt,
          answer,
          mode,
          mode === "self" ? score : null,
        ]);
        const requestId = requestIds.get(key) || crypto.randomUUID();
        requestIds.set(key, requestId);
        inflight.add(id);
        const oldText = submitter.textContent;
        submitter.textContent = mode === "ai" ? "AI 正在评阅…" : "正在记录…";
        try {
          const result = await api("/api/attempts", "POST", {
            lesson_id: id,
            prompt,
            answer,
            mode,
            ...(mode === "self" ? { score } : {}),
            request_id: requestId,
          });
          resultByLesson.set(id, { ...result.attempt, prompt });
          setDraft(draftKey(id, prompt), "");
          await refresh();
          requestIds.delete(key);
          if (route().view === "lesson" && route().id === id)
            $("#last-feedback")?.scrollIntoView({ block: "nearest" });
          toast("作答已保存，学习计划已更新");
        } finally {
          inflight.delete(id);
          submitter.textContent = oldText;
          const current = $("#answer-form");
          if (current && current.dataset.lesson === id)
            toggleBusy(current, false);
        }
      } else if (f.id === "schedule-form") {
        await api(
          `/api/schedule/${encodeURIComponent(f.dataset.lesson)}`,
          "PUT",
          { date: data.get("date") },
        );
        await refresh();
        toast("已保存手动排期");
      } else if (f.id === "settings-form") {
        await api("/api/settings", "PUT", {
          weekday_minutes: Number(data.get("weekday_minutes")),
          weekend_minutes: Number(data.get("weekend_minutes")),
          goal_date: data.get("goal_date") || null,
        });
        await refresh();
        toast("设置已保存，计划已更新");
      }
    } catch (e) {
      if (f.isConnected) showError(f, e);
      else toast(e.message);
    } finally {
      toggleBusy(f, false);
    }
  });
  let learningChanged = false;
  window.addEventListener("studio:learning-changed", () => { learningChanged = true; });
  let pendingOrigin = null;
  main.addEventListener("click", (event) => {
    const link = event.target.closest('a[href^="#"]');
    if (
      !link ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey ||
      link.hash === location.hash
    )
      return;
    history.replaceState({ ...history.state, readingY: window.scrollY }, "");
    if (!link.hash.startsWith("#learn/")) return;
    pendingOrigin = {
      hash: location.hash || "#home",
      title: main.querySelector("h1")?.textContent || "学习工作台",
      target: link.hash,
    };
  });
  window.addEventListener("hashchange", () => {
    if (pendingOrigin?.target === location.hash)
      history.replaceState(
        { ...history.state, readingOrigin: pendingOrigin },
        "",
      );
    pendingOrigin = null;
    openFollowup = "";
    render();
    window.scrollTo(0, history.state?.readingY || 0);
    const destination=route();
    const sectionHeading=destination.id && (
      destination.view === "path" && !history.state?.courseQuery
        ? main.querySelector(".catalog-lessons h2")
        : destination.view === "plan" ? main.querySelector(".day-agenda h2") : null
    );
    (sectionHeading || main).focus({ preventScroll: true });
    if (learningChanged && !["learn", "lesson"].includes(route().view)) {
      learningChanged = false;
      refresh({ preserveClassroom: true }).catch((error) => {
        learningChanged = true;
        toast(error.message);
      });
    }
  });
  async function start() {
    try {
      await refresh();
    } catch (e) {
      main.innerHTML = `<section class="panel"><h1>暂时无法载入工作台</h1><p class="error">${safe(e.message)}</p><button class="btn outline" id="retry">重新连接</button></section>`;
      $("#retry").addEventListener("click", start);
    }
  }
  start();
})();
