(() => {
  const byId = id => document.getElementById(id);
  const labels = {all: "全部", retry: "还需再练", explain: "待解释", corrected: "后来改对", correct: "答对记录"};
  const formatter = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false
  });
  let items = [];
  let filter = "all";

  function node(tag, text, className) {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (className) el.className = className;
    return el;
  }

  function link(label, href) {
    const a = node("a", label, "replay-link");
    a.href = href;
    return a;
  }

  function time(stamp) {
    const el = node("time", formatter.format(new Date(stamp)));
    el.dateTime = stamp;
    return el;
  }

  function eventRow(record, isCheck) {
    const li = node("li");
    const extras = [];
    if (record.confidence === "unsure") extras.push("当时不确定");
    if (record.confidence === "sure") extras.push("当时有把握");
    if (record.assisted) extras.push("用过讲解或提示");
    li.append(time(record.at), node("strong", record.correct ? "答对" : "答错"));
    if (extras.length) li.append(node("small", " · " + extras.join("、")));
    if (isCheck) {
      li.append(node("p", "当时选了「" + record.choices[0] + "」"));
    } else {
      const placement = node("ol", undefined, "choices");
      record.choices.forEach(choice => placement.append(node("li", choice)));
      li.append(placement);
    }
    if (record.feedback) li.append(node("p", record.feedback, "feedback"));
    return li;
  }

  function outcomeChart(events) {
    const figure = node("figure", undefined, "outcome-chart");
    const recent = events.slice(-8);
    figure.append(node("figcaption", "最近 " + recent.length + " 次 · 从左到右　✓ 答对　× 答错"));
    const points = node("ol");
    for (const event of recent) {
      const point = node("li", event.correct ? "✓" : "×");
      point.className = event.correct ? "point-correct" : "point-wrong";
      point.setAttribute("aria-label", formatter.format(new Date(event.at)) + (event.correct ? " 答对" : " 答错"));
      points.append(point);
    }
    figure.append(points);
    return figure;
  }

  function card(item) {
    const isCheck = item.source === "check";
    const last = item.events.at(-1);
    const article = node("article", undefined, "replay-card");
    article.dataset.state = item.state;
    const header = node("header");
    header.append(node("span", labels[item.state], "replay-state"),
      node("span", isCheck ? "课堂预测" : "操作卡"), time(item.last_at));
    article.append(header, node("h2", item.title), node("p", item.prompt, "prompt"), outcomeChart(item.events));
    const lastWrong = item.events.filter(event => !event.correct).at(-1);
    let observation;
    if (item.state === "retry") {
      observation = isCheck ? "最近一次选了「" + last.choices[0] + "」。" : "最近一次的反馈：" + last.feedback;
    } else if (item.state === "corrected") {
      observation = isCheck
        ? "上次答错时选了「" + lastWrong.choices[0] + "」，后来选了「" + last.choices[0] + "」。"
        : "上次答错时的反馈：" + lastWrong.feedback + " 后来提交的操作卡已经答对。";
    } else if (item.state === "explain") {
      observation = last.confidence === "unsure" ? "选对时标了「不确定」，可以再试一次并说出理由。" : "借助讲解或提示后选对了，可以再自己试一次。";
    } else {
      observation = item.events.length === 1 ? "这 30 天内有一次答对记录。" : "这 30 天内的 " + item.events.length + " 次提交都答对了。";
    }
    article.append(node("p", observation, "observation"));
    const controls = node("div", undefined, "record-controls");
    const detail = node("details");
    detail.append(node("summary", "查看 " + item.events.length + " 次提交"));
    // Most learners only open a few histories. Build the full sequence on demand.
    detail.addEventListener("toggle", () => {
      if (!detail.open || detail.querySelector("ol")) return;
      const timeline = node("ol", undefined, "replay-events");
      item.events.forEach(record => timeline.append(eventRow(record, isCheck)));
      detail.append(timeline);
    });
    controls.append(detail);
    const actions = node("div", undefined, "replay-actions");
    if (item.memory_url) actions.append(link("查看当次学习记忆", item.memory_url));
    if (item.retry_url) actions.append(link(isCheck ? "重新预测 →" : "重做操作卡 →", item.retry_url));
    controls.append(actions);
    article.append(controls);
    return article;
  }

  function render() {
    const list = byId("list");
    const filters = byId("filter-options");
    list.replaceChildren();
    filters.replaceChildren();
    byId("filters").hidden = !items.length;
    if (!items.length) {
      const empty = node("div", undefined, "replay-empty");
      empty.append(node("h2", "这 30 天还没有可回看的练习"),
        node("p", "在课堂提交一次预测，或完成一组操作卡，就能回来查看当时的选择。"),
        link("去选一节课 →", "/#path"));
      list.append(empty);
      byId("message").textContent = "";
      return;
    }
    for (const [value, label] of Object.entries(labels)) {
      const count = value === "all" ? items.length : items.filter(item => item.state === value).length;
      const button = node("button");
      button.type = "button";
      button.dataset.filter = value;
      button.setAttribute("aria-pressed", String(value === filter));
      button.append(node("span", label), node("span", String(count), "result-count"));
      button.addEventListener("click", () => {
        filter = value;
        render();
        filters.querySelector('[aria-pressed="true"]').focus();
      });
      filters.append(button);
    }
    const shown = items.filter(item => filter === "all" || item.state === filter);
    byId("message").textContent = shown.length ? "共 " + shown.length + " 道练习" : "这个分类暂时没有练习。";
    shown.forEach(item => list.append(card(item)));
  }

  async function load() {
    byId("records").setAttribute("aria-busy", "true");
    byId("filters").hidden = true;
    byId("list").replaceChildren();
    byId("message").textContent = "正在读取练习记录…";
    try {
      const response = await fetch("/api/replay", {cache: "no-store"});
      if (!response.ok) throw Error();
      items = (await response.json()).items;
      render();
    } catch {
      const retry = node("button", "重新读取");
      retry.type = "button";
      retry.onclick = load;
      byId("message").textContent = "暂时无法读取练习记录。";
      byId("list").replaceChildren(retry);
    } finally {
      byId("records").setAttribute("aria-busy", "false");
    }
  }
  load();
  window.addEventListener("pageshow", event => { if (event.persisted) load(); });
})();
