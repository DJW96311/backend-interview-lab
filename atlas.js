/* Interactive curriculum navigation. Static Archify maps and the compact tree use the same IDs. */
window.createKnowledgeAtlas = function ({
  main,
  api,
  safe,
  lessons,
  modules,
  info,
  source,
  progress,
  aliases,
  render,
}) {
  let model,
    pending,
    error = "";
  const route = (id) => "#concepts" + (id ? "/" + encodeURIComponent(id) : "");
  const learn = (id) => "#learn/" + encodeURIComponent(id);
  const anchor = (url, label, cls = "") =>
    `<a class="${cls}" href="${safe(url)}">${safe(label)}</a>`;
  const tab = (id, label, selected) =>
    `<a href="${route(id)}"${selected ? ' aria-current="page"' : ""}>${label}</a>`;
  const trails = {
    "trace-submit": {
      title: "保存一次作答",
      steps: [
        [
          "浏览器",
          "封装作答",
          "课程 ID、原话、提交编号",
          "浏览器把表单里的三项内容装进请求体。",
          "app-httpapi-02",
        ],
        [
          "HTTP",
          "发送请求",
          "POST /api/attempts",
          "请求通过本机端口交给学习服务。",
          "m05-01",
        ],
        [
          "FastAPI",
          "校验输入",
          "课程存在？评分有效？",
          "通过校验才进入处理函数。自评可以直接保存；请求 AI 评阅时会先等待评阅结果。",
          "m06-01",
        ],
        [
          "SQLite",
          "事务提交",
          "作答记录 ＋ 复习安排",
          "保存此次作答后，服务用历史评分更新复习安排。",
          "m07-04",
        ],
        [
          "浏览器",
          "重读计划",
          "GET /api/state → 下次复习日",
          "收到成功响应后，界面再次读取学习状态并显示反馈。",
          "app-httpapi-01",
        ],
      ],
    },
    "trace-retry": {
      title: "超时后重试",
      steps: [
        [
          "客户端",
          "第一次提交",
          "请求 A · 编号 K",
          "编号标记这一次业务操作，供重试时核对。",
          "m06-04",
        ],
        [
          "数据库",
          "第一次成功",
          "K → 作答记录已提交",
          "本例中数据库已经提交，客户端还没有看到结果。",
          "m07-04",
        ],
        [
          "网络",
          "响应超时",
          "客户端：结果未知",
          "超时描述客户端的观察。单凭这个信号，无法判断服务端是否写入。",
          "m04-04",
        ],
        [
          "客户端",
          "重发请求",
          "相同编号 K ＋ 相同内容",
          "换一个编号会被视为另一次提交。",
          "m06-04",
        ],
        [
          "服务端",
          "返回已存结果",
          "1 份记录 · 2 次请求",
          "已有编号与内容匹配时复用原记录。相同编号配不同内容会被拒绝。",
          "app-httpapi-08",
        ],
      ],
    },
    "trace-agent": {
      title: "随课助教怎样找依据",
      steps: [
        [
          "学员",
          "圈选提问",
          "当前课 ＋ 引用选段",
          "当前课和提问限定检索范围；点名另一课时，要核对那一课的经历。",
          "m12-02",
        ],
        [
          "检索",
          "选择材料",
          "教材片段 ／ 相关学习经历",
          "本机从可用索引取回材料，已忘记的经历会被排除。",
          "app-agent-02",
        ],
        [
          "助教",
          "组织回答",
          "模型回答 或 本课讲义",
          "已配置模型时可流式回答；无密钥时可读本课讲义和符合条件的经历。",
          "app-agent-01",
        ],
        [
          "界面",
          "回到原始依据",
          "课程、原文、学习记录",
          "打开本次带入的材料，核对回答与原始证据是否一致。",
          "app-agent-04",
        ],
      ],
    },
  };

  function searchable() {
    return lessons().map(({ l, m }) => {
      const t = model.topics[l.id];
      const terms = t.terms.map(
        (name) =>
          name + " " + (t.definitions[name] || model.glossary[name] || ""),
      );
      return {
        id: l.id,
        title: l.title,
        module: m.title,
        terms: t.terms,
        tags: [...t.terms, ...aliases(l.id)].join(" ").toLowerCase(),
        body: [l.title, m.title, ...aliases(l.id), ...terms]
          .join(" ")
          .toLowerCase(),
      };
    });
  }
  let searchIndex;
  function matches(query) {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    const dictionary = Object.entries(model.glossary).filter(
      ([name]) => name.toLowerCase() === query.toLowerCase(),
    );
    const rows = searchIndex.filter((r) =>
      words.every((w) => r.body.includes(w)),
    );
    const score = (r) =>
      words.reduce(
        (sum, w) =>
          sum +
          (r.title.toLowerCase().includes(w) ? 4 : r.tags.includes(w) ? 2 : 0),
        0,
      );
    rows.sort((a, b) => score(b) - score(a));
    const limit = 12;
    const results = rows
      .slice(0, limit)
      .map(
        (r) =>
          `<li><a href="${route(r.id)}"><strong>${safe(r.title)}</strong><span>${safe(r.module)}</span></a></li>`,
      )
      .join("");
    return `${dictionary.map(([name, def]) => `<p class="atlas-definition"><b>${safe(name)}</b>　${safe(def)}</p>`).join("")}
      <p class="atlas-meta" role="status">${rows.length ? "找到 " + rows.length + " 节课" + (rows.length > limit ? "，先显示最相关的 " + limit + " 节" : "") : "没有匹配的课程，可换用课程名或英文缩写。"}</p>
      <ul class="atlas-results">${results}</ul>${rows.length > limit ? '<button type="button" data-atlas-all>显示全部结果</button>' : ""}<a class="atlas-reference" href="/coverage?query=${encodeURIComponent(query)}">到归档目录查「${safe(query)}」 →</a>`;
  }
  const symbols = {
    overview: '<rect x="9" y="2.5" width="6" height="5" rx="1"/><path d="M12 7.5V12M4 15v-3h16v3"/><rect x="1.5" y="15" width="5" height="5" rx="1"/><rect x="9.5" y="15" width="5" height="5" rx="1"/><rect x="17.5" y="15" width="5" height="5" rx="1"/>',
    language: '<path d="m7 7-5 5 5 5m10-10 5 5-5 5m-4-14-3 18"/>',
    runtime: '<rect x="5" y="5" width="14" height="14" rx="3"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/><rect x="9" y="9" width="6" height="6" rx="1"/>',
    web: '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
    database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 4 16 4 16 0V5M4 12v6c0 4 16 4 16 0v-6"/>',
    delivery: '<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 5 9 5 9-5"/>',
    reliability: '<path d="M12 2 4 5v6c0 5 4 8 8 11 4-3 8-6 8-11V5l-8-3Z"/><path d="m8.5 11.5 2.5 2.5 4.5-5"/>',
    design: '<rect x="2" y="3" width="7" height="6" rx="1.5"/><rect x="15" y="15" width="7" height="6" rx="1.5"/><path d="M9 6h6a3 3 0 0 1 3 3v6M5.5 9v6a3 3 0 0 0 3 3H15"/>',
    search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
    open: '<path d="M14 3h7v7m0-7L10 14m0-9H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/>',
  };
  const icon = (key) => `<svg aria-hidden="true" focusable="false" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">${symbols[key]}</svg>`;

  function outline(items) {
    return `<ul class="atlas-branches">${items.map(({ id, title, note, stage }) =>
      `<li><a href="${route(id)}" class="atlas-node">${symbols[id] ? `<span class="atlas-node-icon">${icon(id)}</span>` : ""}
        <span class="atlas-node-copy"><strong>${safe(title)}</strong>${note ? `<small${stage ? ' class="atlas-practiced"' : ""}>${safe(note)}</small>` : ""}</span>
        <span class="atlas-chevron" aria-hidden="true">›</span></a></li>`
    ).join("")}</ul>`;
  }
  function crumb(parts) {
    return (
      '<nav aria-label="图中位置" class="atlas-crumb">' +
      parts.map(([id, label]) => anchor(route(id), label)).join('<span aria-hidden="true">/</span>') +
      "</nav>"
    );
  }
  function tree(id, title, subtitle, items, ancestors) {
    const url = "/atlas/maps/" + encodeURIComponent(id || "overview") + ".svg?v=studio2";
    const groups = model.groups?.[id || "overview"];
    const byId = new Map(items.map((item) => [item.id, item]));
    const branches = groups
      ? `<div class="atlas-groups" style="--groups:${groups.length}">${groups.map((group) =>
          `<section class="atlas-subtree"><h3>${safe(group.title)}</h3>${outline(group.children.map((child) => byId.get(child)))}</section>`
        ).join("")}</div>`
      : outline(items);
    const selectedDomain = model.domains.find((domain) => domain.id === id);
    const moduleIds = selectedDomain?.modules || [id];
    const scope = lessons().filter(({ m }) => !id || moduleIds.includes(m.id));
    const practiced = scope.filter(({ l }) => progress(l.id)).length;
    const tally = `已作答 ${practiced} / ${scope.length} 节`;
    const domain = selectedDomain || domainOf(id);
    return `<section class="atlas-board atlas-tree-board" aria-labelledby="atlas-root-title">
      <div class="atlas-graph-tools">${ancestors.length ? crumb(ancestors) : ""}
        <a href="${url}" target="_blank" rel="noopener" class="atlas-expand" aria-label="在新窗口打开原幅地图">查看原图 ${icon("open")}</a></div>
      <div class="atlas-taxonomy ${groups ? "is-grouped" : "is-direct"}">
        <div class="atlas-root"><span class="atlas-root-icon">${icon(domain?.id || "overview")}</span><div><h2 id="atlas-root-title">${safe(title)}</h2>${subtitle ? `<p>${safe(subtitle)}</p>` : ""}</div></div>
        ${branches}</div>
      <footer class="atlas-graph-footer"><span class="atlas-key"><i aria-hidden="true"></i>课程归属</span>
        <label class="atlas-progress">${tally}<progress value="${practiced}" max="${scope.length}"></progress></label></footer></section>`;
  }
  function domainOf(mid) {
    return model.domains.find((d) => d.modules.includes(mid));
  }
  function studyState(id) {
    return (
      { mastered: "已掌握", review: "待巩固", learning: "练习中" }[
        progress(id)?.stage
      ] || "未开始"
    );
  }
  function relationLinks(rows, label) {
    if (!rows.length) return "";
    const branch = ([id, reason]) =>
      `<li><a href="${route(id)}"><strong>${safe(info(id).l.title)}</strong>${reason && reason !== label ? `<small>${safe(reason)}</small>` : ""}</a></li>`;
    return `<section><h3>${label} <small>${rows.length}</small></h3><ul class="atlas-edges">${rows.slice(0, 4).map(branch).join("")}</ul>
      ${rows.length > 4 ? `<details><summary>其余 ${rows.length - 4} 项</summary><ul class="atlas-edges">${rows.slice(4).map(branch).join("")}</ul></details>` : ""}</section>`;
  }
  function lessonNode(entry) {
    const { l, m } = entry,
      d = domainOf(m.id),
      t = model.topics[l.id];
    const terms = t.terms
      .map(
        (name) =>
          `<details><summary>${safe(name)}</summary><p>${safe(t.definitions[name] || model.glossary[name] || "")}</p></details>`,
      )
      .join("");
    const references = l.sources
      .map(source)
      .filter(Boolean)
      .map((s) => {
        const href = s.date
          ? "/library/source/" + encodeURIComponent(s.id)
          : "/library/doc/" + encodeURIComponent(s.doc_id);
        return anchor(href, s.title, "atlas-reference");
      })
      .join("");
    return `${crumb([
      ["", "课程地图"],
      [d.id, d.title],
      [m.id, m.title],
    ])}
      <section class="atlas-lesson-head"><div><small>${safe(studyState(l.id))}</small><h2>${safe(l.title)}</h2></div>
      ${anchor(learn(l.id), "进入图解课堂 →", "btn primary")}</section>
      <div class="atlas-relations">${relationLinks(t.related, "相关知识")}
      ${relationLinks(
        t.extensions.map((id) => [id, ""]),
        "延伸专题",
      )}</div>
      <div class="atlas-notes"><section><h3>课内术语</h3>${terms || "<p>可以在本课图解中查看关键概念。</p>"}</section>
      <section><h3>参考原文</h3>${references || anchor("/coverage", "浏览本地资料")}</section></div>`;
  }
  function renderMap(id) {
    const domain = model.domains.find((d) => d.id === id);
    const module = modules().find((m) => m.id === id);
    if (!id)
      return tree(
        "",
        "后端课程",
        "",
        model.domains.map((d) => ({
          id: d.id,
          title: d.title,
          note: d.modules.length + " 个模块",
        })),
        [],
      );
    if (domain)
      return tree(
        id,
        domain.title,
        domain.question,
        domain.modules.map((mid) => {
          const m = modules().find((item) => item.id === mid);
          return { id: mid, title: m.title, note: m.lessons.length + " 节课" };
        }),
        [["", "课程地图"]],
      );
    if (module) {
      const d = domainOf(module.id);
      return tree(
        id,
        module.title,
        "",
        module.lessons.map((l) => ({
          id: l.id,
          title: l.title,
          note: progress(l.id) ? studyState(l.id) : "",
          stage: progress(l.id)?.stage,
        })),
        [
          ["", "课程地图"],
          [d.id, d.title],
        ],
      );
    }
    if (info(id)) return lessonNode(info(id));
    return (
      '<p class="empty">找不到这个地图节点。' +
      anchor(route(""), "返回全景") +
      "</p>"
    );
  }
  function trail(key) {
    const story = trails[key];
    const step =
      history.state?.atlasTrail === key
        ? Math.max(
            0,
            Math.min(story.steps.length - 1, history.state.atlasStep || 0),
          )
        : 0;
    const [actor, action, observed, why, id] = story.steps[step];
    return `<nav class="atlas-story-options" aria-label="推演场景">${Object.entries(
      trails,
    )
      .map(([k, s]) => tab(k, s.title, k === key))
      .join("")}</nav>
      <section class="atlas-board atlas-story-board" aria-label="${story.title}">
      <ol class="atlas-flow">${story.steps.map(([who, what], i) => `<li><button data-atlas-step="${i}" ${step === i ? 'aria-current="step"' : ""}><small>${i + 1} · ${who}</small><strong>${what}</strong></button></li>`).join("")}</ol>
      <div class="atlas-frame" aria-live="polite"><small>第 ${step + 1} 步 · ${actor}</small><h3>${action}</h3><code>${safe(observed)}</code><p>${safe(why)}</p>
      ${anchor(route(id), info(id).l.title + " →", "atlas-reference")}</div></section>`;
  }
  let edges;
  function collectEdges() {
    const byLesson = new Map(
      lessons().map(({ l, m }) => [l.id, domainOf(m.id).id]),
    );
    const buckets = new Map();
    for (const [id, t] of Object.entries(model.topics)) {
      for (const [other, why] of t.related) {
        const pair = "edge-" + byLesson.get(id) + "-" + byLesson.get(other);
        if (!buckets.has(pair)) buckets.set(pair, []);
        buckets.get(pair).push({ id, other, why });
      }
    }
    return buckets;
  }
  let returnToPair = "";
  const axisNames = {
    language: "Python", runtime: "并发", web: "网络", database: "数据库",
    delivery: "缓存", reliability: "交付", design: "设计",
  };
  function relationMap(key) {
    edges ||= collectEdges();
    const domains = model.domains;
    const rows = domains
      .map(
        (from) =>
          `<tr><th scope="row" aria-label="${safe(from.title)}"><span class="atlas-axis-long">${safe(from.title)}</span><span class="atlas-axis-short">${safe(axisNames[from.id] || from.title)}</span></th>${domains
            .map((to) => {
              const pair = "edge-" + from.id + "-" + to.id,
                count = edges.get(pair)?.length || 0;
              const level = count >= 20 ? 4 : count >= 10 ? 3 : count >= 5 ? 2 : 1;
              return `<td>${count ? `<a href="${route(pair)}" class="heat-${level}" ${key === pair ? 'aria-current="true"' : ""} aria-label="${safe(from.title)}参照${safe(to.title)}，${count}条">${count}</a>` : '<span aria-label="无关联">—</span>'}</td>`;
            })
            .join("")}</tr>`,
      )
      .join("");
    const table = `<div class="atlas-matrix-scroll"><table class="atlas-matrix" aria-label="课程关联数量。行是起点，列是参照领域"><thead><tr><th scope="col">起点 ↓</th>${domains.map((d) => `<th scope="col" title="${safe(d.title)}" aria-label="${safe(d.title)}"><span class="atlas-axis-long">${safe(d.title)}</span><span class="atlas-axis-short">${safe(axisNames[d.id] || d.title)}</span></th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>`;
    const links = edges.get(key);
    if (key !== "edges" && !links)
      return `<p>找不到这组关联。${anchor(route("edges"), "回到关联总览")}</p>`;
    if (!links) {
      const pair = returnToPair || history.state?.matrixCell;
      returnToPair = "";
      if (edges.has(pair))
        requestAnimationFrame(() => {
          const cell = main.querySelector(
            `.atlas-matrix a[href="${route(pair)}"]`,
          );
          if (!cell || history.state?.atlasQuery) return;
          cell.scrollIntoView({ block: "nearest", inline: "center" });
          cell.focus({ preventScroll: true });
        });
      return `<section class="atlas-board"><header><div><h2>领域关联矩阵</h2><p>行是起点，列是参照领域。选择数字查看对应的课程。</p></div>
        <div class="atlas-heat-key" aria-hidden="true">少 <i class="heat-1"></i><i class="heat-2"></i><i class="heat-3"></i><i class="heat-4"></i> 多</div></header>${table}</section>`;
    }
    const pairs = links
      .map(
        ({ id, other, why }) =>
          `<li>${anchor(route(id), info(id).l.title)}<span aria-hidden="true">→</span>${anchor(route(other), info(other).l.title)}${why === "相关知识" ? "" : `<small>${safe(why)}</small>`}</li>`,
      )
      .join("");
    const [from, to] = key
      .slice(5)
      .split("-")
      .map((id) => domains.find((d) => d.id === id));
    return `<section class="atlas-link-pairs"><a class="atlas-reference" data-return-pair="${safe(key)}" href="${route("edges")}">← 返回关联矩阵</a><h2>${safe(from.title)} → ${safe(to.title)} · ${links.length} 条</h2><ul>${pairs}</ul></section>`;
  }
  function archived() {
    const entries = Object.entries(model.archives),
      max = entries[0]?.[1] || 1,
      total = entries.reduce((n, e) => n + e[1], 0);
    return `<section class="atlas-board"><header><div><h2>归档资料分布</h2><p>${entries.length} 个仓库 · ${total.toLocaleString("zh-CN")} 份本地文件</p></div>${anchor("/coverage#category-map", "按 " + model.categories + " 个主题查看 →", "atlas-expand")}</header>
      <ul class="atlas-bars">${entries.map(([name, count]) => `<li><a href="/coverage?repo=${encodeURIComponent(name)}"><span>${safe(name)}</span><i aria-hidden="true"><b style="width:${(100 * count) / max}%"></b></i><small>${count} 份</small></a></li>`).join("")}</ul></section>`;
  }
  function persist(patch) {
    history.replaceState({ ...history.state, ...patch }, "");
  }
  function getId() {
    const h = location.hash.split("/")[1] || "";
    try {
      return decodeURIComponent(h);
    } catch {
      return "";
    }
  }
  function page(id) {
    if (!model) {
      if (error)
        return (
          '<h1>知识全景地图</h1><p class="error" role="alert">' +
          safe(error) +
          "</p><button data-atlas-retry>重试</button>"
        );
      if (!pending)
        pending = api("/api/atlas")
          .then((data) => {
            model = data;
            searchIndex = searchable();
          })
          .catch((e) => {
            error = e.message;
          })
          .finally(() => {
            pending = null;
            if (location.hash.split("/")[0] === "#concepts") {
              render();
              window.scrollTo(0, history.state?.readingY || 0);
            }
          });
      return '<h1>知识全景地图</h1><p class="empty" role="status">正在打开地图…</p>';
    }
    const query = history.state?.atlasQuery || "",
      isTrail = Object.hasOwn(trails, id),
      isArchive = id === "archive",
      isEdges = id === "edges" || id.startsWith("edge-");
    const nav =
      '<nav class="atlas-tabs" aria-label="全景视图">' +
      tab("", "课程地图", !isTrail && !isArchive && !isEdges) +
      tab(isEdges ? id : "edges", "知识关联", isEdges) +
      tab(isTrail ? id : "trace-submit", "跨课推演", isTrail) +
      tab("archive", "资料分布", isArchive) +
      "</nav>";
    return `<div class="atlas-heading"><h1>知识全景地图</h1><p><span><b>${model.domains.length}</b> 个领域</span><span><b>${modules().length}</b> 个模块</span><span><b>${lessons().length}</b> 节课</span></p></div>
      <div class="atlas-toolbar">${nav}<div class="atlas-search">${icon("search")}<input id="atlas-query" type="search" aria-label="查找课程或术语" value="${safe(query)}" placeholder="搜索课程或术语"></div></div>
      <div id="atlas-matches" ${query ? "" : "hidden"}>${query ? matches(query) : ""}</div>
      <div id="atlas-canvas" ${query ? "hidden" : ""}>${isTrail ? trail(id) : isArchive ? archived() : isEdges ? relationMap(id) : renderMap(id)}</div>`;
  }
  main.addEventListener("input", (e) => {
    if (e.target.id !== "atlas-query") return;
    const q = e.target.value.trim();
    persist({ atlasQuery: q });
    const list = main.querySelector("#atlas-matches");
    list.hidden = !q;
    list.innerHTML = q ? matches(q) : "";
    main.querySelector("#atlas-canvas").hidden = Boolean(q);
  });
  main.addEventListener("click", (e) => {
    const cellLink = e.target.closest(".atlas-matrix a");
    if (cellLink)
      persist({ matrixCell: cellLink.hash.slice("#concepts/".length) });
    const matrixLink = e.target.closest("[data-return-pair]");
    if (matrixLink) returnToPair = matrixLink.dataset.returnPair;
    const btn = e.target.closest("button");
    if (!btn) return;
    if (btn.hasAttribute("data-atlas-retry")) {
      error = "";
      render();
    }
    if (btn.hasAttribute("data-atlas-step")) {
      const key = getId();
      if (!Object.hasOwn(trails, key)) return;
      persist({ atlasTrail: key, atlasStep: Number(btn.dataset.atlasStep) });
      main.querySelector("#atlas-canvas").innerHTML = trail(key);
      main
        .querySelector('[data-atlas-step][aria-current="step"]')
        .focus({ preventScroll: true });
    }
    if (btn.hasAttribute("data-atlas-all")) {
      const words = main
        .querySelector("#atlas-query")
        .value.trim()
        .toLowerCase()
        .split(/\s+/);
      const list = main.querySelector(".atlas-results");
      const existing = new Set(
        [...list.querySelectorAll("a")].map((a) => a.hash),
      );
      const more = searchIndex.filter(
        (r) =>
          words.every((w) => r.body.includes(w)) && !existing.has(route(r.id)),
      );
      list.insertAdjacentHTML(
        "beforeend",
        more
          .map(
            (r) =>
              `<li><a href="${route(r.id)}"><strong>${safe(r.title)}</strong><span>${safe(r.module)}</span></a></li>`,
          )
          .join(""),
      );
      const status = main.querySelector("#atlas-matches [role=status]");
      status.textContent = "显示全部 " + list.children.length + " 节课";
      list.children[existing.size]?.querySelector("a")?.focus();
      btn.remove();
    }
  });
  return { page };
};
