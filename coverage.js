"use strict";
const $ = (id) => document.getElementById(id);
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const statusName = {
  added: "新增路径",
  changed: "文件内容有变",
  same: "两端内容相同",
  unknown: "未核实",
};
let docs = [],
  records = {},
  page = 0;
const limit = 24;
const filters = [
  "collection",
  "language",
  "query",
  "repo",
  "category",
  "period",
  "linkage",
  "tracking",
];
const languageNames = {
  zh: "中文",
  en: "英文",
  ja: "日文",
  mixed: "混合或文字不足",
};
let lessonCount = 0;
function readFilters() {
  const params = new URLSearchParams(location.search);
  for (const id of filters) $(id).value = params.get(id) || "";
  const current = Number(params.get("page") || 1);
  page = Number.isSafeInteger(current) && current > 0 ? current - 1 : 0;
}
function saveFilters() {
  const params = new URLSearchParams();
  for (const id of filters) if ($(id).value) params.set(id, $(id).value);
  if (page) params.set("page", page + 1);
  history.replaceState(
    null,
    "",
    location.pathname + (params.size ? "?" + params : "") + location.hash,
  );
}
function renderSources(sources) {
  return sources
    .map((s) => {
      const evidence = s.evidence;
      const count = docs.filter((doc) => doc.repo === s.repo).length;
      const list =
        "/coverage?" + new URLSearchParams({ collection: "cn", repo: s.repo });
      return `<article class="source-row"><strong><a href="${esc(list)}">${esc(s.title)}</a></strong>
      <span class="source-meta">${esc(s.repo)} · ${s.stars.toLocaleString("zh-CN")} Stars（${esc(s.stars_checked_at)}） · 本地 ${count} 份文件</span>
      <p>${esc(evidence.date)} · ${esc(evidence.summary)}</p><a href="${esc(evidence.local_url)}">读本地章节</a><a href="${esc(evidence.commit_url)}">核对 GitHub 提交 ↗</a></article>`;
    })
    .join("");
}
function overview(scope) {
  const complete = scope.filter((x) => records[x.id]?.complete).length;
  const recent = scope.filter((x) =>
    ["added", "changed"].includes(x.window),
  ).length;
  $("stats").innerHTML = [
    [scope.length, "份", "资料集原文"],
    [recent, "份", "近一年新增或有变"],
    [lessonCount, "节", "全站可练课时"],
    [complete, "份", "资料集已读完"],
  ]
    .map(([n, unit, label]) => `<div><b>${n.toLocaleString("zh-CN")}<span class="unit">${unit}</span></b><span>${label}</span></div>`)
    .join("");
  const reading = scope
    .filter((d) => phase(d.id) === "reading")
    .sort((a, b) =>
      records[b.id].updated_at.localeCompare(records[a.id].updated_at),
    )[0];
  const next = reading || scope.find((d) => phase(d.id) === "new");
  $("resume").textContent = next
    ? (reading ? "接着读 · " : "开始通读 · ") + next.title + " →"
    : "";
  if (next) $("resume").href = locationFor(next, records[next.id]?.section);
  else $("resume").removeAttribute("href");
  return reading?.id;
}
function locationFor(doc, section = 0) {
  return (
    "/library/doc/" +
    encodeURIComponent(doc.id) +
    (section ? "#s" + section : "")
  );
}
function phase(id) {
  return records[id]?.complete ? "done" : records[id] ? "reading" : "new";
}
function categoryChart(documents, selected) {
  const totals = new Map();
  for (const doc of documents) {
    totals.set(doc.category, (totals.get(doc.category) || 0) + 1);
  }
  const entries = [...totals].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "zh-CN"));
  const maximum = entries[0]?.[1] || 1;
  const bars = entries.map(([name, count]) =>
    `<button type="button" data-category="${esc(name)}" aria-pressed="${name === selected}">
      <span>${esc(name)}</span><meter min="0" max="${maximum}" value="${count}" aria-hidden="true"></meter><small>${count} 份</small></button>`
  );
  $("category-scale").textContent = entries.length
    ? `${entries.length} 个主题 · ${documents.length.toLocaleString("zh-CN")} 份原文`
    : "当前筛选条件下没有原文。";
  $("top-categories").innerHTML = bars.slice(0, 6).join("");
  $("other-categories").innerHTML = bars.slice(6).join("");
  const more = $("more-categories");
  more.hidden = entries.length <= 6;
  if (!more.hidden) {
    more.querySelector("summary").textContent = `其余 ${entries.length - 6} 个主题`;
    if (entries.slice(6).some(([name]) => name === selected)) more.open = true;
  }
}
$("category-map").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-category]");
  if (!button) return;
  const name = button.dataset.category;
  $("category").value = $("category").value === name ? "" : name;
  page = 0;
  render();
  $("count").focus();
  $("count").scrollIntoView({ block: "start" });
});
function render() {
  const q = $("query").value.toLowerCase().trim(),
    r = $("repo").value,
    c = $("category").value,
    period = $("period").value,
    link = $("linkage").value,
    track = $("tracking").value;
  const scope = docs.filter(
    (d) => !$("collection").value || $("collection").value === d.collection,
  );
  const currentReading = overview(scope);
  const active = filters.filter((id) => id !== "query" && $(id).value);
  $("active-filters").textContent = active.length ? " · " + active.map(id => $(id).selectedOptions[0].text).join(" / ") : "";
  const candidates = scope.filter(
    (d) =>
      (!$("language").value || d.language === $("language").value) &&
      (!r || d.repo === r) &&
      (!period ||
        (period === "recent"
          ? ["added", "changed"].includes(d.window)
          : d.window === period)) &&
      (!link ||
        (link === "linked" ? d.lessons.length > 0 : !d.lessons.length)) &&
      (!track || phase(d.id) === track) &&
      (!q || d.search.includes(q)),
  );
  categoryChart(candidates, c);
  const list = c ? candidates.filter((doc) => doc.category === c) : candidates;
  const pages = Math.ceil(list.length / limit);
  page = Math.min(page, Math.max(0, pages - 1));
  $("count").textContent =
    list.length +
    " 份资料" +
    (pages ? " · 第 " + (page + 1) + " / " + pages + " 页" : "");
  saveFilters();
  $("prev").disabled = !page;
  $("next").disabled = page + 1 >= pages;
  $("rows").innerHTML =
    list
      .slice(page * limit, (page + 1) * limit)
      .map((d) => {
        const matching = q
          ? d.headings
              .map((h, i) => ({ h, n: i + 1 }))
              .filter((x) => x.h.toLowerCase().includes(q))
              .slice(0, 5)
          : [];
        const lessonLinks = d.lessons
          .map(
            (l) =>
              '<a href="/#learn/' +
              encodeURIComponent(l.id) +
              '">' +
              esc(l.title) +
              " ↗</a>",
          )
          .join("");
        const progress = phase(d.id);
        const isCurrent = d.id === currentReading;
        const status = isCurrent ? "当前阅读" : {new: "", reading: "阅读中", done: "已读完"}[progress];
        return (
          '<article class="doc-row' + (isCurrent ? ' current' : '') + '"><h3><a href="' +
          locationFor(d, records[d.id]?.section) +
          '">' +
          esc(d.title) +
          '</a></h3><div class="doc-meta">' + (status ? '<span class="doc-status">' + status + '</span> · ' : '') +
          [
            d.repo,
            languageNames[d.language],
            d.category,
          ].map(esc).join(" · ") +
          '</div><details><summary>文件信息' + (d.lessons.length ? '与关联课堂' : '') + '</summary><div class="doc-meta">' +
          [
            d.local_navigation ? "含本地章节导航" : "",
            d.duplicate_of ? "上游同文路径" : "",
            statusName[d.window],
            d.headings.length + " 个标题",
          ]
            .filter(Boolean)
            .map(esc)
            .join(" · ") +
          '</div><div class="doc-meta doc-path">' +
          esc(d.path) +
          "</div>" +
          (lessonLinks ? '<div class="doc-links">' + lessonLinks + "</div>" : "") +
          "</details>" +
          (matching.length
            ? '<div class="doc-links">匹配小节　' +
              matching
                .map(
                  (x) =>
                    '<a href="' +
                    locationFor(d, x.n) +
                    '">' +
                    esc(x.h) +
                    "</a>",
                )
                .join("") +
              "</div>"
            : "") +
          "</article>"
        );
      })
      .join("") || "<p>没有匹配的资料。可以更换关键词或调整筛选条件。</p>";
}
async function load() {
  const response = await fetch("/api/coverage");
  if (!response.ok) throw Error("资料目录暂时无法加载");
  const data = await response.json();
  docs = data.documents.map((d) => ({
    ...d,
    search: [d.path, d.title, ...d.headings].join("\n").toLowerCase(),
  }));
  records = data.state;
  for (const [id, values] of [
    ["repo", docs.map((d) => d.repo)],
    ["category", docs.map((d) => d.category)],
  ])
    for (const v of [...new Set(values)].sort()) $(id).append(new Option(v, v));
  lessonCount = data.lesson_count;
  $("source-list").innerHTML = renderSources(data.chinese_sources);
  readFilters();
  render();
}
$("prev").onclick = () => {
  page--;
  render();
  $("count").focus();
};
$("next").onclick = () => {
  page++;
  render();
  $("count").focus();
};
for (const id of filters)
  $(id).addEventListener(id === "query" ? "input" : "change", () => {
    page = 0;
    if (id === "collection") $("repo").value = "";
    render();
  });
load().catch((e) => ($("count").textContent = e.message));
