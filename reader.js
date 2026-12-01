/* The reader shares the app's hash routes and lesson IDs. */
window.createLessonReader = function ({
  safe,
  info,
  api,
  learningHref,
  lessonHref,
  pageHead,
  button,
  main,
  source,
  sourceRow,
  lessons,
}) {
  let content, loading, loadError;
  const aliases = {
    "m01-01": ["共享引用", "浅拷贝", "可变对象"],
    "m01-02": ["哈希表", "哈希冲突", "字典"],
    "m01-03": ["生成器", "迭代器"],
    "m01-04": ["垃圾回收", "引用计数"],
    "m01-05": ["上下文管理器"],
    "m02-01": ["哈希查找"],
    "m02-02": ["滑动窗口"],
    "m02-03": ["链表"],
    "m02-04": ["二分查找"],
    "m02-05": ["广度优先", "拓扑排序", "BFS"],
    "m03-01": ["进程", "线程"],
    "m03-02": ["虚拟内存", "缺页"],
    "m03-03": ["死锁", "互斥锁"],
    "m03-04": ["系统调用", "用户态"],
    "m03-05": ["Linux 排障"],
    "m04-01": ["GIL"],
    "m04-02": ["事件循环", "协程"],
    "m04-03": ["背压", "信号量"],
    "m04-04": ["超时与取消", "取消信号"],
    "m04-05": ["竞态", "临界区"],
    "m05-01": ["DNS", "TLS"],
    "m05-02": ["三次握手", "TCP 连接"],
    "m05-03": ["字节流", "消息边界"],
    "m05-04": ["HTTP 缓存", "ETag"],
    "m05-05": ["流式响应", "SSE"],
    "m06-01": ["请求生命周期", "路由函数"],
    "m06-02": ["认证", "鉴权", "授权"],
    "m06-03": ["游标分页"],
    "m06-04": ["幂等键", "幂等性"],
    "m06-05": ["接口测试", "依赖替换"],
    "m07-01": ["外键", "唯一约束", "主键"],
    "m07-02": ["LEFT JOIN", "左连接"],
    "m07-03": ["窗口函数", "聚合函数"],
    "m07-04": ["事务", "回滚"],
    "m07-05": ["慢查询"],
    "m08-01": ["B+ 树", "二级索引", "回表"],
    "m08-02": ["联合索引", "EXPLAIN"],
    "m08-03": ["MVCC", "隔离级别", "一致性读"],
    "m08-04": ["行锁", "条件更新"],
    "m08-05": ["死锁重试"],
    "m09-01": ["有序集合", "Sorted Set"],
    "m09-02": ["缓存一致性", "缓存回填"],
    "m09-03": ["缓存击穿", "缓存穿透", "缓存雪崩"],
    "m09-04": ["TTL", "持久化", "淘汰策略"],
    "m09-05": ["分布式锁", "租约"],
    "m10-01": ["后台任务", "消息队列"],
    "m10-02": ["重复消费", "重复投递", "消息确认"],
    "m10-03": ["死信", "退避"],
    "m10-04": ["事务发件箱", "outbox"],
    "m10-05": ["分区内有序", "分区键"],
    "m11-01": ["连接池"],
    "m11-02": ["P95", "追踪", "分位数"],
    "m11-03": ["限流", "过载保护"],
    "m11-04": ["就绪检查", "健康检查"],
    "m11-05": ["故障演练"],
    "m12-01": ["异步分析服务"],
    "m12-02": ["RAG", "召回率"],
    "m12-03": ["工具执行", "检查点"],
    "m12-04": ["容量估算", "在途数"],
    "m12-05": ["项目答辩"],
  };
  function linkText(text, related) {
    const pairs = related.flatMap(([id]) =>
      [info(id)?.l.title, ...(aliases[id] || [])]
        .filter(Boolean)
        .map((word) => [word, id]),
    );
    pairs.sort((a, b) => b[0].length - a[0].length);
    const used = new Set();
    let cursor = 0,
      html = "";
    while (cursor < text.length) {
      let best = null;
      for (const [word, id] of pairs) {
        if (used.has(id)) continue;
        const pos = text.indexOf(word, cursor);
        if (pos !== -1 && (!best || pos < best.pos)) best = { pos, word, id };
      }
      if (!best) break;
      html +=
        safe(text.slice(cursor, best.pos)) +
        '<a class="knowledge-link" title="复习：' +
        safe(info(best.id).l.title) +
        '" href="' +
        learningHref(best.id) +
        '">' +
        safe(best.word) +
        "</a>";
      cursor = best.pos + best.word.length;
      used.add(best.id);
    }
    return html + safe(text.slice(cursor));
  }

  const demos = {
    "m01-01": {
      title: "跟踪 a 和 b 指向的列表",
      states: [
        ["a = ['茶']", "a", "", "['茶']", "先创建一份列表，并把名字 a 绑定到它。"],
        ["b = a", "a", "b", "['茶']", "新名字 b 绑定到已有对象，此时 a is b 为 True。"],
        ["b.append('糖')", "a", "b", "['茶', '糖']", "append 在同一列表末尾追加糖。沿 a 或 b 都能读到它。"],
        ["b = ['盐']", "a", "b", "['茶', '糖']", "给 b 重新赋值后，它指向一份新列表，a 仍指向原来的清单。"],
      ],
    },
    "m02-02": {
      title: "跟着指针扫描 abba",
      states: [
        [
          "读入第 1 个字符 a",
          "左端 0",
          "右端 0",
          "当前窗口　a",
          "窗口只含一个字符，目前最长长度是 1。",
        ],
        [
          "读入 b",
          "左端 0",
          "右端 1",
          "当前窗口　ab",
          "没有重复，最长长度变为 2。",
        ],
        [
          "再次读入 b",
          "左端 2",
          "右端 2",
          "当前窗口　b",
          "旧 b 在位置 1。左端跳到 2，跳过旧 b，最长记录仍为 2。",
        ],
        [
          "读入末尾的 a",
          "左端 2",
          "右端 3",
          "当前窗口　ba",
          "上次的 a 在 0，早已离开窗口。左端保持在 2，最终答案是 2。",
        ],
      ],
    },
    "m08-03": {
      title: "同一次提交，两种读法",
      states: [
        [
          "初始值 10；事务 A 第一次普通 SELECT",
          "A · READ COMMITTED　10",
          "A · REPEATABLE READ　10",
          "已提交的值　10",
          "对比 InnoDB 的两次独立实验，A 均在同一事务中使用普通快照读。",
        ],
        [
          "事务 B 将值更新为 20，暂未提交",
          "A 再读　10",
          "A 再读　10",
          "已提交的值　10",
          "两种级别均不读 B 尚未提交的改动。",
        ],
        [
          "B 提交；A 仍在原事务，再次 SELECT",
          "读已提交　20",
          "可重复读　10",
          "已提交的值　20",
          "前者按语句建立读取视图，后者继续使用第一次一致性读建立的视图。",
        ],
        [
          "A 提交，在新事务中普通 SELECT",
          "读已提交　20",
          "可重复读　20",
          "已提交的值　20",
          "新事务建立新的读取视图。这里讨论的普通 SELECT 没有加 FOR UPDATE。",
        ],
      ],
    },
    "m09-02": {
      title: "逐帧重放一次旧值回填",
      states: [
        [
          "缓存到期",
          "读请求 R 等待数据",
          "写请求 W 尚未开始",
          "数据库 v1　/　缓存空",
          "缓存查不到，R 转去读数据库。",
        ],
        [
          "R 读取 v1 后暂时挂起",
          "R 手里有 v1",
          "W 尚未开始",
          "数据库 v1　/　缓存空",
          "R 此时还没来得及回填缓存。",
        ],
        [
          "W 写库提交，然后删除缓存",
          "R 手里仍有 v1",
          "W 已完成",
          "数据库 v2　/　缓存空",
          "写操作已经成功，但 R 的旧副本仍在内存里。",
        ],
        [
          "R 恢复并写回 v1",
          "R 写入旧副本",
          "W 已完成",
          "数据库 v2　/　缓存 v1",
          "下一次读会命中旧值。画出这个窗口以后，再判断业务能接受多长时间的陈旧数据。",
        ],
      ],
    },
  };
  function labFigure(id) {
    const wrap = (title, body, note) =>
      '<figure class="lab-figure"><figcaption><span class="sample-caption">教学示例</span>' +
      title +
      "</figcaption>" +
      body +
      "<p>" +
      note +
      "</p></figure>";
    const table = (heads, rows) =>
      '<div class="mini-table"><table><thead><tr>' +
      heads.map((x) => '<th scope="col">' + x + "</th>").join("") +
      "</tr></thead><tbody>" +
      rows
        .map(
          (r) => "<tr>" + r.map((x) =>
            (/^\d+$/.test(x) ? '<td class="numeric">' : "<td>") + x + "</td>",
          ).join("") + "</tr>",
        )
        .join("") +
      "</tbody></table></div>";
    const sequence = (left, right, rows) =>
      '<div class="seq-parties"><b>' +
      left +
      "</b><b>" +
      right +
      '</b></div><ol class="seq-lines">' +
      rows
        .map(
          ([direction, label]) =>
            '<li class="' +
            direction +
            '"><span>' +
            label +
            '</span><i aria-hidden="true"></i></li>',
        )
        .join("") +
      "</ol>";
    const bars = (rows) =>
      '<div class="time-bars">' +
      rows
        .map(
          ([name, from, width, value]) =>
            "<div><span>" +
            name +
            '</span><div class="bar-track" aria-hidden="true"><i style="margin-left:' +
            from +
            "%;width:" +
            width +
            '%"></i></div><b>' +
            value +
            "</b></div>",
        )
        .join("") +
      "</div>";
    switch (id) {
      case "m03-02":
        return wrap(
          "把虚拟地址拆成两部分",
          '<div class="addr-bits"><span>页号 2</span><span>页内偏移 17</span></div>' +
            table(
              ["页表项", "映射到的物理页框"],
              [
                ["页 0", "框 7"],
                ["页 1", "尚未驻留"],
                ["页 2", "框 5"],
              ],
            ) +
            '<div class="addr-bits resolved"><span>页框 5</span><span>页内偏移 17</span></div>',
          "假设每页 4096 字节。虚拟地址 8209 = 2 × 4096 + 17。查表只替换页号，实际物理地址是 5 × 4096 + 17 = 20497。",
        );
      case "m04-02":
        return wrap(
          "两个请求各等 200 毫秒，会排成几排？",
          bars([
            ["顺序 · A", 0, 48, "0–200"],
            ["顺序 · B", 50, 48, "200–400"],
            ["并发 · A", 0, 48, "0–200"],
            ["并发 · B", 0, 48, "约 0–200"],
          ]),
          "条带表示等待期间，单位是毫秒。两个非阻塞等待可以重叠。图中忽略调度开销，两者同时在等待也只需要一个事件循环线程。",
        );
      case "m05-02":
        return wrap(
          "沿时间从上往下读三次握手",
          sequence("客户端", "服务端", [
            ["right", "① SYN　seq=100"],
            ["left", "② SYN+ACK　seq=500，ack=101"],
            ["right", "③ ACK　ack=501"],
          ]),
          "箭头指向接收方。ack 表示期待的下一个序号，SYN 各占用一个序号。第二步已经确认客户端发来的 SYN，第三步让服务端也知道自己的 SYN 被收到。",
        );
      case "m06-03":
        return wrap(
          "在排序队列上画出下一页的起点",
          '<div class="page-strip"><span>(30, 8)</span><span>(30, 7)</span><b>游标</b><span>(30, 6)</span><span>(29, 9)</span></div>',
          "每个括号都是（时间，ID），两个字段均降序。每页两项，第一页最后一项是 (30,7)。下一页从严格小于它的 (30,6) 开始。如果只记时间 30，再查时间小于 30，就漏掉了 (30,6)。",
        );
      case "m07-02":
        return wrap(
          "看见 LEFT JOIN 补出来的空行",
          table(
            ["用户表 id", "姓名"],
            [
              ["1", "小陈"],
              ["2", "小余"],
            ],
          ) +
            table(
              ["任务表 id", "user_id"],
              [
                ["11", "1"],
                ["12", "1"],
              ],
            ) +
            '<div class="table-down">↓ 按 用户.id = 任务.user_id 左连接</div>' +
            table(
              ["姓名", "任务 id"],
              [
                ["小陈", "11"],
                ["小陈", "12"],
                ["小余", "NULL"],
              ],
            ),
          "小陈有两个匹配项，出现两行。小余没有匹配项，左连接仍把他保留下来。按姓名分组后，COUNT(任务.id) 给小余计为 0，而 COUNT(*) 计为 1。",
        );
      case "m08-01":
        return wrap(
          "在一棵小 B+ 树里找键 23",
          '<div class="tree-demo"><div class="tree-root">根页　20 ｜ 40</div><div class="tree-branches">↙　　　　 ↓　　　　 ↘</div><div class="tree-leaves"><span>4 ｜ 12</span><b>20 ｜ 23 ｜ 31</b><span>40 ｜ 58</span></div><div class="leaf-note">叶页按键排序，并有相邻页指针 →</div></div>',
          "这个示意采用右侧子树最小键作分隔。23 位于 [20,40)，所以只需走到中间叶页。找 23 至 45 的范围时，从命中位置继续沿叶页扫描即可。真实页通常能放很多键。",
        );
      case "m10-02":
        return wrap(
          "确认丢失为什么会重投",
          sequence("消息队列", "消费者", [
            ["right", "① 投递消息 #17"],
            ["local", "② 消费者提交数据库写入，随后进程退出"],
            ["right", "③ 恢复后再次投递 #17"],
            ["left", "④ 识别 #17 已处理，发送确认"],
          ]),
          "① 和 ③ 是两次交付，却代表同一个业务事件。在同一事务内记录事件编号和业务结果，可以区分“收到了几次”和“产生了几次效果”。",
        );
      case "m11-02":
        return wrap(
          "一条 1000 毫秒请求的瀑布图",
          bars([
            ["排队", 0, 45, "450 ms"],
            ["查数据库", 45, 5, "50 ms"],
            ["等待首包", 50, 35, "350 ms"],
            ["后续生成", 85, 15, "150 ms"],
          ]),
          "各段来自同一条串行请求，左边缘表示开始时间。等待首包完成时已用 850 毫秒。若以用户看到第一个字符为目标，缩短最后 150 毫秒不能改善这个指标。",
        );
      case "m12-02":
        return wrap(
          "把检索失误和回答失误分开",
          table(
            ["文档", "人工标注相关？", "进入本次前 2 名？"],
            [
              ["A", "是", "是"],
              ["B", "否", "是"],
              ["C", "是", "否"],
            ],
          ),
          "两篇相关资料中召回一篇，所以 Recall@2 = 1/2。两篇被选资料中有一篇相关，所以 Precision@2 也是 1/2。即使 A 已经召回，模型仍可能误读它；还要检查回答里的结论能否由 A 支持。",
        );
      default:
        return "";
    }
  }

  function demoFrame(id, index = 0) {
    const demo = demos[id];
    if (!demo) return "";
    const [op, left, right, result, why] = demo.states[index];
    let diagram;
    if (id === "m01-01") {
      const split = index === 3;
      diagram = '<div class="ref-map' + (split ? " is-split" : index ? " is-shared" : "") + '">' +
        '<b class="ref-name name-a">a</b><i class="ref-line line-a" aria-hidden="true"></i>' +
        '<div class="ref-target target-a"><small>列表 A</small><code>' + safe(result) + '</code></div>' +
        (index ? '<b class="ref-name name-b">b</b><i class="ref-line line-b" aria-hidden="true"></i>' : '') +
        (split ? '<div class="ref-target target-b"><small>列表 B</small><code>[\'盐\']</code></div>' : '') + '</div>';
    } else if (id === "m02-02") {
      const bounds = [[0, 0], [0, 1], [2, 2], [2, 3]][index];
      diagram = '<ol class="window-chars" aria-label="abba 中的当前窗口">' +
        [..."abba"].map((char, i) => '<li class="' + (i >= bounds[0] && i <= bounds[1] ? "in-window" : "") +
          '"><small>下标 ' + i + '</small><b>' + char + '</b><span>' +
          (i === bounds[0] && i === bounds[1] ? "左 / 右" : i === bounds[0] ? "左端" : i === bounds[1] ? "右端" : "") + '</span></li>').join('') + '</ol>';
    } else {
      diagram = '<div class="frame-refs"><span>' + safe(left) + '</span><span>' + safe(right) +
        '</span></div><div class="frame-result">' + safe(result) + '</div>';
    }
    return '<section class="reader-demo" data-demo="' + safe(id) + '"><h3>' + safe(demo.title) +
      '</h3><div aria-live="polite"><code class="demo-op">' + safe(op) + '</code>' + diagram + '<p class="demo-caption">' + safe(why) +
      '</p></div><div class="canvas-transport"><span class="frame-counter">帧 ' + (index + 1) + ' / ' + demo.states.length +
      '</span><button class="btn outline" type="button" data-frame="' + (index - 1) + '"' +
      (!index ? ' disabled' : '') + '>上一帧</button><button class="btn primary" type="button" data-frame="' + (index + 1) +
      '"' + (index === demo.states.length - 1 ? ' disabled' : '') + '>下一帧 →</button></div></section>';
  }
  function jumpBar(origin) {
    return origin
      ? '<button class="link read-back" data-read-back>← 回到「' +
          safe(origin.title) +
          "」刚才的位置</button>"
      : "";
  }
  const stages = ["看情境", "跟着推演", "自己预测", "换个场景"];
  const modeNames = {
    guided: "分步学习",
    remedial: "提示练习",
    challenge: "试着迁移",
  };
  let active = null;
  let glossary = {};
  function activeId() {
    const match = /^#learn\/([^/]+)$/.exec(location.hash);
    return match ? decodeURIComponent(match[1]) : null;
  }
  function neighbors(t) {
    return t.related.map((item) =>
      Array.isArray(item) ? item : [item, info(item)?.l.title || item],
    );
  }
  function termsFor(l, t) {
    const original = t.terms || [];
    const texts = [
      l.title,
      t.pedagogy?.scene || "",
      t.concept,
      t.strategy,
      t.handling,
    ].map((s) => (s || "").toLowerCase());
    const found = [];
    for (const [name, def] of Object.entries(glossary)) {
      const word = name.toLowerCase();
      const re = /^[a-z0-9_]+$/.test(word)
        ? new RegExp("\\b" + word + "\\b", "i")
        : null;
      const at = texts.findIndex((line) =>
        re ? re.test(line) : line.includes(word),
      );
      if (at >= 0 && !original.some(([label]) => label === name))
        found.push({ name, def, at });
    }
    return [
      ...original,
      ...found
        .sort((a, b) => a.at - b.at || b.name.length - a.name.length)
        .map(({ name, def }) => [name, def]),
    ].slice(0, 4);
  }
  function showTerms(l, t, text) {
    const words = termsFor(l, t);
    if (!words.length) return "";
    return (
      '<details class="guide study-words" id="read-terms"><summary>先认识这 ' +
      words.length +
      ' 个词</summary><dl class="reader-terms">' +
      words
        .map(
          ([word, def]) =>
            "<div><dt>" + safe(word) + "</dt><dd>" + text(def) + "</dd></div>",
        )
        .join("") +
      "</dl></details>"
    );
  }
  function stepButton(step, label, primary = false) {
    return (
      '<button type="button" class="btn ' +
      (primary ? "primary" : "outline") +
      '" data-stage="' +
      step +
      '">' +
      safe(label) +
      "</button>"
    );
  }
  function workedSteps(t) {
    if (t.steps) return t.steps;
    return [
      ["先弄清原理", t.concept],
      ["选择实现方式", t.strategy],
      ["遇到异常怎么查", t.handling],
    ];
  }
  function diagramContext(id, t, text) {
    if (id === "m01-01") {
      const definition = t.example.split("\n\n")[0];
      return '<div class="diagram-context has-code"><div><strong>原题条件</strong><p>从购物清单换到下面的函数。连续调用 ' +
        '<code>add(1)</code> 和 <code>add(2)</code>，观察两次返回值。图中的 L 指默认参数 <code>buf</code> 绑定的列表。</p></div>' +
        '<pre><code>' + safe(definition) + '</code></pre></div>';
    }
    return '<div class="diagram-context"><strong>本课原题</strong><p>' + text(info(id).l.question) + '</p></div>';
  }
  function predictionWalk(id, q, text) {
    const rows = q.walkthrough || [["找出已知条件", q.scene], ["沿线索推一步", q.hint], ["核对结果", q.why]];
    const steps = rows.map(([label, detail], i) => '<li><details class="guide"' + (i === 0 ? ' open' : '') +
      '><summary>' + safe(label) + '</summary><p>' + text(detail) + '</p></details></li>').join('');
    return '<div class="prediction-walk scene-workspace"><div class="scene-pane">' + window.lessonVisuals.scene(id, q, safe) +
      '</div><div><h3>' + safe(q.prompt) + '</h3><ol>' + steps + '</ol></div></div>';
  }
  function walkthrough(id, t, text, s) {
    const model = window.lessonVisuals.model(id, t);
    const index = Math.max(0, Math.min(s.frame || 0, model.rows.length - 1));
    const experiment = window.lessonVisuals.experiment(id, s.visualCase, safe);
    const staticFigure = labFigure(id);
    const views = [];
    if (experiment) views.push(["experiment", "条件实验"]);
    if (demos[id]) views.push(["demo", "逐帧演示"]);
    views.push(["diagram", "原题节点"]);
    if (staticFigure) views.push(["figure", "补充图解"]);
    views.push(["prediction", "本次预测"]);
    const hasCheck = s.record.checkpoint && !s.record.checkpoint.superseded;
    const current = views.some(([key]) => key === s.canvasView) ? s.canvasView : (hasCheck ? "prediction" : views[0][0]);
    let figure;
    if (current === "prediction") figure = predictionWalk(id, t.pedagogy, text);
    if (current === "experiment") figure = experiment;
    if (current === "demo") figure = demoFrame(id, s.demoFrame || 0);
    if (current === "figure") figure = staticFigure;
    if (current === "diagram") {
      figure = diagramContext(id, t, text) + window.lessonVisuals.draw(id, t, index, safe, text) +
        '<div class="canvas-transport"><span class="frame-counter">节点 ' +
        (index + 1) + ' / ' + model.rows.length + '</span>' +
        '<button type="button" class="btn outline" data-walk="' + (index - 1) + '"' +
        (index === 0 ? ' disabled' : '') + '>上一项</button>' +
        (index + 1 < model.rows.length
          ? '<button type="button" class="btn primary" data-walk="' + (index + 1) + '">下一项 →</button>'
          : stepButton(2, "返回预测 →", true)) + '</div>';
    }
    const switcher = views.length > 1
      ? '<div class="canvas-switch" role="group" aria-label="选择推演画布">' +
        views.map(([key, label]) => '<button type="button" data-canvas="' + key + '" aria-pressed="' + (key === current) + '">' + label + '</button>').join('') + '</div>'
      : '';
    return '<div class="walk-header"><h2 tabindex="-1" data-study-heading>跟着推演</h2>' + switcher +
      '</div><div class="walk-canvas" data-canvas-view="' + current + '">' + figure + '</div>' +
      '<div class="walk-footer"><details class="guide"><summary>老师的逐步讲解</summary><p>' + text(t.pedagogy.hint) + '</p>' +
      workedSteps(t).map(([name, detail]) => '<h4>' + safe(name) + '</h4><p>' + text(detail) + '</p>').join("") +
      '</details>' + (t.example
        ? '<details class="guide" id="read-example"><summary>完整代码示例</summary><pre tabindex="0"><code>' +
          safe(t.example) + '</code></pre><p>' + text(t.explain) + '</p></details>'
        : '') + '</div><div class="stage-actions">' + stepButton(2, "回到预测 →", current !== "diagram") + tutorButton() + '</div>';
  }
  function tutorButton() {
    return '<button class="lesson-tutor" type="button" data-open-tutor>问助教 ↗</button>';
  }
  function introduction(id, q, text, s) {
    const firstWalk = s.record.teacher_preference?.value === "diagram";
    const actions = firstWalk
      ? stepButton(1, "跟着推演 →", true) + stepButton(2, "先猜一次")
      : stepButton(2, "先猜一次 →", true) + stepButton(1, "跟着推演");
    return '<div class="scene-workspace"><div class="scene-pane">' + window.lessonVisuals.scene(id, q, safe) +
      '</div><div class="predict-pane"><div class="question-head"><span>问题情境</span>' + tutorButton() +
      '</div><h2 tabindex="-1" data-study-heading>' + safe(q.prompt) + '</h2><p class="scenario-copy">' + text(q.scene) +
      '</p><div class="stage-actions">' + actions + '</div></div></div>';
  }
  const confidenceLabels = { unsure: "不确定", sure: "有把握" };
  function confidenceChoices(s) {
    return '<div class="prediction-confidence" role="group" aria-label="作答前的把握（可选）"><span>作答前的把握 <small>可选</small></span>' +
      Object.entries(confidenceLabels).map(([value, label]) =>
        '<button type="button" data-confidence="' + value + '" aria-pressed="' + (s.confidence === value) + '"' +
        (s.busy ? ' disabled' : '') + '>' + label + '</button>').join('') + '</div>';
  }
  function predictionHint(s) {
    if (s.recall) return s.hint;
    const preference = s.record.teacher_preference?.value;
    return s.hint || preference === "hint" || (s.record.mode === "remedial" && preference !== "predict");
  }
  function checkpoint(id, t, s, text) {
    const q = t.pedagogy;
    const last = s.submitted || (s.record.checkpoint?.superseded ? null : s.record.checkpoint);
    const done = last?.correct && !s.retry;
    const wrong = last && !last.correct && !s.retry;
    const answered = done || wrong;
    const showHint = !answered && predictionHint(s);
    const question = '<div class="question-head"><span>' + (answered ? "预测结果" : "做个预测") +
      '</span>' + tutorButton() + '</div><h2 tabindex="-1" data-study-heading>' + safe(q.prompt) + '</h2>';
    const choices = '<div class="study-choices" role="group" aria-label="预测选项">' +
      q.options.map((label, i) => '<button type="button" class="study-choice" data-predict="' + i + '"' +
        (answered || s.busy ? ' disabled' : '') + ' aria-pressed="' + Boolean(answered && last.choice === i) +
        '"><span class="choice-key" aria-hidden="true">' + String.fromCharCode(65 + i) +
        '</span><span>' + safe(label) + '</span>' +
        (answered && last.choice === i ? '<small>已选</small>' : '') + '</button>').join('') + '</div>';
    let feedback = '';
    if (answered) {
      const support = last.used_help === null ? '课内帮助情况未记录' :
        last.used_help ? '作答前有课内提示、推演或前次反馈记录' : '作答前无课内帮助记录';
      feedback = '<div class="study-feedback' + (done ? ' is-correct' : '') +
        '" role="status" tabindex="-1" data-study-focus><strong>' + safe(last.feedback.title) +
        '</strong><p class="prediction-receipt">' + (confidenceLabels[last.confidence] || '未标注把握') + ' · ' + support +
        '</p><p>' + text(done ? q.why || t.answer : q.hint) + '</p><p>' + safe(last.feedback.next_step) + '</p></div>';
    } else if (showHint) {
      feedback = '<div class="study-feedback" role="status" tabindex="-1" data-study-focus><strong>思考提示</strong><p>' +
        text(q.hint) + '</p></div>';
    }
    const again = '<button class="' + (done || last?.confidence === "sure" ? 'lesson-text-action' : 'btn primary') +
      '" type="button" data-predict-again>重新预测</button>';
    let controls;
    if (done && last.confidence === "unsure") {
      controls = stepButton(1, '回到推演找理由 →', true) + stepButton(3, '换个场景') + again;
    } else if (done) {
      controls = stepButton(3, '换个场景 →', true) + again;
    } else if (wrong && last.confidence === "sure") {
      controls = stepButton(1, '去推演检查条件 →', true) + again;
    } else if (wrong) {
      controls = again + stepButton(1, '重看推演');
    } else {
      controls = stepButton(1, '带我推演 →') +
        (!showHint ? '<button class="lesson-text-action" type="button" data-predict-hint>给个提示</button>' : '');
    }
    return '<div class="scene-workspace"><div class="scene-pane">' + window.lessonVisuals.scene(id, q, safe) +
      '<details class="scene-prompt"><summary>展开原题情境</summary><p>' + text(q.scene) + '</p></details></div>' +
      '<div class="predict-pane">' + question + (answered ? '' : confidenceChoices(s)) + choices + feedback +
      '<div class="stage-actions">' + controls + '</div></div></div>';
  }
  function studyActivity(id, t, l, s, text) {
    const step = s.step, q = t.pedagogy;
    const rows = window.lessonVisuals.model(id, t).rows;
    const node = rows[Math.max(0, Math.min(s.frame || 0, rows.length - 1))][0];
    const context = [l.title + " · 问题情境", l.title + " · " + node, l.title + " · " + q.prompt, l.title + " · 迁移复述"][step];
    let work;
    if (step === 0) {
      work = introduction(id, q, text, s);
    } else if (step === 1) {
      work = walkthrough(id, t, text, s);
    } else if (step === 3) {
      work = '<div class="transfer-work"><div class="question-head"><span>换个场景</span>' + tutorButton() +
        '</div><h2 tabindex="-1" data-study-heading>' + text(l.transfer) + '</h2>' +
        '<p>说说你会怎么做，以及怎样验证结果。</p><div class="stage-actions">' +
        button("写下回答并安排复习", lessonHref(id, "transfer"), "checklist", "primary") +
        stepButton(1, "回看推演") + '</div><details class="guide"><summary>对照复述要点</summary><ul>' +
        (l.transfer_points || []).map((p) => '<li>' + text(p) + '</li>').join("") + '</ul></details></div>';
    } else {
      work = checkpoint(id, t, s, text);
    }
    const stageNav = '<nav class="study-stage-nav" aria-label="课堂步骤">' +
      stages.map((name, i) => '<button class="btn outline" type="button" data-stage="' + i + '"' +
        (i === step ? ' aria-current="step"' : '') + '><span class="stage-count">' +
        (i + 1) + '</span>' + name + '</button>').join('') + '</nav>';
    const memory = '<details class="lesson-memory"><summary>老师的记忆 · ' +
      safe(modeNames[s.record.mode] || "分步学习") + '</summary><p>' + safe(s.record.reason) +
      (s.record.teacher_preference?.value && s.record.teacher_preference.value !== "auto" ? ' ' + safe(s.record.teacher_preference.reason) : '') +
      ' <a href="/memory">查看或纠正记忆 ↗</a></p></details>';
    return stageNav + '<section id="study-current" class="study-step" data-tutor-context="' + safe(context) +
      '" data-tutor-mode="' + safe(s.record.mode) + '">' + work + '</section>' +
      (s.problem ? '<p class="error" role="alert">' + safe(s.problem) + '</p>' : '') +
      '<div class="lesson-meta">' + memory + showTerms(l, t, text) + '</div>';
  }
  function supplementary(l, t, text, related) {
    const add = t.extensions || [];
    const refs = l.sources
      .map(source)
      .filter(Boolean)
      .map((src) => sourceRow(src, true))
      .join("");
    return (
      '<details class="guide study-notes"><summary>查完整讲义、图解与自测</summary>' +
      "<p>" +
      text(t.intro || t.concept) +
      "</p>" +
      '<details class="guide"><summary>逐项阅读图注</summary><dl class="reader-terms">' +
      (t.diagram?.nodes || window.lessonVisuals.model(l.id, t).rows).map(([name, detail]) =>
        '<div><dt>' + safe(name) + '</dt><dd>' + text(detail) + '</dd></div>').join("") +
      '</dl></details>' + labFigure(l.id) +
      '<ol class="reader-steps">' +
      workedSteps(t)
        .map(
          ([name, detail], i) =>
            "<li><span>" +
            (i + 1) +
            "</span><div><h3>" +
            safe(name) +
            "</h3><p>" +
            text(detail) +
            "</p></div></li>",
        )
        .join("") +
      "</ol>" +
      (t.example
        ? '<pre tabindex="0"><code>' +
          safe(t.example) +
          "</code></pre><p>" +
          text(t.explain) +
          "</p>"
        : "") +
      "<h3>合上笔记，自己判断</h3><p>" +
      text(t.check) +
      '</p><details class="guide"><summary>核对解释</summary><p>' +
      text(t.answer) +
      "</p></details></details>" +
      '<details id="read-related" class="guide reader-neighbors"><summary>回顾相关知识点</summary>' +
      '<div class="vis-neighbors"><strong class="vis-current-topic"><small>本课</small>' + safe(l.title) + '</strong>' +
      '<ul aria-label="相连课程">' +
      related.map(([other, why]) => {
        const title = info(other).l.title;
        return '<li><a class="related-entry" href="' + learningHref(other) + '"><strong>' + safe(title) +
          ' ↗</strong>' + (why === title ? "" : '<span>' + safe(why) + '</span>') + '</a></li>';
      }).join("") +
      '</ul></div>' +
      (add.length
        ? '<details class="guide"><summary>沿本课延伸的 ' + add.length + ' 节课</summary><div class="btn-row">' +
          add.map(other => button(info(other).l.title, learningHref(other), "book")).join("") + '</div></details>'
        : "") +
      '<a href="#concepts/' + encodeURIComponent(l.id) + '">在全景中查看本课的相连知识点</a></details><details class="guide reader-sources"><summary>本课参考原文</summary>' +
      refs +
      '<a href="/coverage">浏览原文目录</a></details>'
    );
  }
  function reading(id) {
    const entry = info(id),
      t = content[id];
    if (!entry || !t)
      return pageHead(
        "找不到这一课",
        "请从课程路线选择一个知识点。",
        button("课程路线", "#path", "back"),
      );
    const { l, m, li } = entry,
      s = active;
    const related = neighbors(t),
      text = (v) => linkText(v, related);
    const ordered = lessons(),
      idx = ordered.findIndex((row) => row.l.id === id);
    const previous = ordered[idx - 1],
      next = ordered[idx + 1];
    const unit =
      s?.id === id && s.record
        ? studyActivity(id, t, l, s, text)
        : s?.problem
          ? '<p class="error" role="alert">' +
            safe(s.problem) +
            '</p><button class="btn outline" type="button" data-progress-retry>重新读取学习进度</button>'
          : '<p class="empty" role="status">正在读取本课进度…</p>';
    return (
      jumpBar(history.state?.readingOrigin) +
      pageHead(
        l.title,
        m.title + " · 第 " + (li + 1) + " 课",
        '<div class="btn-row">' + button("在全景中定位", "#concepts/" + encodeURIComponent(id), "back") +
          (l.practice_board ? button("动手摆卡", "/boards/" + encodeURIComponent(id), "layers") : "") +
          button("本课练习", lessonHref(id), "checklist") + "</div>",
      ) +
      '<div class="reading-grid"><article class="reader-paper"><div id="study-unit" data-lesson="' +
      safe(id) +
      '">' +
      unit +
      "</div>" +
      '<details class="lesson-resources"><summary>查阅本课资料</summary>' + supplementary(l, t, text, related) + '</details>' +
      '<nav class="reading-pager" aria-label="相邻课时">' +
      (previous
        ? button(
            "上一课 · " + previous.l.title,
            learningHref(previous.l.id),
            "back",
          )
        : "") +
      (next
        ? button("下一课 · " + next.l.title, learningHref(next.l.id))
        : "") +
      "</nav></article></div>"
    );
  }
  function refreshUnit(s, focus) {
    const unit = main.querySelector("#study-unit");
    if (active !== s || activeId() !== s.id || unit?.dataset.lesson !== s.id)
      return;
    if (!s.record) {
      main.innerHTML = reading(s.id);
      return;
    }
    const t = content[s.id],
      { l } = info(s.id);
    unit.innerHTML = studyActivity(s.id, t, l, s, (v) =>
      linkText(v, neighbors(t)),
    );
    updateCanvasContext(s);
    restoreReading(s);
    if (focus)
      (
        unit.querySelector(focus) || unit.querySelector("[data-study-heading]")
      )?.focus({ preventScroll: true });
  }
  function updateCanvasContext(s) {
    const section = main.querySelector("#study-current");
    const canvas = section?.querySelector(".walk-canvas");
    if (!canvas) return;
    const heading = canvas.querySelector("figcaption strong, .reader-demo h3, .lab-figure figcaption");
    const point = canvas.querySelector('[data-visual-case][aria-pressed="true"], [data-visual-point][aria-pressed="true"] span, .demo-op');
    section.dataset.tutorContext = [info(s.id).l.title, heading?.textContent, point?.textContent].filter(Boolean).join(" · ");
  }
  function restoreReading(s) {
    if (
      !s?.restore ||
      !s.record ||
      active !== s ||
      main.querySelector("#study-unit")?.dataset.lesson !== s.id
    )
      return;
    if (s.restore.step === s.step) {
      main.querySelectorAll(".reader-paper details").forEach((el, i) => {
        el.open = Boolean(s.restore.open[i]);
      });
      window.scrollTo(0, history.state?.readingY || 0);
    }
    s.restore = null;
  }
  function suggestedStage(record) {
    if (Number.isInteger(record.step)) return record.step;
    if (record.checkpoint?.correct && !record.checkpoint.superseded) return 3;
    if (Number.isInteger(record.preferred_step)) return record.preferred_step;
    return record.mode === "guided" ? 0 : 2;
  }
  function loadProgress(id) {
    const s = {
      id,
      frame: 0,
      step: 0,
      record: null,
      busy: false,
      hint: false,
      confidence: null,
      retry: false,
      problem: "",
      pendingChoice: null,
    };
    const saved = history.state?.lessonReading;
    if (saved?.id === id && Array.isArray(saved.open)) {
      s.restore = saved;
      s.frame = saved.frame;
      s.canvasView = saved.canvasView;
      s.visualCase = saved.visualCase || 0;
      s.demoFrame = saved.demoFrame || 0;
    }
    active = s;
    api("/api/learning/" + encodeURIComponent(id))
      .then((data) => {
        s.record = data;
        const url = new URL(location.href);
        if (active === s && activeId() === id && url.searchParams.get("redo") === "prediction") {
          s.step = 2;
          s.retry = true;
          s.recall = true;
          s.restore = null;
          url.searchParams.delete("redo");
          history.replaceState(history.state, "", url);
        } else {
          s.step = suggestedStage(data);
        }
        if (s.step === 1) return markWalk(s);
      })
      .catch((err) => {
        s.problem = err.message;
      })
      .finally(() => refreshUnit(s));
    return s;
  }
  async function markWalk(s) {
    if (s.walked) return;
    s.walkKey ||= crypto.randomUUID();
    await api("/api/teacher-memory/help/" + encodeURIComponent(s.id), "POST", {event_id:s.walkKey, kind:"walk"});
    s.walked = true;
  }
  async function chooseStage(s, step) {
    if (!s.record || s.busy || step === s.step || step < 0 || step > 3) return;
    s.busy = true;
    s.problem = "";
    try {
      s.record = await api(
        "/api/learning/" + encodeURIComponent(s.id) + "/step",
        "PUT",
        { step },
      );
      if ((s.step === 0 || s.step === 2) && step === 1) s.canvasView = "prediction";
      s.step = step;
      s.submitted = null;
      if (step === 1) await markWalk(s);
    } catch (err) {
      s.problem = err.message;
    } finally {
      s.busy = false;
      refreshUnit(s, "[data-study-heading]");
    }
  }
  async function predict(s, choice) {
    if (!s.record || s.busy) return;
    s.busy = true;
    s.problem = "";
    const event =
      s.pendingChoice?.choice === choice && s.pendingChoice.confidence === s.confidence
        ? s.pendingChoice
        : {
            choice, confidence: s.confidence, event_id: crypto.randomUUID(),
            assisted: Boolean(s.walked || predictionHint(s) || (s.retry && !s.recall)),
          };
    s.pendingChoice = event;
    refreshUnit(s);
    try {
      s.record = await api(
        "/api/learning/" + encodeURIComponent(s.id) + "/checkpoint",
        "POST",
        event,
      );
      s.submitted = s.record.submitted;
      s.step = 2;
      s.retry = false;
      s.recall = false;
      s.hint = false;
      s.confidence = null;
      s.pendingChoice = null;
      window.dispatchEvent(new Event("studio:learning-changed"));
    } catch (err) {
      s.problem = err.message;
    } finally {
      s.busy = false;
      refreshUnit(s, "[data-study-focus]");
    }
  }
  function page(id) {
    if (id && active?.id !== id) loadProgress(id);
    if (content) {
      if (active?.restore) requestAnimationFrame(() => restoreReading(active));
      return reading(id);
    }
    if (loadError)
      return (
        pageHead("讲解暂时没有载入", loadError) +
        '<button class="btn primary" data-read-retry>重新加载</button>'
      );
    if (!loading)
      loading = Promise.all([
        api("/api/tutorials"),
        api("/api/lesson-glossary"),
      ])
        .then(([data, words]) => {
          content = data;
          glossary = words;
        })
        .catch((e) => {
          loadError = e.message;
        })
        .finally(() => {
          loading = null;
          const match = /^#learn\/([^/]+)$/.exec(location.hash);
          if (match) {
            main.innerHTML = page(decodeURIComponent(match[1]));
            window.scrollTo(0, history.state?.readingY || 0);
          }
        });
    return '<p class="empty" role="status">正在打开图解课堂…</p>';
  }
  main.addEventListener("click", (event) => {
    const b = event.target.closest("button");
    const s = active;
    const link = event.target.closest('a[href^="#"]');
    if (link && s && activeId() === s.id && link.hash !== location.hash) {
      const open = [...main.querySelectorAll(".reader-paper details")].map(
        (e) => e.open,
      );
      history.replaceState(
        {
          ...history.state,
          lessonReading: { id: s.id, frame: s.frame, step: s.step, canvasView: s.canvasView, visualCase: s.visualCase, demoFrame: s.demoFrame, open },
        },
        "",
      );
    }
    if (!b) return;
    if (b.hasAttribute("data-progress-retry") && activeId()) {
      loadProgress(activeId());
      main.innerHTML = reading(activeId());
      return;
    }
    if (s && activeId() === s.id && s.record && b.closest("#study-unit")) {
      if (b.hasAttribute("data-canvas")) {
        s.canvasView = b.dataset.canvas;
        refreshUnit(s, '[data-canvas="' + s.canvasView + '"]');
        return;
      }
      if (b.hasAttribute("data-visual-point")) {
        s.frame = Number(b.dataset.visualPoint);
        refreshUnit(s, '[data-visual-point="' + s.frame + '"]');
        return;
      }
      if (b.hasAttribute("data-visual-case")) {
        s.visualCase = Number(b.dataset.visualCase);
        const figure = b.closest(".vis-lab");
        figure.outerHTML = window.lessonVisuals.experiment(s.id, s.visualCase, safe);
        updateCanvasContext(s);
        main.querySelector('#study-current [data-visual-case="' + s.visualCase + '"]')?.focus({ preventScroll: true });
        return;
      }
      if (b.hasAttribute("data-stage")) chooseStage(s, Number(b.dataset.stage));
      if (b.hasAttribute("data-walk")) {
        s.frame = Number(b.dataset.walk);
        refreshUnit(s, `[data-visual-point="${s.frame}"]`);
      }
      if (b.hasAttribute("data-predict-hint")) {
        if (s.busy) return;
        s.busy = true;
        s.pendingHelp ||= crypto.randomUUID();
        b.disabled = true;
        api("/api/teacher-memory/help/" + encodeURIComponent(s.id), "POST", {event_id: s.pendingHelp})
          .then(() => { s.hint = true; s.pendingHelp = null; s.problem = ""; })
          .catch(err => { s.problem = err.message; })
          .finally(() => { s.busy = false; refreshUnit(s, "[data-study-focus]"); });
      }
      if (b.hasAttribute("data-predict-again")) {
        s.retry = true;
        s.confidence = null;
        refreshUnit(s, "[data-confidence]");
      }
      if (b.hasAttribute("data-confidence") && !s.busy) {
        const value = b.dataset.confidence;
        s.confidence = s.confidence === value ? null : value;
        refreshUnit(s, '[data-confidence="' + value + '"]');
      }
      if (b.hasAttribute("data-predict")) predict(s, Number(b.dataset.predict));
    }
    if (b.hasAttribute("data-read-back")) history.back();
    if (b.hasAttribute("data-read-retry")) {
      loadError = null;
      main.innerHTML = page(location.hash.split("/")[1] || null);
    }
    if (b.hasAttribute("data-frame")) {
      const box = b.closest("[data-demo]"),
        i = Number(b.dataset.frame);
      if (s && s.id === box.dataset.demo) s.demoFrame = i;
      box.outerHTML = demoFrame(box.dataset.demo, i);
      if (s) updateCanvasContext(s);
      const active =
        main.querySelector(".reader-demo button:not(:disabled):last-child") ||
        main.querySelector(".reader-demo button:not(:disabled)");
      active?.focus({ preventScroll: true });
    }
  });
  window.addEventListener("hashchange", () => {
    if (!activeId()) active = null;
  });
  return { page, aliases: id => aliases[id] || [] };
};
