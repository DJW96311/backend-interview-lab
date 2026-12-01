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
      title: "两张标签，一个列表",
      states: [
        [
          "a = [1]",
          "a → 列表 A",
          "尚未绑定 b",
          "列表 A　[1]",
          "创建列表对象 A，把名字 a 贴在它上面。",
        ],
        [
          "b = a",
          "a → 列表 A",
          "b → 列表 A",
          "列表 A　[1]",
          "赋值只建立另一个名字与 A 的联系。这时 a is b 为 True。",
        ],
        [
          "b.append(2)",
          "a → 列表 A",
          "b → 列表 A",
          "列表 A　[1, 2]",
          "就地修改 A。从 a 或 b 读取都得到 [1, 2]。",
        ],
        [
          "b = [9]",
          "a → 列表 A",
          "b → 新列表 B",
          "A　[1, 2]　/　B　[9]",
          "给 b 重新绑定新列表。原来的 A 仍由 a 指向。",
        ],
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
    return (
      '<section class="reader-demo" data-demo="' +
      id +
      '"><h3>' +
      safe(demo.title) +
      '</h3><div class="frame-counter">第 ' +
      (index + 1) +
      " / " +
      demo.states.length +
      ' 帧</div><div aria-live="polite"><code>' +
      safe(op) +
      '</code><div class="frame-refs"><span>' +
      safe(left) +
      "</span><span>" +
      safe(right) +
      '</span></div><div class="frame-result">' +
      safe(result) +
      "</div><p>" +
      safe(why) +
      '</p></div><div class="btn-row"><button class="btn outline" data-frame="' +
      (index - 1) +
      '" ' +
      (!index ? "disabled" : "") +
      '>上一步</button><button class="btn primary" data-frame="' +
      (index + 1) +
      '" ' +
      (index === demo.states.length - 1 ? "disabled" : "") +
      ">下一步</button></div></section>"
    );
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
  function diagramView(t) {
    const kind = t.diagram?.kind || t.visual_kind || "flow";
    const nodes = t.diagram?.nodes || t.visual.map((label) => [label, ""]);
    return (
      '<figure class="concept-figure"><figcaption>' +
      safe(t.diagram?.caption || "从图中找出本课的关键环节") +
      '</figcaption><ol class="node-diagram ' +
      safe(kind) +
      '">' +
      nodes
        .map(
          ([name, detail], i) =>
            '<li><span class="node-number">' +
            (i + 1) +
            "</span><strong>" +
            safe(name) +
            "</strong>" +
            (detail ? "<span>" + safe(detail) + "</span>" : "") +
            "</li>",
        )
        .join("") +
      "</ol></figure>"
    );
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
  function lessonFrames(t) {
    const first = [["从题目里找线索", t.pedagogy.hint]];
    if (t.intro) first.push(["换到一个后端例子", t.intro]);
    return [...first, ...workedSteps(t)];
  }
  function walkthrough(id, t, text, s) {
    const steps = lessonFrames(t);
    const index = Math.min(s.frame, steps.length - 1);
    const [name, detail] = steps[index];
    return (
      '<p class="study-step-label">推演 ' +
      (index + 1) +
      " / " +
      steps.length +
      "</p>" +
      '<h3 tabindex="-1" data-study-focus>' +
      safe(name) +
      "</h3>" +
      (index === 0
        ? '<p class="study-scene">' + text(t.pedagogy.scene) + "</p>"
        : "") +
      "<p>" +
      text(detail) +
      "</p>" +
      (index > 0 || s.record.teacher_preference?.value === "diagram" ? diagramView(t) : "") +
      '<div class="btn-row">' +
      (index
        ? '<button type="button" class="btn outline" data-walk="' +
          (index - 1) +
          '">上一步推演</button>'
        : "") +
      (index + 1 < steps.length
        ? '<button type="button" class="btn primary" data-walk="' +
          (index + 1) +
          '">看下一步</button>'
        : stepButton(2, "试着预测", true)) +
      "</div>" +
      (labFigure(id)
        ? '<details class="guide"><summary>展开实例图解</summary>' +
          labFigure(id) +
          "</details>"
        : "") +
      (t.example
        ? '<details class="guide" id="read-example"><summary>再看一个完整例子</summary><pre tabindex="0"><code>' +
          safe(t.example) +
          "</code></pre><p>" +
          text(t.explain) +
          "</p>" +
          demoFrame(id) +
          "</details>"
        : "")
    );
  }
  function checkpoint(t, s, text) {
    const q = t.pedagogy;
    const last = s.record.checkpoint?.superseded ? null : s.record.checkpoint;
    const done = last?.correct && !s.retry;
    const wrong = last && !last.correct && !s.retry;
    const answered = done || wrong;
    return (
      '<p class="study-scene">' +
      text(q.scene) +
      "</p><h3>" +
      safe(q.prompt) +
      "</h3>" +
      '<div class="study-choices" role="group" aria-label="预测选项">' +
      q.options
        .map(
          (label, i) =>
            '<button type="button" class="study-choice" data-predict="' +
            i +
            '"' +
            (done || s.busy ? " disabled" : "") +
            (answered && last.choice === i
              ? ' aria-pressed="true"'
              : ' aria-pressed="false"') +
            ">" +
            safe(label) +
            (answered && last.choice === i
              ? '<span class="study-current-label" aria-hidden="true">已选</span>'
              : "") +
            "</button>",
        )
        .join("") +
      "</div>" +
      (done
        ? '<div class="study-feedback" role="status" tabindex="-1" data-study-focus><strong>预测正确</strong><p>' +
          text(q.why || t.answer) +
          '</p></div><div class="btn-row">' +
          stepButton(3, "换个场景，试着讲给别人", true) +
          '<button class="btn outline" type="button" data-predict-again>重新预测</button></div>'
        : (wrong || s.record.mode === "remedial" || s.hint || s.record.teacher_preference?.value === "hint"
            ? '<div class="study-feedback" role="status" tabindex="-1" data-study-focus><strong>' +
              (wrong ? "再推一次" : "思考提示") +
              "</strong><p>" +
              text(q.hint) +
              "</p></div>"
            : '<button class="btn outline" type="button" data-predict-hint>给我一个提示</button>') +
          (wrong
            ? '<div class="btn-row">' + stepButton(1, "重看推演") + "</div>"
            : ""))
    );
  }
  function studyActivity(id, t, l, s, text) {
    const step = s.step,
      q = t.pedagogy;
    const context = [
      l.title + " · 问题情境",
      l.title + " · " + lessonFrames(t)[s.frame]?.[0],
      l.title + " · " + q.prompt,
      l.title + " · 迁移复述",
    ][step];
    let work;
    switch (step) {
      case 0:
        work =
          '<p class="study-scene">' +
          text(q.scene) +
          "</p><h3>" +
          safe(q.prompt) +
          "</h3>" +
          showTerms(l, t, text) +
          '<div class="btn-row">' +
          stepButton(1, "带我从头推演", true) +
          stepButton(2, "我想先猜一次") +
          "</div>";
        break;
      case 1:
        work = walkthrough(id, t, text, s) + showTerms(l, t, text);
        break;
      case 2:
        work = checkpoint(t, s, text);
        break;
      case 3:
        work =
          '<p class="study-scene">' +
          text(l.transfer) +
          "</p>" +
          "<p>先说说你会怎么做，再说出一个能检查结果的办法。</p>" +
          '<details class="guide"><summary>说完了，对照要点</summary><ul>' +
          (l.transfer_points || [])
            .map((p) => "<li>" + text(p) + "</li>")
            .join("") +
          "</ul></details>" +
          '<div class="btn-row">' +
          button(
            "写下我的回答并安排复习",
            lessonHref(id, "transfer"),
            "checklist",
            "primary",
          ) +
          stepButton(1, "回看推演") +
          "</div>";
        break;
    }
    return (
      '<p class="study-mode"><strong>' +
      safe(modeNames[s.record.mode] || "分步学习") +
      "</strong> · " +
      safe(s.record.reason) +
      (s.record.teacher_preference?.value && s.record.teacher_preference.value !== "auto" ? " " + safe(s.record.teacher_preference.reason) : "") +
      ' <a class="link" href="/memory">查看或纠正老师的记忆</a>' +
      "</p>" +
      '<nav class="study-stage-nav btn-row" aria-label="课堂步骤">' +
      stages
        .map(
          (name, i) =>
            '<button class="btn outline" type="button" data-stage="' +
            i +
            '"' +
            (i === step ? ' aria-current="step"' : "") +
            '><span class="stage-count">' +
            (i + 1) +
            "</span>" +
            name +
            (i === step ? '<span class="study-current-label" aria-hidden="true">当前</span>' : "") +
            "</button>",
        )
        .join("") +
      "</nav>" +
      '<section id="study-current" class="study-step" data-tutor-context="' +
      safe(context) +
      '" data-tutor-mode="' +
      safe(s.record.mode) +
      '">' +
      '<h2 tabindex="-1" data-study-heading>' +
      safe(stages[step]) +
      "</h2>" +
      work +
      '<button class="btn outline" type="button" data-open-tutor>就这一步问助教</button></section>' +
      (s.problem
        ? '<p class="error" role="alert">' + safe(s.problem) + "</p>"
        : "")
    );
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
      diagramView(t) +
      labFigure(l.id) +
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
      related
        .map(
          ([other, why]) =>
            '<a class="related-entry" href="' +
            learningHref(other) +
            '"><strong>' +
            safe(info(other).l.title) +
            " ↗</strong><span>" +
            safe(why) +
            "</span></a>",
        )
        .join("") +
      (add.length
        ? '<div class="btn-row">' +
          add
            .map((other) =>
              button(info(other).l.title, learningHref(other), "book"),
            )
            .join("") +
          "</div>"
        : "") +
      '<a href="#concepts">查找其他术语</a></details><details class="guide reader-sources"><summary>本课参考原文</summary>' +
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
        button("本课练习", lessonHref(id), "checklist"),
      ) +
      '<div class="reading-grid"><article class="reader-paper"><div id="study-unit" data-lesson="' +
      safe(id) +
      '">' +
      unit +
      "</div>" +
      supplementary(l, t, text, related) +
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
    restoreReading(s);
    if (focus)
      (
        unit.querySelector(focus) || unit.querySelector("[data-study-heading]")
      )?.focus({ preventScroll: true });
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
      retry: false,
      problem: "",
      pendingChoice: null,
    };
    const saved = history.state?.lessonReading;
    if (saved?.id === id && Array.isArray(saved.open)) {
      s.restore = saved;
      s.frame = saved.frame;
    }
    active = s;
    api("/api/learning/" + encodeURIComponent(id))
      .then((data) => {
        s.record = data;
        s.step = suggestedStage(data);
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
      s.step = step;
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
      s.pendingChoice?.choice === choice
        ? s.pendingChoice
        : { choice, event_id: crypto.randomUUID(), assisted: Boolean(s.walked || s.hint || s.record.mode === "remedial" || s.record.teacher_preference?.value === "hint" || (!s.record.checkpoint?.superseded && s.record.checkpoint?.had_error)) };
    s.pendingChoice = event;
    refreshUnit(s);
    try {
      s.record = await api(
        "/api/learning/" + encodeURIComponent(s.id) + "/checkpoint",
        "POST",
        event,
      );
      s.step = 2;
      s.retry = false;
      s.hint = false;
      s.pendingChoice = null;
      window.dispatchEvent(new Event("studio:learning-changed"));
    } catch (err) {
      s.problem = err.message;
    } finally {
      s.busy = false;
      refreshUnit(s, "[data-study-focus]");
    }
  }
  const journey = [
    [
      "浏览器收集答案",
      "你输入的中文先留在浏览器。点击提交，前端把课程编号、答案和本次请求编号装进一条 JSON 消息。JSON 可以看作标明字段名的一张记录单。",
      "m01-02",
      "字典如何保存键和值",
    ],
    [
      "HTTP 传递请求",
      "浏览器把这条消息作为 POST /api/attempts 的请求体，发给本机正在监听的服务。端口 " + (location.port || "80") + " 帮操作系统找到正确的进程。",
      "m05-01",
      "一次请求怎样找到服务",
    ],
    [
      "FastAPI 检查输入",
      "路由根据请求方法和路径找到处理函数。服务先检查输入，再按课程编号取出题目。开启 AI 评阅时，这里还要等模型返回评分和反馈。",
      "m06-01",
      "请求如何进入 Python 函数",
    ],
    [
      "数据库保存结果",
      "处理函数把作答和得分写入 SQLite，并用本次请求编号防止重复保存。事务提交成功，稍后重新打开页面才能查回这条记录。",
      "m07-04",
      "为什么一组写入要一起提交",
    ],
    [
      "浏览器显示新计划",
      "后端先返回作答结果。前端再读取学习状态，服务根据历史得分和时间预算计算复习日期。页面显示反馈和下次练习安排，一次学习就闭环了。",
      "m06-04",
      "超时后再提交会发生什么",
    ],
  ];
  let query = "";
  function conceptResults() {
    const needle = query.trim().toLowerCase();
    const rows = [];
    for (const { l, m } of lessons()) {
      const t = content[l.id];
      if (!t) continue;
      const words = t.terms || [[l.title, t.concept]];
      const matches = words.filter(([term, definition]) =>
        (term + " " + definition).toLowerCase().includes(needle),
      );
      if (
        needle &&
        !matches.length &&
        !(l.title + " " + m.title + " " + (aliases[l.id] || []).join(" "))
          .toLowerCase()
          .includes(needle)
      )
        continue;
      rows.push(
        '<a href="' +
          learningHref(l.id) +
          '" class="related-entry"><strong>' +
          safe(l.title) +
          " ↗</strong><span>" +
          safe(m.title) +
          " · " +
          safe(
            needle && matches.length
              ? matches.map((pair) => pair.join("：")).join("；")
              : words.map((pair) => pair[0]).join("、"),
          ) +
          "</span></a>",
      );
    }
    return (
      '<p class="help">' +
      (rows.length
        ? "找到 " + rows.length + " 节课"
        : "没有找到，可以换用中文或英文缩写搜索。") +
      "</p>" +
      rows.join("")
    );
  }
  function overview() {
    const map = journey
      .map(
        ([name, description, id, title], i) =>
          '<details class="journey-stop" ' +
          (!i ? "open" : "") +
          "><summary><span>" +
          String(i + 1).padStart(2, "0") +
          "</span>" +
          safe(name) +
          "</summary><p>" +
          safe(description) +
          '</p><a class="knowledge-link" href="' +
          learningHref(id) +
          '">' +
          safe(title) +
          " ↗</a></details>",
      )
      .join("");
    return (
      pageHead(
        "知识导览",
        "从你正在使用的学习台，看懂后端各部分如何配合。",
        button("从第一课开始", learningHref("m01-01"), "book"),
      ) +
      '<article class="reader-paper"><h2>点击「提交答案」以后，发生了什么？</h2><p>眼前的网页负责显示内容和接收操作。在背后运行的 Python 程序负责检查请求、处理业务、保存结果。沿着一条答案走完下面五站，再开始按课学习。</p><div class="journey-map">' +
      map +
      '</div><section><h2>按知识点找课</h2><label class="field">搜索术语、英文缩写或课程名<input id="reader-search" type="search" placeholder="例如：事务、GIL、连接池" value="' +
      safe(query) +
      '"></label><div id="concept-results">' +
      conceptResults() +
      "</div></section></article>"
    );
  }
  main.addEventListener("input", (e) => {
    if (e.target.id === "reader-search") {
      query = e.target.value;
      main.querySelector("#concept-results").innerHTML = conceptResults();
    }
  });
  function page(id) {
    if (id && active?.id !== id) loadProgress(id);
    if (!id) active = null;
    if (content) {
      if (active?.restore) requestAnimationFrame(() => restoreReading(active));
      return id === null ? overview() : reading(id);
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
          if (match || location.hash === "#concepts") {
            main.innerHTML = page(match ? decodeURIComponent(match[1]) : null);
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
          lessonReading: { id: s.id, frame: s.frame, step: s.step, open },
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
      if (b.hasAttribute("data-stage")) chooseStage(s, Number(b.dataset.stage));
      if (b.hasAttribute("data-walk")) {
        s.frame = Number(b.dataset.walk);
        refreshUnit(s, "[data-study-focus]");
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
        refreshUnit(s, "[data-predict]");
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
      box.outerHTML = demoFrame(box.dataset.demo, i);
      const active =
        main.querySelector(".reader-demo button:not(:disabled):last-child") ||
        main.querySelector(".reader-demo button:not(:disabled)");
      active?.focus({ preventScroll: true });
    }
  });
  window.addEventListener("hashchange", () => {
    if (!activeId()) active = null;
  });
  return { page };
};
