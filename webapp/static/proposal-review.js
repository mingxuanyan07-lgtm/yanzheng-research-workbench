"use strict";
(() => {
  const byId = id => document.getElementById(id);
  const projectId = new URLSearchParams(location.search).get("project");
  const base = "/api/projects/" + encodeURIComponent(projectId || "") + "/ai-review";
  const message = text => { byId("notice").textContent = text; };
  const create = (tag, text) => {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  };
  const verdict = {adopt:"采用", narrow:"收窄", stop:"停止", insufficient:"待补证"};
  const evidence = {traceable:"可追溯", partial:"部分可追溯", missing:"缺少依据"};
  let busy = false;
  async function api(suffix, body) {
    const options = body === undefined ? {} : {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)};
    const response = await fetch(base + suffix, options);
    const data = await response.json();
    if (!response.ok) throw Error(typeof data.detail === "string" ? data.detail : "文件内容未通过结构校验。");
    return data;
  }
  async function refresh(feedback) {
    const state = await api("");
    byId("exchange").hidden = !state.packet_sha256;
    byId("packet").href = base + "/packet";
    byId("online").hidden = !state.direct_model;
    byId("online-scope").textContent = state.direct_model ? "在线模式会把相同材料发送给已配置的 OpenAI 模型 " + state.direct_model + "。" : "";
    const cards = [...state.records].reverse().map(record => {
      const value = record.result;
      const card = create("article","");
      const origin = record.origin === "openai_responses" ? "在线服务 · " + record.provider_facts.model : "外部审阅文件 · 导入";
      card.append(create("h3", verdict[value.judgment] + " · " + (state.packet_sha256 === value.packet_sha256 ? "对应当前材料" : "对应历史材料")),
        create("p",origin + (record.backup_restore ? " · 来自备份快照" : "") + " · " + new Date(record.at).toLocaleString("zh-CN")), create("h4","证据 · " + evidence[value.evidence]),
        create("p",value.evidence_reason), create("h4","研究判断"), create("p",value.judgment_reason), create("h4","下一步"), create("p",value.next_step));
      if (record.cited_notes.length) {
        const refs = create("details","");
        refs.append(create("summary","所引笔记（" + record.cited_notes.length + "）"));
        for (const n of record.cited_notes) refs.append(create("p", n.source + " · " + n.locator),create("blockquote",n.excerpt));
        card.append(refs);
      }
      return card;
    });
    byId("records").replaceChildren(...(cards.length ? cards : [create("p","本项目尚未保存独立审阅意见。")]));
    message(feedback || state.unavailable_reason || "");
  }
  async function submit(suffix, read) {
    if (busy) return;
    busy = true;
    byId("review-file").disabled = byId("run-review").disabled = true;
    try {
      message(suffix === "/run" ? "正在等待模型完成审阅…" : "正在核对材料指纹和引用…");
      await api(suffix, await read());
      await refresh("已保存本次审阅。");
    } catch (e) { message(e.message); }
    finally {
      busy = false;
      byId("review-file").value = "";
      byId("review-file").disabled = byId("run-review").disabled = false;
    }
  }
  byId("review-file").addEventListener("change", () => {
    const f = byId("review-file").files[0];
    if (f) submit("/import", async () => {
      if (f.size > 96 * 1024) throw Error("审阅 JSON 文件超过 96 KiB。");
      try { return JSON.parse(await f.text()); } catch { throw Error("无法读取 JSON，请导入 Codex 返回的纯 JSON 文件。"); }
    });
  });
  byId("run-review").addEventListener("click", () => submit("/run", () => ({})));
  if (projectId) refresh().catch(e => message(e.message));
  else message("请从工作台的项目实证评估中打开审阅。");
})();
