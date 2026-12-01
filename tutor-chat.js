/* Per-lesson chat lives outside #main so a changed learning step keeps the thread. */
(() => {
  "use strict";
  const host = document.createElement("div");
  host.id = "lesson-tutor";
  host.innerHTML = `
    <button type="button" class="tutor-launch" aria-expanded="false" aria-controls="tutor-drawer" hidden>随课提问 <span aria-hidden="true">↗</span></button>
    <div class="tutor-scrim" aria-hidden="true" hidden></div>
    <aside id="tutor-drawer" aria-labelledby="tutor-heading" hidden>
      <header class="tutor-head"><h2 id="tutor-heading">随课提问</h2>
        <button type="button" class="tutor-close" aria-label="收起提问栏">关闭 ×</button></header>
      <p class="tutor-course"></p>
      <div class="tutor-history" tabindex="0" aria-label="本课对话"></div>
      <p class="tutor-status" role="status"></p>
      <form class="tutor-form">
        <p class="tutor-step"></p>
        <div class="tutor-suggestions"></div>
        <blockquote class="tutor-quote" hidden><span></span><button type="button" class="tutor-clear-quote">移除引用</button></blockquote>
        <label for="tutor-question">你的问题</label>
        <textarea id="tutor-question" maxlength="2000" rows="3" placeholder="哪一个词、哪一步还没弄懂？"></textarea>
        <div class="tutor-actions"><button type="button" class="tutor-add-quote" hidden>引用选中文字</button>
          <button type="button" class="tutor-stop" hidden>停止回答</button><button class="tutor-send" type="submit">发送提问</button></div>
        <details class="tutor-disclosure"><summary>提问会发送哪些内容？</summary><p>点击发送，会将本课材料、当前步骤、问题、选段、近期最多四轮本课对话，以及相关教材（最多三段）、教学偏好和相关跨课经历（最多两段）交给 DeepSeek。可在<a href="/memory">学习记忆</a>查看与纠正。</p></details>
      </form>
    </aside>`;
  document.body.append(host);
  const $ = (selector) => host.querySelector(selector);
  const launcher = $(".tutor-launch"),
    drawer = $("#tutor-drawer"),
    transcript = $(".tutor-history"),
    editor = $("#tutor-question"),
    status = $(".tutor-status");
  const navigationRail = matchMedia("(min-width: 721px)");
  function placeLauncher() {
    const slot = document.querySelector(navigationRail.matches ? ".side-bottom" : ".topbar");
    if (navigationRail.matches) slot.prepend(launcher);
    else slot.append(launcher);
  }
  navigationRail.addEventListener("change", placeLauncher);
  placeLauncher();
  const compact = matchMedia("(max-width: 1239px)");
  let lesson = "",
    title = "",
    turns = [],
    ready = false,
    stream = null;
  let chosen = "",
    selection = "",
    trigger = null,
    profileMode = "",
    loadVersion = 0,
    poll;
  function button(text, run) {
    const item = document.createElement("button");
    item.type = "button";
    item.textContent = text;
    item.addEventListener("click", run);
    return item;
  }
  function step(includeMaterial = false) {
    const candidates = [
      ...document.querySelectorAll("#main [data-tutor-context]"),
    ].filter((node) => node.getClientRects().length);
    const closest =
      candidates.find((node) => node.getBoundingClientRect().bottom > 56) ||
      candidates.at(-1);
    if (closest) {
      const heading = (closest.dataset.tutorContext || "").slice(0, 160);
      if (!includeMaterial) return heading;
      // Copy the visible lesson text without collecting drafts or form values.
      let material = "";
      for (const block of closest.querySelectorAll(
        "h3, h4, p, pre, li, dt, dd, figcaption, label, button",
      )) {
        if (
          !block.getClientRects().length ||
          block.closest("[data-open-tutor], [contenteditable=true]")
        )
          continue;
        if (
          block.querySelector(
            "textarea, input:not([type=radio]), [contenteditable=true]",
          )
        )
          continue;
        const text = (block.innerText || "").trim();
        if (text) material += text + "\n";
        if (material.length >= 900) break;
      }
      return [heading, material.trim().slice(0, 900)]
        .filter(Boolean)
        .join("\n");
    }
    return location.hash.startsWith("#lesson/") ? "本课作答" : "本课讲解";
  }
  function currentLesson() {
    const found = /^#(?:learn|lesson)\/([^/]+)/.exec(location.hash);
    try {
      return found ? decodeURIComponent(found[1]) : "";
    } catch {
      return "";
    }
  }
  function updateComposer() {
    const working = Boolean(stream);
    const activeElsewhere =
      turns.some((turn) => turn.status === "streaming") && !working;
    $(".tutor-send").disabled =
      !ready || working || activeElsewhere || !editor.value.trim();
    $(".tutor-stop").hidden = !working;
    $(".tutor-add-quote").hidden = !selection || chosen === selection;
    $(".tutor-quote").hidden = !chosen;
    $(".tutor-quote span").textContent = chosen;
    $(".tutor-step").textContent = "正在读 · " + step();
  }
  function suggestions() {
    const serverMode = document.querySelector("#main [data-tutor-mode]")
      ?.dataset.tutorMode;
    const mode = ["guided", "remedial", "challenge"].includes(serverMode)
      ? serverMode
      : profileMode;
    const prompts =
      mode === "challenge"
        ? ["换个条件考考我", "追问我的理由"]
        : mode === "remedial"
          ? ["带我只走第一步", "用两个具体值演示"]
          : ["用日常例子解释", "给我一点提示，让我先猜"];
    $(".tutor-suggestions").replaceChildren(
      ...prompts.map((text) =>
        button(text, () => {
          editor.value = text;
          editor.focus();
          updateComposer();
        }),
      ),
    );
  }
  function formatAnswer(element, text) {
    // Text nodes and <pre> are the only rendering surface for model output.
    element.replaceChildren();
    const blocks = text.split(/\x60{3}/);
    blocks.forEach((block, index) => {
      if (!block) return;
      if (index % 2) {
        const pre = document.createElement("pre");
        const code = document.createElement("code");
        code.textContent = block.replace(/^[\w+#.-]*\r?\n/, "").trimEnd();
        pre.append(code);
        element.append(pre);
      } else {
        element.append(document.createTextNode(block));
      }
    });
  }
  function paint() {
    transcript.replaceChildren();
    if (!turns.length && ready) {
      const empty = document.createElement("p");
      empty.className = "tutor-empty";
      empty.textContent =
        "从一个没听懂的词开始，也可以选中课文中的一句话来问。";
      transcript.append(empty);
    }
    for (const turn of turns) {
      const article = document.createElement("article");
      article.className = "tutor-turn";
      article.dataset.request = turn.request_id;
      const question = document.createElement("h3");
      question.textContent = turn.question;
      article.append(question);
      if (turn.excerpt) {
        const quote = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = "当时引用的课文";
        const text = document.createElement("blockquote");
        text.textContent = turn.excerpt;
        quote.append(summary, text);
        article.append(quote);
      }
      const answer = document.createElement("div");
      answer.className = "tutor-answer";
      formatAnswer(answer, turn.answer || "");
      article.append(answer);
      if (turn.evidence?.length) {
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = "查看本次带入的材料";
        details.append(summary);
        for (const item of turn.evidence) {
          if (!item.url?.startsWith("/") || item.url.startsWith("//")) continue;
          const line = document.createElement("p"), link = document.createElement("a");
          link.href = item.url;
          link.textContent = "[" + item.label + "] " + item.title;
          line.append(link);
          details.append(line);
        }
        article.append(details);
      }
      if (turn.status === "interrupted") {
        const note = document.createElement("p");
        note.className = "tutor-note";
        note.textContent = turn.note || "回答中断。";
        const retry = button("重新回答", () => {
          if (!stream) send(turn);
        });
        retry.disabled = Boolean(stream);
        article.append(note, retry);
      }
      transcript.append(article);
    }
  }
  async function loadHistory(scroll = true) {
    const key = lesson,
      version = ++loadVersion;
    clearTimeout(poll);
    if (!ready) status.textContent = "正在读取本课对话…";
    try {
      const response = await fetch(
        "/api/tutor-chat/" + encodeURIComponent(key),
      );
      if (!response.ok) throw Error("无法读取本课对话。");
      const data = await response.json();
      if (key !== lesson || version !== loadVersion || drawer.hidden || stream)
        return;
      title = data.title;
      $(".tutor-course").textContent = title;
      profileMode = data.mode || "";
      turns = data.turns;
      ready = true;
      status.textContent = "";
      paint();
      suggestions();
      updateComposer();
      if (scroll) transcript.scrollTop = transcript.scrollHeight;
      if (turns.some((turn) => turn.status === "streaming")) {
        status.textContent = "本课有一个问题正在回答，结束后会在这里显示。";
        poll = setTimeout(() => loadHistory(false), 1800);
      }
    } catch {
      if (key !== lesson || version !== loadVersion || drawer.hidden) return;
      status.replaceChildren(
        document.createTextNode("无法读取本课对话。"),
        button("重试", () => loadHistory()),
      );
    }
  }
  function panelLayout() {
    const modal = !drawer.hidden && compact.matches;
    const shell = document.querySelector(".shell");
    if (shell) shell.inert = modal;
    drawer.setAttribute("role", modal ? "dialog" : "complementary");
    if (modal) drawer.setAttribute("aria-modal", "true");
    else drawer.removeAttribute("aria-modal");
    $(".tutor-scrim").hidden = !modal;
  }
  function show(source = launcher) {
    if (!lesson) return;
    trigger = source;
    if (drawer.hidden) {
      drawer.hidden = false;
      launcher.hidden = true;
      launcher.setAttribute("aria-expanded", "true");
      document.body.classList.add("tutor-open");
      panelLayout();
      loadHistory();
    }
    updateComposer();
    editor.focus({ preventScroll: true });
  }
  function close(focus = true) {
    clearTimeout(poll);
    ++loadVersion;
    drawer.hidden = true;
    launcher.hidden = !lesson;
    launcher.setAttribute("aria-expanded", "false");
    document.body.classList.remove("tutor-open");
    panelLayout();
    if (focus && lesson)
      (trigger?.isConnected && !trigger.hidden ? trigger : launcher).focus({
        preventScroll: true,
      });
  }
  function syncRoute() {
    const next = currentLesson();
    if (next === lesson) {
      if (lesson) updateComposer();
      return;
    }
    stream?.abort();
    stream = null;
    clearTimeout(poll);
    ++loadVersion;
    lesson = next;
    title = chosen = selection = editor.value = profileMode = "";
    ready = false;
    turns = [];
    status.textContent = "";
    $(".tutor-course").textContent = "";
    transcript.replaceChildren();
    if (!lesson) close(false);
    else if (drawer.hidden) launcher.hidden = false;
    else {
      suggestions();
      updateComposer();
      loadHistory();
    }
  }
  function readSelection() {
    const range = window.getSelection();
    const main = document.getElementById("main");
    if (
      !main ||
      !range ||
      range.isCollapsed ||
      !main.contains(range.anchorNode) ||
      !main.contains(range.focusNode)
    )
      return;
    selection = range.toString().trim().slice(0, 1600);
    updateComposer();
  }
  async function send(retry) {
    if (stream || !ready) return;
    let turn = retry;
    if (!turn) {
      const question = editor.value.trim();
      if (!question) return;
      turn = {
        request_id: crypto.randomUUID(),
        question,
        step: step(true),
        excerpt: chosen,
        answer: "",
      };
      turns.push(turn);
      editor.value = chosen = selection = "";
    }
    const key = lesson,
      ctrl = new AbortController();
    stream = ctrl;
    clearTimeout(poll);
    ++loadVersion;
    turn.status = "streaming";
    turn.answer = "";
    turn.note = "";
    paint();
    updateComposer();
    transcript.scrollTop = transcript.scrollHeight;
    status.textContent = "正在等待 DeepSeek…";
    const bubble = [...transcript.querySelectorAll("article")]
      .find((node) => node.dataset.request === turn.request_id)
      .querySelector(".tutor-answer");
    let complete = false;
    const handle = (line) => {
      if (!line.trim()) return;
      const packet = JSON.parse(line);
      if (packet.type === "error") throw Error(packet.text || "回答中断。");
      if (packet.type === "evidence") turn.evidence = packet.sources;
      if (packet.type === "delta") {
        const follow =
          transcript.scrollHeight -
            transcript.scrollTop -
            transcript.clientHeight <
          80;
        turn.answer += packet.text;
        // Appending prevents rewriting previously arrived text token by token.
        bubble.append(document.createTextNode(packet.text));
        if (status.textContent !== "正在回答…")
          status.textContent = "正在回答…";
        if (follow) transcript.scrollTop = transcript.scrollHeight;
      } else if (packet.type === "done") complete = true;
    };
    try {
      const response = await fetch(
        "/api/tutor-chat/" + encodeURIComponent(key),
        {
          method: "POST",
          signal: ctrl.signal,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            request_id: turn.request_id,
            question: turn.question,
            step: turn.step,
            excerpt: turn.excerpt,
          }),
        },
      );
      if (!response.ok) {
        const problem = await response.json().catch(() => ({}));
        throw Error(
          typeof problem.detail === "string"
            ? problem.detail
            : "发送失败，请重试。",
        );
      }
      const reader = response.body.getReader(),
        decoder = new TextDecoder();
      let pending = "";
      while (true) {
        const packet = await reader.read();
        if (key !== lesson || ctrl !== stream) return;
        if (packet.done) break;
        pending += decoder.decode(packet.value, { stream: true });
        const lines = pending.split("\n");
        pending = lines.pop();
        for (const line of lines) handle(line);
      }
      handle(pending + decoder.decode());
      if (!complete) throw Error("连接已中断，可以重新回答。");
      turn.status = "complete";
      status.textContent = "回答已保存。";
    } catch (error) {
      if (key !== lesson || ctrl !== stream) return;
      turn.status = "interrupted";
      turn.note = ctrl.signal.aborted
        ? "已停止回答，可以重新回答。"
        : error.message;
      status.textContent = "";
    } finally {
      if (key === lesson && ctrl === stream) {
        stream = null;
        const nearEnd =
          transcript.scrollHeight -
            transcript.scrollTop -
            transcript.clientHeight <
          80;
        paint();
        updateComposer();
        if (nearEnd) transcript.scrollTop = transcript.scrollHeight;
      }
    }
  }
  launcher.onclick = () => show();
  $(".tutor-close").onclick = () => close();
  $(".tutor-scrim").onclick = () => close();
  $(".tutor-stop").onclick = () => stream?.abort();
  $(".tutor-form").onsubmit = (e) => {
    e.preventDefault();
    send();
  };
  editor.oninput = updateComposer;
  editor.onkeydown = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && !e.isComposing) {
      e.preventDefault();
      if (!$(".tutor-send").disabled) send();
    }
  };
  $(".tutor-add-quote").onclick = () => {
    chosen = selection;
    updateComposer();
    editor.focus();
  };
  $(".tutor-clear-quote").onclick = () => {
    chosen = "";
    updateComposer();
  };
  document.addEventListener("selectionchange", () => {
    if (lesson) readSelection();
  });
  document.addEventListener("click", (e) => {
    const target = e.target.closest("[data-open-tutor]");
    if (target) {
      show(target);
      if (target.dataset.tutorPrompt) {
        editor.value = target.dataset.tutorPrompt;
        updateComposer();
      }
    }
  });
  document.addEventListener("keydown", (e) => {
    if (drawer.hidden) return;
    if (e.key === "Escape") {
      e.preventDefault();
      close();
      return;
    }
    if (e.key !== "Tab" || !compact.matches) return;
    const items = [
      ...drawer.querySelectorAll(
        "a[href], button:not(:disabled), textarea, summary, [tabindex='0']",
      ),
    ].filter((el) => el.getClientRects().length && (el.checkVisibility?.() ?? true));
    const first = items[0],
      last = items.at(-1);
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last?.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first?.focus();
    }
  });
  document.addEventListener("click", () => {
    if (!drawer.hidden) queueMicrotask(updateComposer);
  });
  const main = document.getElementById("main");
  if (main)
    new MutationObserver(() => {
      if (drawer.hidden || !lesson) return;
      updateComposer();
      suggestions();
    }).observe(main, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["data-tutor-mode", "data-tutor-context", "hidden"],
    });
  compact.addEventListener("change", panelLayout);
  window.addEventListener("hashchange", syncRoute);
  window.addEventListener("pagehide", () => stream?.abort());
  syncRoute();
})();
