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
  const ids = {
    home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    path: "M5 3v12a5 5 0 0 0 5 5h10 M5 8h9a4 4 0 0 0 4-4 M2 3h6 M15 3h6 M18 17l3 3-3 3",
    review: "M3 12a9 9 0 1 0 3-7 M3 4v5h5 M12 7v5l3 2",
    source: "M4 4h4v15H4z M10 4h4v15h-4z M16 6l3-1 3 14-3 1z",
    work: "M3 8h18v12H3z M8 8V5h8v3 M3 13h18 M10 13v2h4v-2",
    settings:
      "M4 6h6m4 0h6 M4 12h10m4 0h2 M4 18h3m4 0h9 M10 4v4 M14 10v4 M7 16v4",
    date: "M4 5h16v15H4z M4 10h16 M8 3v4 M16 3v4",
    menu: "M3 6h18 M3 12h18 M3 18h18",
    arrow: "M4 12h15 M14 6l6 6-6 6",
    right: "M9 5l7 7-7 7",
    external: "M7 5h12v12 M19 5L5 19",
    code: "M8 6l-5 6 5 6 M16 6l5 6-5 6 M14 3l-4 18",
    db: "M3 6c0-4 18-4 18 0s-18 4-18 0 M3 6v12c0 4 18 4 18 0V6 M3 12c0 4 18 4 18 0",
    net: "M9 3h6v5H9z M2 16h6v5H2z M16 16h6v5h-6z M12 8v4 M5 16v-4h14v4",
    cpu: "M6 6h12v12H6z M9 2v4 M15 2v4 M9 18v4 M15 18v4 M2 9h4 M2 15h4 M18 9h4 M18 15h4",
    checklist:
      "M9 6h12 M9 12h12 M9 18h12 M2 6l1 1 2-3 M2 12l1 1 2-3 M2 18l1 1 2-3",
    pin: "M16 3l5 5-4 1-4 5v3l-3-3-7 7 6-8-3-3h3l5-4z",
    bulb: "M8 15a7 7 0 1 1 8 0l-1 3H9z M10 21h4",
    time: "M12 3a9 9 0 1 0 .01 0 M12 6v6l4 3",
    search: "M10 3a7 7 0 1 0 .01 0 M15 15l6 6",
    chat: "M3 4h18v12H9l-6 4z M7 9h10 M7 12h7",
    star: "M12 3l2.7 5.6 6.2.8-4.5 4.4L17.5 20 12 17.1 6.5 20l1.1-6.2L3 9.4l6.3-.8z",
    back: "M20 12H4 M10 6l-6 6 6 6",
    check: "M4 12l5 5L20 6",
    book: "M12 6c-3-3-6-3-10-2v14c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2z M12 6v14",
    bolt: "M13 2L4 14h7l-1 8 10-13h-8z",
  };
  const icon = (name, cls = "") =>
    `<svg class="ico ${cls}" aria-hidden="true" viewBox="0 0 24 24"><path d="${ids[name] || ids.book}"/></svg>`;
  const navigation = [
    ["home", "学习工作台", "home"],
    ["path", "课程路线", "path"],
    ["concepts", "知识导览", "book"],
    ["plan", "学习计划", "date"],
    ["review", "复习与记录", "review"],
    ["workshop", "实战工坊", "work"],
    ["coverage", "原文通读", "source"],
    ["chinese", "中文社区资料", "book"],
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
      ([key, label, ico]) =>
        `${key === "coverage" ? '<div class="nav-label section-label">资料库</div>' : ""}<a href="${navHref(key)}" data-nav="${key}" class="nav-item">${icon(ico)}${label}</a>`,
    )
    .join("");
  $("#settings-link").innerHTML = `${icon("settings")}学习设置`;
  $("#settings-link").dataset.nav = "settings";
  $("#mobile-menu").innerHTML = icon("menu");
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
  const activeToday = () => plan().filter((p) => p.date <= today());
  const dueReviews = () =>
    Object.entries(state.progress || {}).filter(
      ([, v]) => v.due_date && v.due_date <= today(),
    );
  const moduleIcon = (index) => ["code", "cpu", "net", "db", "book"][index % 5];
  const color = (index) => `col${(index % 4) + 1}`;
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
  async function refresh() {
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
    $("#top-date").innerHTML = icon("date") + prettyDate(state.today, true);
    render();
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
  function taskRow(p, showReason = false) {
    const entry = info(p.lesson_id);
    if (!entry) return "";
    const { l, m, mi } = entry;
    return `<a class="task" href="${attr(p.kind === "review" ? lessonHref(l.id, "transfer") : learningHref(l.id))}"><span class="topic-icon ${color(mi)}">${icon(moduleIcon(mi))}</span><span><span class="task-title">${safe(l.title)}</span><span class="task-sub">${tag(p.kind === "review" ? "复习" : "新学", p.kind === "review" ? "review" : "")} ${safe(m.title)} · ${safe(p.minutes)} 分钟</span>${showReason ? `<span class="task-sub">${safe(p.reason)}</span>` : ""}</span>${icon("right", "ico-end")}</a>`;
  }
  function moduleRow(m, index) {
    const num = (m.lessons || []).filter(
      (l) => progress(l.id)?.stage === "mastered",
    ).length;
    return `<a class="path-row" href="#path/${encodeURIComponent(m.id)}"><span class="path-num">${String(index + 1).padStart(2, "0")}</span><span><span class="path-title">${safe(m.title)}</span><span class="path-sub">${m.lessons.length} 节练习 · 已掌握 ${num} 节</span></span>${icon("right", "ico-end")}</a>`;
  }
  function dashboard() {
    const all = Array.from(lessonById.values()),
      todayPlan = activeToday(),
      planned = todayPlan[0] || plan()[0];
    const first = planned
      ? info(planned.lesson_id)
      : all.find((it) => !progress(it.l.id)) || all[0];
    const stats = Object.values(state.progress || {}),
      mastered = stats.filter((p) => p.stage === "mastered").length;
    const pct = all.length ? Math.round((mastered * 100) / all.length) : 0;
    const minutes = todayPlan.reduce((sum, p) => sum + p.minutes, 0);
    const mi = first?.mi || 0,
      modules = state.modules.slice(mi, mi + 3);
    const future = planned && planned.date > today();
    const opening = first
      ? `<section class="current-lesson">
          <div class="current-label">${icon("book")}${future ? "下次计划" : planned?.kind === "review" ? "今日复习" : "当前课程"}</div>
          <h2>${safe(first.l.title)}</h2>
          <p class="current-question">${safe(first.l.question.split(/(?<=[。！？])/u)[0])}</p>
          <div class="current-foot"><span>${safe(first.m.title)} · 第 ${first.li + 1} 节 · ${future ? prettyDate(planned.date) + " · " : ""}${safe(planned?.minutes || 15)} 分钟</span>
          <a class="btn primary" href="${attr(planned?.kind === "review" ? lessonHref(first.l.id, "transfer") : learningHref(first.l.id))}">${planned?.kind === "review" ? "开始复习" : "进入图解课堂"} ${icon("arrow")}</a></div>
        </section>`
      : "";
    const routeProgress = `<section class="panel progress-panel">
      <div class="panel-head"><h2>路线进度</h2><span class="quiet">${state.modules.length} 个模块 · ${all.length} 节练习</span></div>
      <div class="progress-values"><b>${pct}%</b><span>已掌握 ${mastered} 节</span><span>练习中 ${stats.length - mastered} 节</span><span>未开始 ${Math.max(0, all.length - stats.length)} 节</span></div>
      <progress value="${pct}" max="100" aria-label="已掌握课时百分比">${pct}%</progress>
    </section>`;
    return (
      pageHead(
        "学习工作台",
        todayPlan.length ? `今天计划 ${todayPlan.length} 节，预计 ${minutes} 分钟。` : "今天的计划已完成。",
        button("查看计划", "#plan", "date"),
      ) + opening +
      `<div class="dash-grid"><section class="panel"><div class="panel-head"><div class="row"><h2>今日任务</h2><span class="count">${todayPlan.length}</span></div><a class="link" href="#plan">全部计划 ${icon("arrow")}</a></div>${
        todayPlan.length
          ? todayPlan
              .slice(0, 4)
              .map((p) => taskRow(p))
              .join("")
          : "<div class='empty'>今天没有剩余任务。可以开始下次练习，或回看自己的答题记录。</div>"
      }${todayPlan.length > 4 ? `<a class="link" href="#plan">再看 ${todayPlan.length - 4} 节 ${icon("right")}</a>` : ""}${state.revision_note ? hint(state.revision_note) : ""}</section><section class="panel"><div class="panel-head"><h2>路线导航</h2><a class="link" href="#path">完整路线 ${icon("arrow")}</a></div>${modules.map((m, i) => moduleRow(m, mi + i)).join("")}</section></div>` + routeProgress
    );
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
  function pathView(moduleId) {
    return (
      pageHead(
        "课程路线",
        `${state.modules.length} 个模块，由基础原理走向后端服务设计。可逐节学习概念、实现策略和异常处理。`,
        button("刚入门？先看后端全景", "#concepts", "book"),
      ) +
      `<div class="toolbar"><label class="search">${icon("search")}<input data-search="modules" aria-label="搜索课程" placeholder="搜索课程或练习"></label></div><div id="module-list">` +
      state.modules
        .map(
          (m, mi) =>
            `<details class="panel module-group" data-group ${String(m.id) === moduleId || (!moduleId && !mi) ? "open" : ""}><summary><span class="topic-icon ${color(mi)}">${icon(moduleIcon(mi))}</span><div><span class="small-head mono">模块 ${String(mi + 1).padStart(2, "0")}</span><h2>${safe(m.title)}</h2></div><span class="module-progress">${(m.lessons || []).filter((l) => progress(l.id)?.stage === "mastered").length}/${m.lessons.length}</span>${icon("right", "caret")}</summary><p class="module-intro">${safe(m.summary)}</p>${workedGuide(m)}${m.lessons.map((l, li) => `<a class="path-row" data-search-row data-query="${attr(m.title + " " + l.title + " " + l.question)}" href="${attr(learningHref(l.id))}"><span class="path-num">${String(li + 1).padStart(2, "0")}</span><span class="path-title">${safe(l.title)}</span>${tag(stageNames[progress(l.id)?.stage] || "未开始", progress(l.id)?.stage === "mastered" ? "mastered" : "")}${icon("right", "ico-end")}</a>`).join("")}</details>`,
        )
        .join("") +
      `</div><p id="search-empty" class="empty" hidden>没有匹配的课程。</p>`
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
      `<div class="toolbar"><label class="search">${icon("search")}<input data-search="sources" aria-label="搜索资料" placeholder="搜索主题、仓库或文件名"></label></div><section class="panel">${state.sources.map((s) => sourceRow(s, true)).join("")}<p id="search-empty" class="empty" hidden>没有匹配的资料。</p></section>`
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
        )}</div><h2 class="lesson-prompt lesson-text">${safe(prompt)}</h2>${button("从零学 · 图文讲解", learningHref(id), "book")}<details class="guide"><summary>${practice === "question" ? "先教我" : "回顾原题原理"}</summary><div class="lesson-text">${safe(l.teach)}</div></details>${li === 0 ? workedGuide(m) : ""}<form id="answer-form" data-lesson="${attr(id)}" data-prompt="${attr(prompt)}"><label class="small-head" for="answer">我的回答</label><textarea class="writing-area" id="answer" required minlength="1" maxlength="12000" placeholder="可用自己的话说明概念、实现策略和异常处理。涉及算法时，可写思路或伪代码。">${safe(loadDraft(dk))}</textarea><p class="help">草稿自动保存在此浏览器。提交后可在答题记录中回看。</p><div class="btn-row"><button class="btn primary" type="button" id="self-review">${icon("checklist")}对照要点自评</button>${state.ai.configured ? `<button class="btn outline" type="submit" data-mode="ai" ${inflight.has(id) ? "disabled" : ""}>${icon("bolt")}请 AI 评阅</button>` : `<a class="link" href="#settings">配置 AI 评阅 ${icon("right")}</a>`}</div><div id="self-panel" class="feedback" hidden><h3>对照本轮要点</h3><ul>${(points || []).map((t) => `<li>${safe(t)}</li>`).join("")}</ul><p class="help">根据本次独立表达程度选择评分，提交后更新复习安排。</p><div class="btn-row">${ratings.map((r, i) => `<button type="submit" data-mode="self" data-score="${i}" class="pill-button">${i} · ${r}</button>`).join("")}</div></div><div id="answer-error" role="alert"></div></form>${show ? `<div class="feedback" id="last-feedback"><h3>${result.mode === "ai" ? "AI 反馈" : "已记录本次作答"}　${tag(ratings[result.score])}</h3><p class="lesson-text">${safe(result.feedback)}</p>${result.followup ? `<p class="lesson-text"><b>追问</b>　${safe(result.followup)}</p>` : ""}<p class="help">下次复习 ${prettyDate(progress(id)?.due_date)} · ${safe(scheduled?.reason || state.revision_note || "已更新学习计划")}</p><div class="btn-row">${practice !== "followup" ? button("回答追问", lessonHref(id, "followup"), "chat") : result.followup && result.followup !== prompt ? `<button type="button" class="btn outline" id="next-followup">${icon("chat")}回答新追问</button>` : ""}${practice !== "transfer" ? button("换个场景再答", lessonHref(id, "transfer"), "bolt") : ""}${next ? button("下一节", lessonHref(next), "arrow") : ""}</div></div>` : ""}</section><section class="panel"><h2>本节答题记录</h2>${history.length ? history.map((a) => historyRow(a)).join("") : "<div class='empty'>提交第一份回答后，可在这里查看自己的原话与反馈。</div>"}</section></div><aside class="lesson-side"><section class="panel"><h2>学习安排</h2>${tag(stageNames[progress(id)?.stage] || "未开始")}<p class="help">${recent ? `上次表现 · ${safe(ratings[recent.score])}` : "完成练习后会生成复习安排。"}</p>${scheduled ? hint(`${prettyDate(scheduled.date)} · ${scheduled.reason}`) : ""}<form id="schedule-form" data-lesson="${attr(id)}"><label class="field" style="margin-top:12px">手动安排日期<input type="date" name="date" required min="${attr(today())}" value="${attr(scheduled?.date || today())}"></label><div class="btn-row"><button class="btn outline" type="submit">保存日期</button><button class="link" id="auto-schedule" type="button">恢复自动</button></div></form></section><section class="panel"><h2>本节资料</h2>${sourceHTML || "<small>本节为原创综合练习。</small>"}</section></aside></div>`
    );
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
      pageHead("复习与记录", "先用新场景检验理解，再对照上次回答，找出遗漏。") +
      `<div class="tabs">${[
        ["due", "到期复习", due.length],
        ["weak", "薄弱练习", tricky.length],
        ["history", "全部作答", hist.length],
      ]
        .map(
          ([k, v, n]) =>
            `<a class="pill-button ${active === k ? "selected" : ""}" href="#review/${k}">${v} ${n}</a>`,
        )
        .join(
          "",
        )}</div><section class="panel">${active === "history" ? (hist.length ? hist.map((a) => historyRow(a, true)).join("") : "<p class='empty'>还没有作答记录，先从今日任务选择一节。</p>") : rows.length ? rows.map(([id, p]) => `<a class="task" href="${attr(lessonHref(id, "transfer"))}"><span class="topic-icon col2">${icon("review")}</span><span><span class="task-title">${safe(info(id)?.l.title || id)}</span><span class="task-sub">${safe(ratings[p.score])} · 复习日 ${prettyDate(p.due_date)}</span></span>${icon("right", "ico-end")}</a>`).join("") : `<p class="empty">${active === "weak" ? "目前没有需要提示的练习。" : "今天没有到期的复习。已练习的题目会在安排的日期出现。"}</p>`}</section>`
    );
  }
  function coachPanel() {
    const options = (coach?.items || []).filter((item) => info(item.lesson_id));
    return `<section class="panel"><div class="panel-head"><h2>AI 学习建议</h2>${state.ai.configured ? `<button class="btn outline" id="ask-coach" ${coachBusy ? "disabled" : ""}>${icon("bolt")}${coachBusy ? "正在分析…" : coach ? "重新分析" : "分析当前计划"}</button>` : `<a class="link" href="#settings">配置 DeepSeek ${icon("right")}</a>`}</div><p class="module-intro">${state.ai.configured ? "教练将结合评分、复习日期和可用时间推荐优先项。你可以进入练习手动改期。" : "在项目的 .env 中配置 DeepSeek 后即可获取建议。当前学习计划按本机记录自动更新。"}</p>${coachError ? `<p class="error" role="alert">${safe(coachError)}</p>` : ""}${coach ? `<p class="lesson-text">${safe(coach.summary)}</p>` : ""}${options.map((item) => `<a class="task" href="${attr(lessonHref(item.lesson_id))}"><span class="topic-icon">${icon("bulb")}</span><span><b class="task-title">${safe(info(item.lesson_id).l.title)}</b><span class="task-sub">${prettyDate(item.date)} · ${safe(item.reason)}</span></span>${icon("right", "ico-end")}</a>`).join("")}</section>`;
  }
  function planView() {
    const days = new Map();
    plan().forEach((p) => {
      if (!days.has(p.date)) days.set(p.date, []);
      days.get(p.date).push(p);
    });
    return (
      pageHead(
        "学习计划",
        "计划使用作答表现、复习到期日和每日可用时间排序。进入任一练习即可手动调整日期。",
        button("学习设置", "#settings", "settings"),
      ) +
      coachPanel() +
      `<section class="panel"><h2>每日安排</h2>${state.revision_note ? hint(state.revision_note) : ""}${[...days].map(([date, items], i) => `<details class="plan-group" ${i < 2 ? "open" : ""}><summary>${icon("date")} ${date === today() ? "今天 · " : ""}${prettyDate(date)} <span class="count">${items.length} 节 / ${items.reduce((s, p) => s + p.minutes, 0)} 分钟</span>${icon("right", "caret")}</summary>${items.map((p) => taskRow(p, true)).join("")}</details>`).join("") || "<p class='empty'>目前没有待安排的课程。</p>"}</section>`
    );
  }
  function settingsView() {
    const s = state.settings;
    return (
      pageHead("学习设置", "调整可投入的时间和面试目标，系统会据此更新排期。") +
      `<div class="settings-grid"><section class="panel"><h2>备考节奏</h2><form id="settings-form"><div class="fields"><label class="field">工作日 · 分钟 / 天<input name="weekday_minutes" type="number" min="10" max="480" step="1" required value="${attr(s.weekday_minutes)}"></label><label class="field">周末 · 分钟 / 天<input name="weekend_minutes" type="number" min="10" max="480" step="1" required value="${attr(s.weekend_minutes)}"></label></div><label class="field">目标面试日（可选）<input name="goal_date" type="date" min="${attr(today())}" value="${attr(s.goal_date || "")}"></label><p class="help">未设日期时，持续按你的学习节奏安排。</p><div class="btn-row"><button class="btn primary" type="submit">保存学习设置</button></div></form></section><section class="panel"><h2>AI 评阅</h2>${tag(state.ai.configured ? "密钥已配置" : "待配置", state.ai.configured ? "mastered" : "")}<p class="module-intro" style="margin-top:12px">当前模型 <b class="mono">${safe(state.ai.model)}</b></p><p class="help">在项目的 <code>.env</code> 中设置 <code>DEEPSEEK_API_KEY</code>，刷新页面后生效。点击「请 AI 评阅」会将本题题目、要点和作答发给模型。</p><p class="help">使用「对照要点自评」也能保存作答并更新复习计划。</p></section></div>`
    );
  }
  function render() {
    if (!state) return;
    const { view, id, practice } = route();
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
      concepts: () => reader.page(null),
      review: () => reviewView(id),
      sources: sourcesView,
      settings: settingsView,
      plan: planView,
    };
    main.innerHTML = (pages[view] || dashboard)();
    if (view === "path" && id) {
      const index = state.modules.findIndex((m) => String(m.id) === id);
      if (index >= 0)
        main
          .querySelectorAll(".module-group")
          [index]?.scrollIntoView({ block: "nearest" });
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
    if (t.dataset.search) {
      const q = t.value.trim().toLocaleLowerCase();
      const rows = [...main.querySelectorAll("[data-search-row]")];
      rows.forEach(
        (row) =>
          (row.hidden = !row.dataset.query.toLocaleLowerCase().includes(q)),
      );
      main.querySelectorAll("[data-group]").forEach((group) => {
        if (group.dataset.wasOpen === undefined && q)
          group.dataset.wasOpen = String(group.open);
        group.hidden = ![...group.querySelectorAll("[data-search-row]")].some(
          (row) => !row.hidden,
        );
        if (q) group.open = !group.hidden;
        else if (group.dataset.wasOpen !== undefined) {
          group.open = group.dataset.wasOpen === "true";
          delete group.dataset.wasOpen;
        }
      });
      $("#search-empty").hidden = rows.some((row) => !row.hidden);
    }
  });
  main.addEventListener("click", async (event) => {
    const btn = event.target.closest("button");
    if (!btn) return;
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
    main.focus({ preventScroll: true });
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
