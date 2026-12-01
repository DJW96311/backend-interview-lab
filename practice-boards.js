(() => {
  const main = document.querySelector("#board"),
    notice = document.querySelector("#announce");
  const lesson = location.pathname.split("/")[2],
    path = "/api/boards" + (lesson ? "/" + encodeURIComponent(lesson) : "");
  let board,
    placed,
    result,
    pending = false,
    eventId,
    error = "";
  const esc = (v) =>
    String(v).replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
  const keys = () => Object.keys(board.cards);
  async function request(options) {
    const r = await fetch(path, options);
    if (!r.ok) {
      const data = await r.json().catch(() => ({}));
      throw Error(
        typeof data.detail === "string"
          ? data.detail
          : "练习暂时无法载入，请重试。",
      );
    }
    return r.json();
  }
  const action = (act, label, key = "", bin = "", disabled = false) =>
    '<button type="button" data-act="' +
    act +
    '" data-key="' +
    esc(key) +
    '" data-bin="' +
    bin +
    '"' +
    (disabled || pending ? " disabled" : "") +
    ">" +
    esc(label) +
    "</button>";
  function item(key, controls, rank) {
    const flagged = result?.marked.includes(key);
    return (
      '<li class="piece' +
      (flagged ? " flag" : "") +
      '">' +
      (rank ? '<b class="index">' + rank + "</b>" : "") +
      "<strong>" +
      esc(board.cards[key]) +
      (flagged ? " · 待检查" : "") +
      '</strong><span class="card-actions">' +
      controls +
      "</span></li>"
    );
  }
  function start() {
    placed = board.bins ? keys().map(() => "") : [];
    result = null;
    error = "";
    eventId = crypto.randomUUID();
  }
  function display(focus) {
    const ids = keys(),
      isGroup = Boolean(board.bins);
    const left = ids.filter((key, i) =>
      isGroup ? placed[i] === "" : !placed.includes(key),
    );
    const done = ids.length - left.length;
    const tray = left
      .map((key) =>
        item(
          key,
          isGroup
            ? board.bins.map((name, i) => action("put", name, key, i)).join("")
            : action("put", "放入队列", key),
        ),
      )
      .join("");
    const feedback = result
      ? '<section class="result' +
        (result.correct ? " good" : "") +
        '" tabindex="-1"><h2>' +
        (result.correct ? "安排成立" : "再检查标出的卡片") +
        "</h2><p>" +
        esc(result.feedback) +
        '</p><a href="/replay">查看练习复盘 →</a></section>'
      : "";
    const empty = (msg) => '<li class="slot">' + msg + "</li>";
    const rows = isGroup
      ? '<div class="groups">' +
        board.bins
          .map((name, i) => {
            const entries = ids.filter((key, k) => placed[k] === String(i));
            return (
              '<section class="bucket"><h3>' +
              esc(name) +
              '</h3><ul class="pile">' +
              (entries
                .map((k) => item(k, action("remove", "移回", k)))
                .join("") || empty("还没有卡片")) +
              "</ul></section>"
            );
          })
          .join("") +
        "</div>"
      : '<ol class="pile sequence">' +
        (placed
          .map((key, i) =>
            item(
              key,
              action("up", "上移", key, "", i === 0) +
                action("down", "下移", key, "", i === placed.length - 1) +
                action("remove", "移回", key),
              i + 1,
            ),
          )
          .join("") || empty("从左侧选择第一个步骤")) +
        "</ol>";
    main.innerHTML =
      '<div class="intro"><a class="crumb" href="/#learn/' +
      encodeURIComponent(lesson) +
      '">← ' +
      esc(board.lesson_title) +
      "</a><h1>" +
      esc(board.title) +
      "</h1><p>" +
      esc(board.scene) +
      '</p></div><div class="board-grid"><section class="lane"><div class="lane-head"><h2>待放卡片</h2><span class="count">' +
      left.length +
      ' 张</span></div><ul class="pile ' +
      (isGroup ? "class-tray" : "") +
      '">' +
      (tray || empty("所有卡片均已放好")) +
      "</ul>" +
      feedback +
      '</section><section class="lane work"><div class="lane-head"><h2>' +
      (isGroup ? "我的分类" : "我的步骤") +
      '</h2><span class="count">' +
      done +
      " / " +
      ids.length +
      " 张</span></div>" +
      rows +
      '</section></div><div class="bar"><button class="primary" data-act="check"' +
      (left.length || pending || result ? " disabled" : "") +
      ">" +
      (pending ? "正在核对…" : "核对我的安排") +
      '</button><button data-act="reset"' +
      (pending ? " disabled" : "") +
      '>重新摆放</button><a href="/boards">换一道练习</a></div>' +
      (error ? '<p role="alert">' + esc(error) + "</p>" : "");
    if (focus)
      (
        main.querySelector(focus) ||
        main.querySelector('[data-act="check"]:enabled') ||
        main.querySelector('[data-act="put"], [data-act="remove"]')
      )?.focus({ preventScroll: true });
  }
  main.addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-act]");
    if (!btn || pending) return;
    const { act, key, bin } = btn.dataset;
    if (act === "check") {
      pending = true;
      error = "";
      display();
      try {
        result = await request({
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            event_id: eventId,
            board_id: board.board_id,
            placement: placed,
          }),
        });
      } catch (err) {
        error = err.message;
      }
      pending = false;
      display(result ? ".result" : '[data-act="check"]');
      notice.textContent = result?.feedback || error;
      return;
    }
    if (act === "reset") start();
    else {
      const i = placed.indexOf(key);
      if (act === "put") {
        if (board.bins) placed[keys().indexOf(key)] = bin;
        else placed.push(key);
      }
      if (act === "remove") {
        if (board.bins) placed[keys().indexOf(key)] = "";
        else placed.splice(i, 1);
      }
      if (act === "up" || act === "down") {
        const j = i + (act === "up" ? -1 : 1);
        [placed[i], placed[j]] = [placed[j], placed[i]];
      }
      error = "";
      result = null;
      eventId = crypto.randomUUID();
    }
    display(
      act === "put" || act === "reset"
        ? '[data-act="put"]'
        : '[data-key="' + CSS.escape(key) + '"]:enabled',
    );
    notice.textContent =
      act === "reset"
        ? "已清空，可以再练一次。"
        : board.cards[key] + " 的位置已更新。";
  });
  request()
    .then((data) => {
      if (lesson) {
        board = data;
        start();
        const url = new URL(location.href);
        if (url.searchParams.get("retry") === "1") {
          url.searchParams.delete("retry");
          history.replaceState(history.state, "", url);
        } else if (data.latest) {
          result = data.latest;
          placed = [...result.placement];
        }
        display();
      } else {
        main.innerHTML =
          '<div class="intro"><a class="crumb" href="/workshop">← 实战工坊</a><h1>操作卡练习</h1><p>给条件分类，或把步骤排成一条能执行的流程。核对后可以直接调整卡片。</p></div><div class="board-list">' +
          data
            .map(
              (b) =>
                '<a class="board-tile" href="/boards/' +
                encodeURIComponent(b.lesson_id) +
                '"><small>' +
                esc(b.kind) +
                " · " +
                b.count +
                " 张卡</small><h2>" +
                esc(b.title) +
                "</h2><span>" +
                esc(b.lesson_title) +
                " →</span></a>",
            )
            .join("") +
          "</div>";
      }
    })
    .catch((e) => {
      main.innerHTML =
        '<p role="alert">' + esc(e.message) + '</p><a href="">重新加载</a>';
    })
    .finally(() => main.setAttribute("aria-busy", "false"));
})();
