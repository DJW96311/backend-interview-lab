(() => {
  const $ = id => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  let offset = Math.max(0, Number(params.get("offset")) || 0);
  const chosen = params.get("episode");
  const node = (tag, text) => {const el=document.createElement(tag); el.textContent=text; return el;};
  function link(text,url) {const el=node("a",text); el.href=url;return el;}
  async function api(path, method="GET", body) {
    const response=await fetch("/api/teacher-memory"+path,{method,headers:body?{"Content-Type":"application/json"}:{},body:body?JSON.stringify(body):undefined});
    const result=await response.json();
    if (!response.ok) throw Error(result.detail || "读取失败，请重试。");
    return result;
  }
  const show = text => { $("feedback").textContent=text; };
  const action = (text, fn) => {const el=node("button",text);el.type="button";el.onclick=fn;return el;};
  function eventLabel(line) {
    if (line.startsWith("预测「")) return line.endsWith("判断正确。") ? "预测 · 判断正确" : line.endsWith("判断有误，系统给出线索。") ? "预测 · 收到纠错线索" : "预测";
    if (line.startsWith("主动打开线索")) return "查看线索";
    if (line.startsWith("看过本课分步推演")) return "查看分步推演";
    if (line.startsWith("操作卡「")) return "操作卡练习";
    if (line.startsWith("口述题「")) return "口述作答";
    if (line.startsWith("随课追问「")) return "向老师提问";
    return "学习记录";
  }
  function card(record) {
    const el=document.createElement("article");
    const isCurrent = record.key === chosen;
    if (isCurrent) el.className = "current";
    const date = node("small", (isCurrent ? "当前经历 · " : "") + record.day);
    date.className = "episode-date";
    const heading=node("h3",record.title);
    const list=document.createElement("ol");list.className="event-trail";
    list.setAttribute("aria-label","本段经历按发生顺序排列");
    record.lines.forEach((line, index) => {
      const item=document.createElement("li"), detail=document.createElement("details");
      detail.open = index === record.lines.length - 1;
      detail.append(node("summary",eventLabel(line)),node("p",line));
      item.append(detail);list.append(item);
    });
    const controls=document.createElement("div");controls.className="actions";
    const forget=action("忘记这段经历",() => {
      const note=node("span","停止把这段经历用于教学？");
      const cancel=action("取消",()=>{controls.replaceChildren(original,forget);forget.focus();});
      const yes=action("确认忘记",async()=>{
        yes.disabled=true;
        try {await api("/episode/"+encodeURIComponent(record.key),"DELETE");await refresh();show("已忘记这段经历。");document.getElementById("choice").focus();}
        catch(err){show(err.message);yes.disabled=false;}
      });
      controls.replaceChildren(note,cancel,yes);cancel.focus();
    });
    const original=link("回到这节课","/#learn/"+encodeURIComponent(record.lesson_id));
    controls.append(original,forget);el.append(date,heading,list,controls);return el;
  }
  async function refresh() {
    const state=await api("?offset="+offset);
    $("choice").value=state.preference.origin==="inferred"?"auto":state.preference.value;
    $("preference").querySelector("button").disabled=false;
    const reason=$("reason");reason.replaceChildren(node("strong",state.preference.label+"。"),document.createTextNode(state.preference.reason));
    state.preference.evidence.forEach((url,i)=>reason.append(link("查看依据 "+(i+1),url)));
    const list=$("timeline");list.replaceChildren();
    if(chosen) {
      try {list.append(card(await api("/episode/"+encodeURIComponent(chosen))));}
      catch(err) {list.append(node("p",err.message));}
      $("pagination").replaceChildren(link("查看所有经历","/memory"));
    } else {
      if(!state.episodes.length) {
        const empty=document.createElement("div");
        empty.className="empty-memory";
        empty.append(node("p","暂无学习经历。课内预测、查看线索和作答会记录在这里。"),link("去选一节课 →","/#path"));
        list.append(empty);
      }
      for(const episode of state.episodes) list.append(card(episode));
      const pages=$("pagination");pages.replaceChildren();
      if(offset>0) pages.append(link("上一页","/memory?offset="+Math.max(0,offset-15)));
      if(offset+15<state.total) pages.append(link("下一页","/memory?offset="+(offset+15)));
    }
    list.setAttribute("aria-busy","false");
    const k=state.index.knowledge, r=state.index.ragflow;
    const totals=$("totals");totals.replaceChildren();
    for (const [label,value,unit] of [["可检索课程",k.lessons,"课"],["本地归档",k.archives,"份"],["教材片段",k.chunks,"个"]]) {
      const row=document.createElement("div");
      row.append(node("dt",label),node("dd",value.toLocaleString("zh-CN")+" "+unit));totals.append(row);
    }
    const status=$("index-status");
    status.dataset.state=!r.configured ? "offline" : r.error || k.failed + state.index.memory.failed ? "warning" : r.checked ? "ready" : "pending";
    status.textContent=(r.configured?"RAGFlow 已确认教材 "+k.synced+" 份、学习经历 "+state.index.memory.synced+" 段。待同步 "+(k.pending+state.index.memory.pending)+" 份，解析失败 "+(k.failed+state.index.memory.failed)+" 份，远端删除待确认 "+(k.pending_removal+state.index.memory.pending_removal)+" 份。"+(r.error?"最近一次同步遇到错误："+r.error+"。":""):"RAGFlow 尚未连接，当前使用本机全文检索。");
  }
  $("preference").onsubmit=async e=>{
    e.preventDefault();const btn=e.currentTarget.querySelector("button");btn.disabled=true;
    try {await api("/preference","PUT",{value:$("choice").value});await refresh();show("已保存。下次进入尚未读过的课堂时生效。");}
    catch(err){show(err.message);}finally{btn.disabled=false;}
  };
  refresh().catch(err=>{ $("timeline").setAttribute("aria-busy","false"); $("timeline").textContent="学习经历暂时无法读取。"; $("index-status").textContent="索引状态暂时无法读取。"; $("reason").textContent="教学偏好暂时无法读取。"; show(err.message); });
})();
