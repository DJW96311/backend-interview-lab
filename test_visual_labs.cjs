const test = require("node:test");
const assert = require("node:assert/strict");
const activities = {
  ...require("./lesson_pedagogy.json"),
  ...require("./lesson_pedagogy_infra.json"),
};
global.window = {};
require("./lesson-labs-extra.js");
require("./lesson-visuals.js");
const { experiment, scene } = window.lessonVisuals;

const escape = (value) => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

function expectCases(ids, expected) {
  for (const id of ids) {
    assert.ok(activities[id], `unknown lesson ${id}`);
    expected.forEach((results, index) => {
      const html = experiment(id, index, escape);
      assert.match(html, new RegExp(`data-visual-case="${index}" aria-pressed="true"`), id);
      assert.equal((html.match(/aria-pressed="true"/g) || []).length, 1);
      assert.equal((html.match(/data-visual-case=/g) || []).length, expected.length);
      for (const result of results) assert.match(html, result, `${id}, case ${index}`);
    });
    const prediction = scene(id, activities[id], escape);
    assert.doesNotMatch(prediction, /data-visual-case|vis-summary|vis-lab/);
  }
}

test("alias, shallow copy and a copy of the nested list", () => {
  expectCases(["m01-01", "app-python-01"], [
    [/外层字典 1 个 · 标签列表 1 个/, /模板标签 2 项 · 请求标签 2 项/],
    [/外层字典 2 个 · 标签列表 1 个/, /模板标签 2 项 · 请求标签 2 项/],
    [/外层字典 2 个 · 标签列表 2 个/, /模板标签 1 项 · 请求标签 2 项/],
  ]);
});

test("a lazy source stops at the requested match, materialization exhausts it", () => {
  expectCases(["m01-03", "app-python-06"], [
    [/读取 0 行 · 收集 0 条错误/],
    [/读取 2 行 · 收集 1 条错误/],
    [/读取 5 行 · 收集 2 条错误/],
    [/读取 6 行 · 收集 2 条错误/],
  ]);
});

test("writing an already resident page does not allocate a second frame", () => {
  expectCases(["m03-02", "infra-os-08"], [
    [/缺页 0 次 · 常驻 0 KiB/],
    [/缺页 1 次 · 常驻 4 KiB/],
    [/缺页 1 次 · 常驻 4 KiB/],
    [/缺页 3 次 · 常驻 12 KiB/],
  ]);
});

test("two scheduled waits overlap only when the first gives up the event loop", () => {
  expectCases(["m04-02", "app-parallel-01", "app-parallel-02"], [
    [/B 开始于 80 ms · 全部完成于 130 ms/],
    [/B 开始于 0 ms · 全部完成于 80 ms/],
    [/B 开始于 80 ms · 全部完成于 130 ms/],
  ]);
});

test("framing keeps incomplete tails and delivers multiple frames in one read", () => {
  expectCases(["m05-03"], [
    [/交付 0 帧 · 缓冲区保留 2 字节/],
    [/交付 1 帧 · 缓冲区保留 2 字节/, /abc/],
    [/交付 2 帧 · 缓冲区保留 0 字节/, /<td>abc<\/td>/, /<td>xy<\/td>/],
    [/交付 2 帧 · 缓冲区保留 0 字节/, /<td>abc、xy<\/td>/],
  ]);
});

test("a conditional GET transfers a full body if its validator is stale or absent", () => {
  expectCases(["m05-04", "infra-net-11"], [
    [/HTTP 200 · 响应正文 240 B/],
    [/HTTP 304 · 响应正文 0 B/],
    [/HTTP 200 · 响应正文 240 B/],
  ]);
});

test("LEFT JOIN creates a NULL row that COUNT(right.id) skips", () => {
  expectCases(["m07-02", "infra-sql-04"], [
    [/甲 2 次 · 乙 0 次/],
    [/甲 2 次 · 乙 1 次/],
    [/甲 2 次 · 乙没有结果行/],
  ]);
});

test("two stale writes can both sell the same unit; a guarded update checks current stock", () => {
  expectCases(["m04-05", "m08-04"], [
    [/成交 2 单 · 剩余库存 0 件/],
    [/成交 1 单 · 剩余库存 0 件/],
    [/成交 2 单 · 剩余库存 0 件/],
  ]);
});

test("the original nine experiments still render on their seventeen lessons", () => {
  const ids = ["m08-02", "infra-sql-07", "infra-net-06", "m04-03", "app-parallel-06",
    "m08-03", "infra-sql-11", "m09-04", "infra-cache-04", "m10-02", "infra-mq-02",
    "app-agent-02", "app-agent-04", "m12-02", "app-algorithms-04", "m11-01", "app-quality-05"];
  assert.equal(new Set(ids.map((id) => experiment(id, 0, escape))).size, 9);
  for (const id of ids) assert.match(experiment(id, 1, escape), /data-visual-case="1" aria-pressed="true"/);
});
