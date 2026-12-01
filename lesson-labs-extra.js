/* Small, deterministic examples. Every displayed value follows from the selected input. */
window.extraLessonLab = (() => {
  function table(caption, headings, rows, safe) {
    const head = headings
      .map((h) => `<th scope="col">${safe(h)}</th>`)
      .join("");
    const body = rows
      .map(
        ([label, ...values]) =>
          `<tr><th scope="row">${safe(label)}</th>${values.map((v) => `<td>${safe(String(v))}</td>`).join("")}</tr>`,
      )
      .join("");
    return `<table class="vis-table"><caption>${safe(caption)}</caption><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
  }
  function ttl(index, safe) {
    const second = [0, 4, 5, 9][index];
    const keys = [
      ["课程目录", 5],
      ["封面", 9],
      ["站点名", null],
    ];
    const rows = keys.map(([name, expiry]) => {
      const remaining = expiry === null ? null : Math.max(0, expiry - second);
      const meter = remaining === null
        ? '<span class="ttl-persistent">无到期时间</span>'
        : '<div class="measure-track" aria-hidden="true"><i style="width:' + (100 * remaining / 9) + '%"></i></div>';
      return '<li><b>' + safe(name) + '</b>' + meter + '<span>' +
        (remaining === null ? '长期' : remaining + ' 秒') + ' · ' + (remaining === 0 ? '未命中' : '可读') + '</span></li>';
    });
    return '<p class="vis-annotation">写入后第 ' + second + ' 秒 · 剩余存活时间（无淘汰、无续期）</p>' +
      '<ul class="ttl-rows">' + rows.join('') + '</ul><p>到期后读取不到旧值，后台清理已占内存的时间可能更晚。</p>';
  }
  function redelivery(index, safe) {
    const deliveries = index === 0 ? ["M7"] : ["M7", "M7"];
    const deduplicate = index === 2;
    const seen = new Set();
    let credits = 0;
    const rows = deliveries.map((id, n) => {
      const repeat = deduplicate && seen.has(id);
      if (!repeat) credits += 10;
      seen.add(id);
      return [
        "第 " + (n + 1) + " 次 · " + id,
        repeat ? "已处理，跳过" : "入账 +10",
        credits + " 元",
      ];
    });
    return (
      table(
        "同一笔 10 元奖励 · 起始余额 0 元",
        ["收到消息", "业务动作", "余额"],
        rows,
        safe,
      ) +
      "<p>" +
      (index === 0
        ? "第一笔业务已提交，投递系统尚未收到确认。"
        : deduplicate
          ? "去重记录与入账在同一个事务提交，重投同一编号时可直接确认。"
          : "第一次确认丢失，投递系统再次发送 M7。每次收到消息都入账会多发奖励。") +
      "</p>"
    );
  }
  function retrieval(index, safe) {
    const queries = [
      ["索引", "查询"],
      ["缓存", "过期"],
      ["向量", "距离"],
    ];
    const docs = [
      ["A", "索引 查询 范围"],
      ["B", "缓存 过期 刷新"],
      ["C", "查询 缓存 日志"],
    ];
    const terms = queries[index];
    const hits = docs
      .map(([id, txt]) => ({
        id,
        txt,
        match: terms.filter((t) => txt.split(" ").includes(t)),
      }))
      .sort(
        (a, b) => b.match.length - a.match.length || a.id.localeCompare(b.id),
      );
    const rows = hits.map((h) => '<li><b>段落 ' + safe(h.id) + '</b><span>' + h.txt.split(" ").map((word) =>
      h.match.includes(word) ? '<mark>' + safe(word) + '</mark>' : '<span>' + safe(word) + '</span>'
    ).join(' ') + '</span><strong>' + h.match.length + ' 分</strong></li>');
    return (
      '<p class="vis-annotation">按查询「' + safe(terms.join(" ")) + '」的重合词数排列</p><ol class="rank-rows">' + rows.join('') + '</ol>' +
      "<p>" +
      (hits[0].match.length
        ? "本例只取第一名，带入回答的引用为段落 " + hits[0].id + "。"
        : "三段均为 0 分，本例返回空检索结果。") +
      " 每个重合词计 1 分，同分按段号排序。</p>"
    );
  }
  function prefixSum(index) {
    const values = [3, 2, 5, 1],
      sums = [0];
    for (const v of values) sums.push(sums.at(-1) + v);
    const [left, right] = [
      [0, 2],
      [1, 4],
      [2, 3],
    ][index];
    const cells = values.map((v, i) => {
      const selected = i >= left && i < right;
      return '<li class="' + (selected ? 'in-window' : '') + '"><small>下标 ' + i + '</small><b>' + v +
        '</b><span>' + (selected ? '选中' : '略过') + '</span><small>P[' + (i + 1) + '] = ' + sums[i + 1] + '</small></li>';
    });
    return (
      '<p class="vis-annotation">半开区间 [' + left + ', ' + right + ') · 前缀起点 P[0] = 0</p><ol class="window-chars prefix-cells">' + cells.join('') + '</ol>' +
      `<p class="vis-summary">区间和 = P[${right}] − P[${left}] = ${sums[right]} − ${sums[left]} = ${sums[right] - sums[left]}</p>`
    );
  }
  function capacity(index, safe) {
    const [processes, pool] = [
      [2, 10],
      [4, 10],
      [4, 6],
    ][index];
    const available = 32 - 4,
      total = processes * pool;
    return (
      table(
        "数据库最多 32 个连接，留 4 个给管理和其他任务",
        ["预算项", "连接数"],
        [
          ["应用可用", available],
          ["各进程连接池的合计上限", processes + " × " + pool + " = " + total],
          [
            total > available ? "超出预算" : "剩余预算",
            Math.abs(available - total),
          ],
        ],
        safe,
      ) + "<p>按所有进程同时用满各自连接池估算。实际在用数会随请求变化。</p>"
    );
  }
  const sets = [
    [
      ["m09-04", "infra-cache-04"],
      "拨动时钟，看哪些键仍然可读",
      ["写入时", "第 4 秒", "第 5 秒", "第 9 秒"],
      ttl,
    ],
    [
      ["m10-02", "infra-mq-02"],
      "重复投递同一条奖励，看账户余额",
      ["只投一次", "重投，逐次入账", "重投，按编号去重"],
      redelivery,
    ],
    [
      ["app-agent-02", "app-agent-04", "m12-02"],
      "换一个查询，重新给三个候选段排序",
      ["索引 查询", "缓存 过期", "向量 距离"],
      retrieval,
    ],
    [
      ["app-algorithms-04"],
      "选中区间，用两个前缀得到区间和",
      ["前两项", "从第 2 项至末尾", "只看第 3 项"],
      prefixSum,
    ],
    [
      ["m11-01", "app-quality-05"],
      "改变服务进程数和池大小，看连接是否够用",
      ["2 进程 × 10", "4 进程 × 10", "4 进程 × 6"],
      capacity,
    ],
  ];
  const labs = new Map();
  for (const [ids, title, choices, inspect] of sets) {
    const draw = (index, safe) => {
      const buttons = choices
        .map(
          (v, i) =>
            `<button type="button" data-visual-case="${i}" aria-pressed="${i === index}">${safe(v)}</button>`,
        )
        .join("");
      return (
        `<div class="vis-switch" role="group" aria-label="实验条件">${buttons}</div>` +
        inspect(index, safe)
      );
    };
    for (const id of ids) labs.set(id, [title, draw, choices.length]);
  }
  return (id) => labs.get(id);
})();
