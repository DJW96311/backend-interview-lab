(async function () {
  const box = document.getElementById("reading-controls");
  if (!box) return;
  const id = location.pathname.split("/").pop(),
    url = "/api/reading/" + encodeURIComponent(id);
  function element(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }
  try {
    const response = await fetch(url);
    if (!response.ok) throw Error("读取书签失败");
    const { document: doc, bookmark } = await response.json();
    const card = document.createElement("section");
    card.style.cssText =
      "margin:18px 0;padding:14px 18px;border:1px solid #cad9c7;border-radius:12px;background:#f3f7f0;color:#264735";
    card.append(element("strong", "通读书签"));
    const controls = document.createElement("div");
    controls.style.cssText =
      "display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:8px 0";
    const select = document.createElement("select");
    select.setAttribute("aria-label", "选择书签小节");
    select.style.maxWidth = "100%";
    select.add(new Option("文档开头", "0"));
    doc.headings.forEach((h, i) => select.add(new Option(h, String(i + 1))));
    const hash = /^#s(\d+)$/.exec(location.hash);
    select.value = String(hash ? Number(hash[1]) : bookmark?.section || 0);
    const jump = element("button", "跳到小节");
    jump.type = "button";
    jump.onclick = () => {
      if (select.value === "0") {
        window.scrollTo(0, 0);
      } else {
        location.hash = "s" + select.value;
      }
    };
    const save = element("button", "保存阅读位置"),
      done = element("button", "标为读完");
    save.type = done.type = "button";
    controls.append(select, jump, save, done);
    const note = element("p", "");
    note.setAttribute("role", "status");
    card.append(controls, note);
    const floatSave = element("button", "保存当前小节");
    floatSave.type = "button";
    floatSave.style.cssText =
      "position:fixed;bottom:14px;right:16px;z-index:10;background:#234b37;color:white;border:1px solid #6e8e73;padding:9px 14px;border-radius:8px;cursor:pointer";
    function show(complete, section) {
      const label = section ? doc.headings[section - 1] : "文档开头";
      note.textContent = complete ? "已读完 · " + label : "已存书签 · " + label;
      done.textContent = complete ? "改为阅读中" : "标为读完";
      done.dataset.complete = complete ? "1" : "0";
    }
    async function submit(section, complete) {
      try {
        save.disabled = done.disabled = floatSave.disabled = true;
        const r = await fetch(url, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ section, complete }),
        });
        if (!r.ok) throw Error("保存失败，请重试");
        show(complete, section);
        floatSave.textContent =
          "已保存 · " + (section ? "第 " + section + " 节" : "文档开头");
      } catch (e) {
        note.textContent = e.message;
        floatSave.textContent = "保存失败，点击重试";
      } finally {
        save.disabled = done.disabled = floatSave.disabled = false;
      }
    }
    save.onclick = () => submit(Number(select.value), false);
    done.onclick = () =>
      submit(Number(select.value), done.dataset.complete !== "1");
    floatSave.onclick = () => {
      let n = 0;
      for (let i = 1; i <= doc.headings.length; i++) {
        const heading = document.getElementById("s" + i);
        if (!heading) continue;
        if (heading.getBoundingClientRect().top > 100) break;
        n = i;
      }
      select.value = String(n);
      submit(n, false);
    };
    if (bookmark) show(Boolean(bookmark.complete), bookmark.section);
    else
      note.textContent = "读到某一节后可以点右下角保存，下次从原文通读继续。";
    if (doc.lessons.length) {
      const details = document.createElement("details");
      details.append(
        element("summary", "关联课堂（" + doc.lessons.length + "）"),
      );
      const group = document.createElement("div");
      group.style.cssText = "display:flex;gap:8px;flex-wrap:wrap";
      doc.lessons.forEach((l) => {
        const a = element("a", l.title + " ↗");
        a.href = "/#learn/" + encodeURIComponent(l.id);
        group.append(a);
      });
      details.append(group);
      card.append(details);
    }
    const tutorial = document.createElement("div"),
      explain = element("button", "用中文讲解所选小节"),
      result = element("div", "");
    explain.type = "button";
    result.setAttribute("aria-live", "polite");
    tutorial.append(
      element(
        "p",
        "首次讲解会把所选公开原文节选发送给已配置的 DeepSeek。讲解保存在本机，同一版本和小节可重复查看。",
      ),
      explain,
      result,
    );
    let generation = 0;
    select.addEventListener("change", () => {
      generation++;
      result.replaceChildren();
      explain.disabled = false;
    });
    explain.onclick = async () => {
      const seq = ++generation;
      const section = Number(select.value),
        label = section ? doc.headings[section - 1] : doc.title;
      explain.disabled = true;
      result.textContent = "正在查找本机讲解或请求 DeepSeek…";
      try {
        const res = await fetch(url + "/explain/" + section, {
            method: "POST",
          }),
          data = await res.json();
        if (!res.ok) throw Error(data.detail || "读取讲解失败");
        if (generation !== seq) return;
        result.replaceChildren(
          element("h3", label),
          element(
            "small",
            (data.cached ? "已保存的讲解" : "DeepSeek 讲解") +
              " · " +
              (data.truncated
                ? "取本节开头 " + data.excerpt_chars + " 字符"
                : "使用所选原文范围"),
          ),
        );
        for (const [k, name] of [
          ["concept", "基本概念"],
          ["strategy", "实现策略"],
          ["handling", "常见处理"],
          ["check", "自己想一想"],
        ]) {
          result.append(element("strong", name), element("p", data.guide[k]));
        }
        const answer = element("details", "");
        answer.append(
          element("summary", "查看参考答案"),
          element("p", data.guide.answer),
        );
        result.append(answer);
      } catch (e) {
        if (seq === generation) result.textContent = e.message;
      } finally {
        if (seq === generation) explain.disabled = false;
      }
    };
    card.append(tutorial);
    box.append(card);
    document.body.append(floatSave);
    // The new bookmark card may push an already-targeted heading down the page.
    if (hash) document.getElementById("s" + hash[1])?.scrollIntoView();
  } catch (e) {
    box.textContent = e.message;
  }
})();
