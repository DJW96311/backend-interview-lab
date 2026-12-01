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
  function card(record) {
    const el=document.createElement("article");
    const heading=node("h3",record.title);
    const list=document.createElement("ol");
    for(const line of record.lines) list.append(node("li",line));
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
    controls.append(original,forget);el.append(node("small",record.day),heading,list,controls);return el;
  }
  async function refresh() {
    const state=await api("?offset="+offset);
    $("choice").value=state.preference.origin==="inferred"?"auto":state.preference.value;
    const reason=$("reason");reason.replaceChildren(node("strong",state.preference.label+"。"),document.createTextNode(state.preference.reason));
    state.preference.evidence.forEach((url,i)=>reason.append(link("查看依据 "+(i+1),url)));
    const list=$("timeline");list.replaceChildren();
    if(chosen) {
      try {list.append(card(await api("/episode/"+encodeURIComponent(chosen))));}
      catch(err) {list.append(node("p",err.message));}
      $("pagination").replaceChildren(link("查看所有经历","/memory"));
    } else {
      if(!state.episodes.length) list.append(node("p","这里还没有学习经历。进入课程猜一次、主动打开提示或写下回答，就会看到记录。"));
      for(const episode of state.episodes) list.append(card(episode));
      const pages=$("pagination");pages.replaceChildren();
      if(offset>0) pages.append(link("上一页","/memory?offset="+Math.max(0,offset-15)));
      if(offset+15<state.total) pages.append(link("下一页","/memory?offset="+(offset+15)));
    }
    const k=state.index.knowledge, r=state.index.ragflow;
    $("index-status").textContent="本机可检索 "+k.lessons+" 课、"+k.archives+" 份归档，共 "+k.chunks+" 个教材片段。"+
      (r.configured?"RAGFlow 已确认教材 "+k.synced+" 份、学习经历 "+state.index.memory.synced+" 段。待同步 "+(k.pending+state.index.memory.pending)+" 份，解析失败 "+(k.failed+state.index.memory.failed)+" 份，远端删除待确认 "+(k.pending_removal+state.index.memory.pending_removal)+" 份。"+(r.error?"最近一次同步遇到错误："+r.error+"。":""):"RAGFlow 尚未连接，当前使用本机全文检索。");
  }
  $("preference").onsubmit=async e=>{
    e.preventDefault();const btn=e.currentTarget.querySelector("button");btn.disabled=true;
    try {await api("/preference","PUT",{value:$("choice").value});await refresh();show("已保存。下次进入尚未读过的课堂时生效。");}
    catch(err){show(err.message);}finally{btn.disabled=false;}
  };
  refresh().catch(err=>show(err.message));
})();
