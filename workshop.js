"use strict";
const output = document.querySelector("#content");
const errorBox = document.querySelector("#error");
let state,
  work,
  tab = "sql",
  sqlIndex = 0,
  projectIndex = 0,
  busy = false;
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
async function api(url, body) {
  const response = await fetch(
    url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const value = await response.json();
  if (!response.ok)
    throw Error(
      typeof value.detail === "string"
        ? value.detail
        : "输入不完整，请检查后再试。",
    );
  return value;
}
async function refresh() {
  [state, work] = await Promise.all([api("/api/state"), api("/api/workshop")]);
}
function tbl(columns, rows) {
  if (!columns.length) return "";
  const numeric = columns.map((_, i) => rows.length > 0 && rows.every(row => typeof row[i] === "number" || row[i] === null));
  return (
    '<div class="scroll" role="region" aria-label="数据表，可横向浏览" tabindex="0"><table><thead><tr>' +
    columns.map((v, i) => (numeric[i] ? '<th scope="col" class="number">' : '<th scope="col">') + esc(v) + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (row) =>
          "<tr>" +
          row.map((v, i) => (numeric[i] ? '<td class="number">' : "<td>") + esc(v ?? "NULL") + "</td>").join("") +
          "</tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
function taskHeading(items, index) {
  return (
    '<div class="task-head"><h2 tabindex="-1">' + esc(items[index].title) +
    '</h2><details><summary>切换题目</summary><select id="pick" aria-label="选择练习">' +
    items
      .map(
        (t, i) =>
          '<option value="' +
          i +
          '" ' +
          (i === index ? "selected" : "") +
          ">" +
          esc(t.title) +
          "</option>",
      )
      .join("") +
    "</select></details></div>"
  );
}
function section(content) {
  return '<section class="panel">' + content + "</section>";
}
function button(id, label) {
  return '<button class="primary" id="' + id + '">' + label + "</button>";
}
function latest(kind, id) {
  return work.history.find((x) => x.kind === kind && x.item === id);
}
function sqlSample(task) {
  const byTime = task.id === "page";
  const recentFirst = byTime || task.id === "latest";
  const rows = work.seed.slice();
  if (recentFirst) rows.sort((a, b) => b[3] - a[3] || b[0] - a[0]);
  // The SQLite fixture defines four users, including a user with no task.
  const groups = new Map(byTime ? [] : [1, 2, 3, 4].map(id => [id, []]));
  for (const row of rows) {
    const key = row[byTime ? 3 : 1];
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(row);
  }
  const branches = [...groups].map(([key, tasks], i) => {
    const items = tasks.map(([id, user, status, time]) =>
      `<li><b>任务 #${esc(id)}</b><span>${byTime ? "用户 " + esc(user) : "时间 " + esc(time)} · ${esc(status)}</span></li>`
    ).join("");
    return `<details class="seed-branch"${i === 0 ? " open" : ""}>
      <summary>${byTime ? "时间 " : "用户 "}${esc(key)} <small>${tasks.length} 条任务</small></summary>
      ${items ? "<ul>" + items + "</ul>" : "<p>这位用户在 tasks 中没有记录。</p>"}</details>`;
  }).join("");
  const caption = byTime ? "任务按时间排列" : "用户与任务的关系";
  const key = byTime ? "created_at ↓　同一时间内 id ↓" :
    "users.id → tasks.user_id" + (recentFirst ? "　组内按 created_at ↓、id ↓" : "");
  return `<figure class="seed-map"><figcaption>${caption}</figcaption><p class="label">${key}</p>${branches}</figure>
    <details><summary>查看完整样例表 · tasks</summary>${tbl(["id", "user_id", "status", "created_at"], work.seed)}</details>`;
}
function renderSql() {
  const t = work.sql[sqlIndex],
    last = latest("sql", t.id);
  return section(
    taskHeading(work.sql, sqlIndex) +
      "<p>" +
      esc(t.goal) +
      '</p><div class="sql-grid"><div><label>你的 SQL<textarea id="query" class="code" spellcheck="false" placeholder="SELECT …">' +
      esc(sessionStorage.getItem("sql-" + t.id) ?? last?.payload.sql ?? "") +
      '</textarea></label><div class="actions">' +
      button("run", "运行并核对") +
      '</div><p class="muted">SQLite · 使用两组数据核对结果与顺序。</p><div id="result"></div>' +
      "<details><summary>思路提示</summary><p>" + esc(t.hint) +
      "</p></details></div><div>" + sqlSample(t) + "</div></div>",
  );
}
function renderProject() {
  const t = work.project[projectIndex],
    last = latest("project", t.id);
  return section(
    taskHeading(work.project, projectIndex) +
      "<p>" +
      esc(t.brief) +
      '</p><p class="notice">' +
      esc(t.check) +
      '</p><label>你的实现、观测与证据<textarea id="evidence" placeholder="写下运行步骤、实测结果和仍有疑问的地方。">' +
      esc(
        sessionStorage.getItem("project-" + t.id) ?? last?.payload.text ?? "",
      ) +
      '</textarea></label><div class="actions">' +
      button("saveProject", "保存实践记录") +
      '</div><div id="result"></div>',
  );
}
const mockKey = "backend-studio-mock-v1";
function draft() {
  try {
    return JSON.parse(localStorage.getItem(mockKey));
  } catch {
    return null;
  }
}
function persist(round) {
  localStorage.setItem(mockKey, JSON.stringify(round));
}
function findLesson(id) {
  return state.modules.flatMap((m) => m.lessons).find((l) => l.id === id);
}
function startRound() {
  const modules = state.modules.filter((m) => m.lessons.length).slice();
  for (let i = modules.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [modules[i], modules[j]] = [modules[j], modules[i]];
  }
  persist({
    started: Date.now(),
    review: false,
    questions: modules.slice(0, 3).map((m) => ({
      id: m.lessons[Math.floor(Math.random() * m.lessons.length)].id,
      answer: "",
      score: null,
      request_id: crypto.randomUUID(),
    })),
  });
}
const scoreNames = [
  "0 · 还需学习",
  "1 · 能说出部分要点",
  "2 · 能独立说明机制",
  "3 · 能解释取舍和边界",
];
function renderMock() {
  const r = draft();
  if (!r)
    return section(
      "<h2>三题闭卷模拟</h2><p>从三个不同单元各抽一道场景题。建议用 15 分钟作答，然后对照要点逐题复盘。得分会写回对应课时并调整复习计划。</p>" +
        button("start", "开始一轮模拟"),
    );
  const cards = r.questions
    .map((q, i) => {
      const lesson = findLesson(q.id);
      return (
        '<div class="item"><div class="label">' +
        String(i + 1).padStart(2, "0") +
        " / 03 · " +
        esc(lesson.title) +
        "</div><h3>" +
        esc(lesson.question) +
        "</h3>" +
        (r.review
          ? "<pre>" +
            esc(q.answer) +
            "</pre><details open><summary>评分要点</summary><ul>" +
            lesson.points.map((p) => "<li>" + esc(p) + "</li>").join("") +
            "</ul></details><label>本题自评　<select " +
            (r.saving ? "disabled" : "") +
            ' data-score="' +
            i +
            '"><option value="">选择分数</option>' +
            scoreNames
              .map(
                (s, n) =>
                  '<option value="' +
                  n +
                  '" ' +
                  (q.score === n ? "selected" : "") +
                  ">" +
                  s +
                  "</option>",
              )
              .join("") +
            "</select></label>"
          : '<label>你的作答<textarea maxlength="6000" data-answer="' +
            i +
            '">' +
            esc(q.answer) +
            "</textarea></label>") +
        "</div>"
      );
    })
    .join("");
  return section(
    "<h2>" +
      (r.review ? "逐题复盘" : "闭卷作答") +
      '</h2><p class="muted">草稿自动保存在这个浏览器。' +
      (r.review
        ? "提交后更新学习计划。"
        : "请先写下自己的思路，再看评分要点。") +
      "</p>" +
      cards +
      '<div class="actions">' +
      button(
        r.review ? "finish" : "review",
        r.review ? "保存本轮成绩" : "交卷并对照要点",
      ) +
      "</div>",
  );
}
function renderHistory() {
  if (!work.history.length)
    return section(
      "<h2>练习记录</h2><p>完成并保存一次练习后，可以在这里回看原文和结果。</p>",
    );
  return section(
    "<h2>练习记录</h2>" +
      work.history
        .map((row) => {
          let title, body;
          if (row.kind === "mock") {
            title = "三题模拟面试";
            body = row.payload.attempts
              .map((id) => {
                const a = state.attempts.find((x) => x.id === id);
                return a
                  ? "<h3>" +
                      esc(findLesson(a.lesson_id)?.title) +
                      " · " +
                      a.score +
                      "/3</h3><p>" +
                      esc(a.prompt) +
                      "</p><pre>" +
                      esc(a.answer) +
                      "</pre>"
                  : "";
              })
              .join("");
          } else if (row.kind === "sql") {
            title =
              work.sql.find((x) => x.id === row.item)?.title +
              " · " +
              (row.payload.passed ? "通过" : "待修正");
            body =
              "<pre>" +
              esc(row.payload.sql) +
              "</pre>" +
              tbl(row.payload.columns, row.payload.rows);
          } else {
            title = work.project.find((x) => x.id === row.item)?.title;
            body = "<pre>" + esc(row.payload.text) + "</pre>";
          }
          const date = new Date(
            row.created.replace(" ", "T") + "Z",
          ).toLocaleString("zh-CN");
          return (
            '<details class="item"><summary>' +
            esc(title) +
            " · " +
            '<span class="history-date">' + esc(date) + "</span></summary>" +
            body +
            "</details>"
          );
        })
        .join(""),
  );
}
function draw() {
  errorBox.textContent = "";
  document.querySelectorAll("[data-tab]").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tab);
    b.setAttribute("aria-pressed", String(b.dataset.tab === tab));
  });
  output.innerHTML = {
    sql: renderSql,
    project: renderProject,
    mock: renderMock,
    history: renderHistory,
  }[tab]();
}
document.addEventListener("input", ({ target: t }) => {
  if (t.hasAttribute("data-answer")) {
    const r = draft();
    r.questions[Number(t.dataset.answer)].answer = t.value;
    persist(r);
  }
  if (t.id === "query")
    sessionStorage.setItem("sql-" + work.sql[sqlIndex].id, t.value);
  if (t.id === "evidence")
    sessionStorage.setItem("project-" + work.project[projectIndex].id, t.value);
});
document.addEventListener("change", ({ target: t }) => {
  if (t.id === "pick") {
    if (tab === "sql") sqlIndex = Number(t.value);
    else projectIndex = Number(t.value);
    draw();
    output.querySelector("h2")?.focus();
  }
  if (t.hasAttribute("data-score")) {
    const r = draft();
    r.questions[Number(t.dataset.score)].score =
      t.value === "" ? null : Number(t.value);
    persist(r);
  }
});
document.addEventListener("click", async (event) => {
  const b = event.target.closest("button");
  if (!b || busy || !state) return;
  errorBox.textContent = "";
  busy = true;
  b.disabled = true;
  try {
    if (b.dataset.tab) {
      tab = b.dataset.tab;
      draw();
      return;
    }
    if (b.id === "run") {
      const sql = document.querySelector("#query").value.trim();
      if (!sql) throw Error("请先写下 SQL。");
      const x = await api("/api/workshop/sql/" + work.sql[sqlIndex].id, {
        sql,
      });
      document.querySelector("#result").innerHTML =
        '<p class="notice">' +
        (x.passed
          ? "通过，两组数据的行、列值与顺序均正确。"
          : "结果还有差异，请核对行数、列值、排序和题目边界。") +
        "</p>" +
        tbl(x.columns, x.rows);
      await refresh();
    }
    if (b.id === "saveProject") {
      const text = document.querySelector("#evidence").value.trim();
      if (!text) throw Error("请先填写实践证据。");
      await api("/api/workshop/project/" + work.project[projectIndex].id, {
        text,
      });
      await refresh();
      document.querySelector("#result").textContent =
        "已保存，可以在练习记录中回看。";
    }
    if (b.id === "start") {
      startRound();
      draw();
    }
    if (b.id === "review") {
      const r = draft();
      if (r.questions.some((q) => !q.answer.trim()))
        throw Error("三题都写下回答后再交卷。");
      r.review = true;
      persist(r);
      draw();
      window.scrollTo(0, 0);
    }
    if (b.id === "finish") {
      const r = draft();
      if (r.questions.some((q) => q.score === null))
        throw Error("请为三道题分别选择分数。");
      r.saving = true;
      persist(r);
      draw();
      const attempts = [];
      for (const q of r.questions) {
        const result = await api("/api/attempts", {
          request_id: q.request_id,
          lesson_id: q.id,
          answer: q.answer,
          mode: "self",
          score: q.score,
          prompt: findLesson(q.id).question,
        });
        attempts.push(result.attempt.id);
      }
      await api("/api/workshop/mock", { attempts });
      localStorage.removeItem(mockKey);
      await refresh();
      tab = "history";
      draw();
      window.scrollTo(0, 0);
    }
  } catch (e) {
    errorBox.textContent = e.message;
    errorBox.scrollIntoView({ block: "nearest" });
  } finally {
    busy = false;
    b.disabled = false;
  }
});
refresh()
  .then(draw)
  .catch((e) => (errorBox.textContent = e.message));
