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
  changed: "正文有变",
  same: "两端内容相同",
  unknown: "未核实",
};
let docs = [],
  records = {},
  page = 0;
const limit = 24;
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
function render() {
  const q = $("query").value.toLowerCase().trim(),
    r = $("repo").value,
    c = $("category").value,
    period = $("period").value,
    link = $("linkage").value,
    track = $("tracking").value;
  const list = docs.filter(
    (d) =>
      (!r || d.repo === r) &&
      (!c || d.category === c) &&
      (!period ||
        (period === "recent"
          ? ["added", "changed"].includes(d.window)
          : d.window === period)) &&
      (!link ||
        (link === "linked" ? d.lessons.length > 0 : !d.lessons.length)) &&
      (!track || phase(d.id) === track) &&
      (!q || d.search.includes(q)),
  );
  const pages = Math.ceil(list.length / limit);
  page = Math.min(page, Math.max(0, pages - 1));
  $("count").textContent =
    list.length +
    " 份资料" +
    (pages ? " · 第 " + (page + 1) + " / " + pages + " 页" : "");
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
        return (
          '<article class="doc-row"><h3><a href="' +
          locationFor(d, records[d.id]?.section) +
          '">' +
          esc(d.title) +
          '</a></h3><div class="doc-meta">' +
          [
            d.repo,
            d.category,
            statusName[d.window],
            d.headings.length + " 个标题",
            { new: "未保存进度", reading: "阅读中", done: "已读完" }[
              phase(d.id)
            ],
          ]
            .map(esc)
            .join(" · ") +
          '</div><div class="doc-meta">' +
          esc(d.path) +
          "</div>" +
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
          (lessonLinks
            ? "<details><summary>关联课堂（" +
              d.lessons.length +
              '）</summary><div class="doc-links">' +
              lessonLinks +
              "</div></details>"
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
  const complete = Object.values(records).filter((x) => x.complete).length,
    recent = docs.filter((x) => ["added", "changed"].includes(x.window)).length;
  $("stats").innerHTML = [
    [docs.length, "本地参考文档"],
    [recent, "近一年新增或内容有变"],
    [data.lesson_count, "可练习的课时"],
    [complete, "已读完的文件"],
  ]
    .map(([n, t]) => "<div><b>" + n + "</b><span>" + t + "</span></div>")
    .join("");
  const last = Object.values(records)
      .filter((s) => !s.complete)
      .sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0],
    doc = last && docs.find((d) => d.id === last.doc_id);
  const nextDoc = doc || docs.find((d) => !records[d.id]?.complete);
  if (nextDoc) {
    $("resume").href = locationFor(nextDoc, doc ? last.section : 0);
    $("resume").textContent =
      (doc ? "接着读 · " : "从未读原文开始 · ") + nextDoc.title + " →";
  }
  render();
}
$("prev").onclick = () => {
  page--;
  render();
  $("query").scrollIntoView();
};
$("next").onclick = () => {
  page++;
  render();
  $("query").scrollIntoView();
};
for (const id of ["query", "repo", "category", "period", "linkage", "tracking"])
  $(id).addEventListener(id === "query" ? "input" : "change", () => {
    page = 0;
    render();
  });
load().catch((e) => ($("count").textContent = e.message));
