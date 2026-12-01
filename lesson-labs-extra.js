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
  function slots(label, cells, safe) {
    const items = cells.map(([value, status, active]) =>
      `<div class="${active ? "vs-hit" : "vs-skip"}"><b>${safe(value)}</b><small>${safe(status)}</small></div>`
    );
    return `<p class="vis-annotation">${safe(label)}</p><div class="vis-slots">${items.join("")}</div>`;
  }
  function copyTags(index, safe) {
    const template = { tags: ["蓝"] };
    let request = template;
    if (index === 1) request = { ...template };
    if (index === 2) request = { tags: [...template.tags] };
    request.tags.push("绿");
    const shared = template.tags === request.tags;
    const objectCount = new Set([template, request]).size;
    const listCount = new Set([template.tags, request.tags]).size;
    const target = (position, label, tags) =>
      `<div class="ref-target target-${position}"><small>${label}</small><code>[${safe(tags.join(", "))}]</code></div>`;
    const code = ["b = a", "b = a.copy()", 'b = {"tags": a["tags"].copy()}'][index];
    return `<p class="vis-code"><code>${safe(code)}<br>b["tags"].append("绿")</code></p>` +
      `<p class="vis-annotation">a 是模板，b 是请求。沿各自的 tags 字段看列表。</p>` +
      `<div class="ref-map${shared ? " is-shared" : ""}"><b class="ref-name name-a">a</b>` +
      '<i class="ref-line line-a" aria-hidden="true"></i>' + target("a", "列表 L1", template.tags) +
      '<b class="ref-name name-b">b</b><i class="ref-line line-b" aria-hidden="true"></i>' +
      (shared ? "" : target("b", "列表 L2", request.tags)) + '</div>' +
      `<p class="vis-summary">外层字典 ${objectCount} 个 · 标签列表 ${listCount} 个<br>` +
      `模板标签 ${template.tags.length} 项 · 请求标签 ${request.tags.length} 项</p>`;
  }
  function lazyLog(index, safe) {
    const log = ["INFO", "ERROR", "INFO", "WARN", "ERROR", "INFO"];
    const wanted = [0, 1, 2, Infinity][index];
    let read = 0, found = 0;
    for (const level of log) {
      if (found === wanted) break;
      read++;
      if (level === "ERROR") found++;
    }
    const cells = log.map((level, i) => [
      String(i + 1), i >= read ? "未读" : level === "ERROR" ? "收集" : "略过", i < read,
    ]);
    return `<p class="vis-code"><code>${log.join(" → ")}</code></p>` +
      slots("日志按行输入，生成器只产出 ERROR。格子显示每行被消费的情况。", cells, safe) +
      `<p class="vis-summary">读取 ${read} 行 · 收集 ${found} 条错误</p>`;
  }
  function demandPaging(index, safe) {
    const writes = [[], [1], [1, 1], [1, 2, 3]][index];
    const resident = new Set(writes);
    const cells = [1, 2, 3, 4].map((page) => [
      "P" + page, resident.has(page) ? "已常驻" : "尚未分配", resident.has(page),
    ]);
    return slots("已预留 4 个匿名虚拟页，每页 4 KiB。本例首次写才分配，不换出、不使用大页。", cells, safe) +
      `<p class="vis-annotation">写入顺序：${writes.map((p) => "P" + p).join(" → ") || "尚未写入"}。</p>` +
      `<p class="vis-summary">虚拟空间 16 KiB · 缺页 ${resident.size} 次 · 常驻 ${resident.size * 4} KiB</p>`;
  }
  function eventLoop(index) {
    const aDuration = 80, bDuration = 50;
    const bStart = index === 1 ? 0 : aDuration;
    const finish = Math.max(aDuration, bStart + bDuration);
    const scale = aDuration + bDuration;
    const bar = (name, start, duration) =>
      `<li><b>任务 ${name}</b><div class="measure-track" aria-hidden="true"><i style="margin-left:${100 * start / scale}%;width:${100 * duration / scale}%"></i></div><span>${start}–${start + duration} ms</span></li>`;
    return '<p class="vis-annotation">单个事件循环，A 等 80 ms、B 等 50 ms，两次 I/O 互相独立。横轴 0–130 ms，忽略调度开销。</p>' +
      '<ol class="ttl-rows">' + bar("A", 0, aDuration) + bar("B", bStart, bDuration) + '</ol>' +
      '<p>' + [
        "调用者等 A 返回后才启动 B。A 挂起期间，B 还没有被提交。",
        "先调度 A、B。A 在异步等待处挂起，循环随即开始 B 的等待。",
        "先调度 A、B。A 在循环线程上调用阻塞函数，B 已就绪，得等 A 返回才能开始。",
      ][index] + '</p>' +
      `<p class="vis-summary">B 开始于 ${bStart} ms · 全部完成于 ${finish} ms</p>`;
  }
  function streamFrames(index, safe) {
    const wire = [3, 97, 98, 99, 2, 120, 121];
    const batches = [[2], [2, 4], [2, 4, 1], [7]][index];
    const buffer = [], frames = [], rows = [];
    let offset = 0;
    const hex = (bytes) => bytes.map((b) => b.toString(16).padStart(2, "0")).join(" ");
    for (const size of batches) {
      const bytes = wire.slice(offset, offset + size);
      offset += bytes.length;
      buffer.push(...bytes);
      const ready = [];
      while (buffer.length && buffer.length >= 1 + buffer[0]) {
        const length = buffer.shift();
        ready.push(String.fromCharCode(...buffer.splice(0, length)));
      }
      frames.push(...ready);
      rows.push([hex(bytes), ready.join("、") || "无", hex(buffer) || "空"]);
    }
    return table("首字节是随后正文的字节数。接收端在每次 recv 后解析所有完整帧。", ["收到的字节（十六进制）", "本次交付", "留下的字节"], rows, safe) +
      `<p class="vis-summary">交付 ${frames.length} 帧 · 缓冲区保留 ${buffer.length} 字节</p>`;
  }
  function cacheValidation(index, safe) {
    const client = [null, '"v4"', '"v3"'][index];
    const server = '"v4"', bodyBytes = 240;
    const match = client === server;
    return table("读取同一个课程封面。服务端当前版本 v4，正文 240 B，缓存副本需要重新验证。", ["观察位置", "这次交换"], [
      ["请求 If-None-Match", client || "未发送"],
      ["服务端 ETag", server],
      ["浏览器显示的正文", match ? "复用本地 v4" : "使用响应中的 v4"],
    ], safe) + `<p class="vis-summary">HTTP ${match ? 304 : 200} · 响应正文 ${match ? 0 : bodyBytes} B</p>`;
  }
  function joinCounts(index, safe) {
    const attempts = [{ id: 41, question: "甲" }, { id: 56, question: "甲" }];
    const rows = [], counts = new Map();
    for (const question of ["甲", "乙"]) {
      const matches = attempts.filter((a) => a.question === question);
      if (!matches.length && index !== 2) matches.push({ id: null });
      for (const { id } of matches) {
        const counted = index === 1 || id !== null;
        rows.push([question, id ?? "NULL", counted ? "+1" : "+0"]);
        counts.set(question, (counts.get(question) || 0) + Number(counted));
      }
    }
    const summary = ["甲", "乙"].map((q) => counts.has(q) ? q + " " + counts.get(q) + " 次" : q + "没有结果行");
    return table("题目表有甲、乙两题，作答 41 和 56 都属于甲。按题目编号分组。", ["连接后的题目", "作答 ID", "对本组计数"], rows, safe) +
      `<p class="vis-summary">${summary.join(" · ")}</p>`;
  }
  function stockUpdate(index, safe) {
    const start = index === 2 ? 2 : 1;
    let stock = start, sales = 0;
    const rows = [];
    for (const order of ["A", "B"]) {
      const observed = index === 0 ? start : stock;
      const accepted = observed > 0;
      if (accepted) {
        stock = observed - 1;
        sales++;
      }
      rows.push([order, observed, accepted ? `写入 ${stock}，确认成交` : "条件不满足，放弃"]);
    }
    const rule = index === 0
      ? "A、B 都先读到同一旧值，再按 A、B 顺序各自写回旧值减一。应用在每次写回后确认该笔成交。"
      : "A、B 依次执行 UPDATE … SET stock = stock - 1 WHERE stock > 0，各自提交。仅影响 1 行时确认成交。";
    return table(`初始库存 ${start} 件，A、B 各买 1 件。${rule}`, ["订单", index === 0 ? "先前读取值" : "更新检查值", "业务结果"], rows, safe) +
      `<p class="vis-summary">成交 ${sales} 单 · 剩余库存 ${stock} 件</p>`;
  }
  const sets = [
    [["m01-01", "app-python-01"], "给请求追加一个标签，沿引用检查模板", ["直接赋值", "浅拷贝字典", "另拷贝 tags 列表"], copyTags],
    [["m01-03", "app-python-06"], "改变消费方式，数一数实际读过的日志行", ["只创建生成器", "取 1 条错误", "取 2 条错误", "执行 list(errors)"], lazyLog],
    [["m03-02", "infra-os-08"], "向虚拟页写入，观察常驻页的变化", ["仅预留地址", "写 P1", "写 P1 两次", "依次写 P1、P2、P3"], demandPaging],
    [["m04-02", "app-parallel-01", "app-parallel-02"], "切换两次 I/O 的调度方式", ["依次 await", "同时调度，A 异步等待", "同时调度，A 同步阻塞"], eventLoop],
    [["m05-03"], "改变 recv 的分块，检查解析器留下什么", ["读 2 字节", "分次读 2、4 字节", "分次读 2、4、1 字节", "一次读 7 字节"], streamFrames],
    [["m05-04", "infra-net-11"], "改变客户端缓存，观察一次 GET 的响应", ["无本地副本", "持有 v4", "持有 v3"], cacheValidation],
    [["m07-02", "infra-sql-04"], "切换连接与聚合，找出每题的作答数", ["LEFT JOIN · COUNT(a.id)", "LEFT JOIN · COUNT(*)", "INNER JOIN · COUNT(a.id)"], joinCounts],
    [["m04-05", "m08-04"], "让两笔订单同时购买，核对成交单数", ["1 件 · 先读后写", "1 件 · 条件更新", "2 件 · 条件更新"], stockUpdate],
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
