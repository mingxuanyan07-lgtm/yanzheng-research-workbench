"use strict";
(() => {
  const el = id => document.getElementById(id);
  const put = (id, value) => { el(id).textContent = value; };
  const make = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  let pending, current;
  const activeCase = () => new URLSearchParams(location.search).get("case") === "a" ? "a" : "b";
  const endpoint = which => "/api/showcase/cases/" + which;
  function renderPca() {
    const degrees = Number(el("angle").value);
    const cosine = Math.cos(degrees * Math.PI / 180);
    const energy = degrees === 90 ? 2 : 2 + 16 * cosine ** 2;
    const fraction = degrees === 90 ? "1/9" : degrees === 0 ? "全部" : (100 * energy / 18).toFixed(1) + "%";
    put("angle-value", degrees + "°");
    put("residual", "18 / 18");
    put("energy", Number(energy.toFixed(2)) + " / 18");
    el("energy-bar").style.width = 100 * energy / 18 + "%";
    put("pca-result", "谱残差达到最优值。当前方向保留了最优单方向能量的" + (fraction === "全部" ? "全部。" : " " + fraction + "。"));
    document.querySelectorAll("[data-angle]").forEach(b => b.setAttribute("aria-pressed", String(Number(b.dataset.angle) === degrees)));
  }
  function renderQr() {
    if (current?.case !== "a") return;
    const { cells, pairs, runs, maximum_spectral_ratio_difference: delta } = current.experiment;
    const subset = cells.filter(c => c.rank === Number(el("rank").value) && c.family === el("family").value);
    const rows = subset.map(cell => {
      const tr = make("tr");
      [cell.q, cell.block_products, cell.each_step.spectral_ratio.toFixed(5), cell.final_only.spectral_ratio.toFixed(5)].forEach(x => tr.append(make("td", x)));
      return tr;
    });
    el("qr-rows").replaceChildren(...rows);
    put("qr-caption", "相对最优秩 k 谱残差的比值，越接近 1 越好");
    put("qr-result", pairs + " 组配置共执行 " + runs + " 次。配对残差比最大绝对差为 " + delta.toExponential(2) + "。在这组双精度矩阵和计算预算下，两种策略给出了几乎相同的谱残差。");
  }
  function showPassages(data) {
    el("passages").replaceChildren(...data.excerpts.map(item => {
      const row = make("div", undefined, "passage");
      const top = make("div", undefined, "source-actions");
      const link = make("a", "打开 PDF 第 " + item.page + " 页 ↗");
      link.href = endpoint(data.case) + "/paper#page=" + item.page;
      link.target = "_blank";
      link.rel = "noopener";
      top.append(make("h3", item.label), link);
      const details = make("details");
      details.append(make("summary", "展开已定位的摘录"), make("p", item.quote, "quote"),
        make("p", "PDF 第 " + item.page + " 页 · 提取文本字符 [" + item.start + ", " + item.end + ")", "meta"));
      row.append(top, details);
      return row;
    }));
  }
  function render(data) {
    current = data;
    const a = data.case === "a";
    put("decision-title", a ? "重设随机 SVD 的基线" : "收窄 PCA 的验收条件");
    put("lab-title", a ? "两种 QR 策略相差多少？" : "残差相同，方差也相同吗？");
    put("lab-kicker", a ? "配对实验" : "交互反例");
    for (const [id, value] of Object.entries({"verdict": data.verdict, "model-claim": data.model_claim,
      "reason": data.reason, "model-name": data.model, "request-id": data.request_id, "scope": data.scope,
      "paper-label": data.paper + " · arXiv:" + data.paper_version, "paper-sha": data.paper_sha256})) put(id, value);
    el("model-link").href = endpoint(data.case) + "/response";
    el("review-link").href = endpoint(data.case) + "/review";
    el("pca").hidden = a;
    el("qr").hidden = !a;
    if (a) {
      el("csv-link").href = endpoint("a") + "/results";
      el("run-link").href = endpoint("a") + "/run";
      renderQr();
    } else renderPca();
    showPassages(data);
    el("exhibit").hidden = false;
    put("notice", "");
    document.title = (a ? "随机 SVD 配对实验" : "PCA 验收指标") + " · 研证公开案例";
  }
  async function load() {
    pending?.abort();
    const request = new AbortController();
    pending = request;
    const which = activeCase();
    current = null;
    el("exhibit").hidden = true;
    el("retry").hidden = true;
    put("notice", "正在读取案例记录…");
    document.querySelectorAll("[data-case]").forEach(a => {
      if (a.dataset.case === which) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    try {
      const response = await fetch(endpoint(which), {signal: request.signal});
      if (!response.ok) throw Error("unavailable");
      const data = await response.json();
      if (request === pending) render(data);
    } catch {
      if (request !== pending) return;
      put("notice", "案例材料暂时无法读取，请重试。");
      el("retry").hidden = false;
    }
  }
  el("angle").addEventListener("input", renderPca);
  document.querySelectorAll("[data-angle]").forEach(b => b.addEventListener("click", () => {
    el("angle").value = b.dataset.angle;
    renderPca();
  }));
  for (const id of ["rank","family"]) el(id).addEventListener("change", renderQr);
  document.querySelectorAll("[data-case]").forEach(a => a.addEventListener("click", event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (location.search !== a.search) history.pushState(null, "", a.href);
    load();
  }));
  window.addEventListener("popstate", load);
  el("retry").addEventListener("click", load);
  async function showLean() {
    try {
      const response = await fetch("/api/showcase/lean");
      if (!response.ok) throw Error("unavailable");
      const data = await response.json();
      const [fresh, warm] = data.cache.runs;
      put("lean-summary", data.matched + "/" + data.total + " 项对照符合预期，其中 " + data.negations +
        " 个否定命题获得证明。在同机新建审计缓存后，固定引理首次用时 " + (fresh.duration_ms/1000).toFixed(2) +
        " 秒，再次运行 " + (warm.duration_ms/1000).toFixed(2) + " 秒。");
    } catch { put("lean-summary","暂时无法读取 Lean 运行记录。"); }
  }
  showLean();
  fetch("/api/showcase/gate-replay").then(response => {
    if (!response.ok) throw Error("unavailable");
    return response.json();
  }).then(log => put("replay-summary", "同一批 " + log.total + " 份归档请求，直接执行严格校验时有 " +
    log.strict_passed + " 份进入待审。先规范化可唯一确定的来源编号后，有 " + log.normalized_passed + " 份进入待审。"))
    .catch(() => put("replay-summary", "逐次回放记录暂时不可用。"));
  load();
})();
