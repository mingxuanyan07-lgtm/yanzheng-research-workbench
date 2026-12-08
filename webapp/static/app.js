"use strict";

(() => {
  const state = { projects: [], project: null, view: "explore", status: null, modelConfig: null, modelConfigSaving: false, benchmark: null, benchmarkLoading: false, leanWarming: false, leanWarmupResult: null, projectEvaluations: {}, reproducibilityAudits: {}, falsificationReports: {}, redTeamReports: {}, entailmentAudits: {}, privacyAudits: {}, pitfallLedger: null, selectedMicroTemplate: {}, microExperimentDrafts: {}, selectedSketchTemplate: {}, sketchDrafts: {}, leanSketchBusy: false, statusLoading: false, opening: 0, mutating: false, generating: false, literatureBusy: false, experimentBusy: false, experimentLoading: false, experimentWorkspaces: {}, experimentDrafts: {}, readingDrafts: {}, answerDrafts: {}, materialDrafts: {}, literatureDrafts: {}, reasonDrafts: {}, library: null, libraryLoading: false, validationMode: "numeric", theoryWorkspaces: {}, theoryWorkspaceRevisions: {}, theoryDrafts: {}, theoryLoading: {}, theoryErrors: {}, theoryBusy: false };
  const activeKey = "yanzheng.activeProject";
  const draftKey = "yanzheng.intakeDraft";
  const theoryReviewDrafts = {};
  const directionReviewDrafts = {};
  const referenceDrafts = {};
  const projectFilters = { query: "", stage: "all" };
  const backupFeedback = { message: "", isError: false };
  const validationViews = Object.create(null);
  const documentViews = {};
  const documentDraftBackups = {};
  const leanUI = window.YanzhengLean?.create({ api, date, onChange: patchLeanWorkspace });
  const $ = (selector, scope = document) => scope.querySelector(selector);
  const $$ = (selector, scope = document) => Array.from(scope.querySelectorAll(selector));
  const escape = value => String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
  const list = value => Array.isArray(value) ? value : value ? [value] : [];
  const text = value => list(value).join("；");
  const line = value => escape(text(value));
  const safeUrl = value => {
    try { const url = new URL(String(value)); return ["https:", "http:"].includes(url.protocol) ? escape(url.href) : null; } catch { return null; }
  };
  const localIconPaths = {
    target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r=".5"/>',
    cpu: '<rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    shield: '<path d="M12 3 4 6v6c0 5 8 9 8 9s8-4 8-9V6l-8-3Z"/><path d="m8 12 3 3 5-6"/>',
    orbit: '<circle cx="12" cy="12" r="2"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-35 12 12)"/><path d="M8 3c2-1 6 3 9 8s3 9 1 10"/>',
    quote: '<path d="M5 8h5v6H6l-1 3H3l2-3V8Zm9 0h5v6h-4l-1 3h-2l2-3V8Z"/>',
    book: '<path d="M12 5c-3-2-7-2-10-1v15c3-1 7-1 10 1 3-2 7-2 10-1V4c-3-1-7-1-10 1Zm0 0v15"/>',
    circle: '<circle cx="12" cy="12" r="8"/>'
  };
  const spriteNames = { folder: "folder-open", info: "circle-help", chevron: "chevron-down", compass: "compass", history: "history", sparkles: "sparkles", plus: "plus", check: "check", "arrow-right": "arrow-right", download: "download", menu: "menu", x: "x", "arrow-left": "arrow-left" };
  function icon(name) {
    const shape = spriteNames[name] ? `<use href="/static/assets/icons.svg#${spriteNames[name]}"></use>` : (localIconPaths[name] || localIconPaths.circle);
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${shape}</svg>`;
  }
  function paintIcons(scope = document) { $$('[data-icon]', scope).forEach(element => { element.innerHTML = icon(element.dataset.icon); }); }
  function remember(id) { try { id ? localStorage.setItem(activeKey, id) : localStorage.removeItem(activeKey); } catch { /* Browser storage is optional; project content is stored on the server. */ } }
  function remembered() { try { return localStorage.getItem(activeKey); } catch { return null; } }
  function persistIntakeDraft() { try { localStorage.setItem(draftKey, JSON.stringify(Object.fromEntries(new FormData($("#idea-form"))))); } catch { /* Form drafts are optional; saved projects remain on the server. */ } }
  function restoreIntakeDraft() { try { const draft = JSON.parse(localStorage.getItem(draftKey) || "null"); if (draft && typeof draft === "object") for (const [name, value] of Object.entries(draft)) { const field = $("#idea-form").elements.namedItem(name); if (field && typeof value === "string") field.value = value; } } catch { /* Ignore obsolete or unavailable draft storage. */ } $("#idea-counter").textContent = `${$("#initial-idea").value.length} / 3000`; }
  function date(value, withTime = false) {
    if (!value) return "";
    if (/^\d{4}-\d{2}-\d{2}$/.test(String(value))) return String(value).replaceAll("-", "/");
    const dateValue = new Date(value);
    if (Number.isNaN(dateValue.getTime())) return String(value);
    return new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit", ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}) }).format(dateValue);
  }
  function stageInfo(stage) {
    return { clarifying: ["待澄清", ""], directions_ready: ["待选择方向", "mint"], topic_selected: ["首轮计划草案", "purple"] }[stage] || ["研究进行中", ""];
  }
  function stagePill(stage) { const [label, color] = stageInfo(stage); return `<span class="stage-pill ${color}">${label}</span>`; }
  let toastTimer;
  function toast(message, isError = false) { clearTimeout(toastTimer); $("#toast").textContent = message; $("#toast").classList.toggle("is-error", isError); $("#toast").hidden = false; toastTimer = setTimeout(() => { $("#toast").hidden = true; }, 4200); }
  function message(element, content, isError = true) { element.textContent = content; element.classList.toggle("is-error", isError); element.hidden = !content; }
  function leanBusy() { return leanUI?.isBusy() || false; }
  function patchLeanWorkspace(projectId) {
    if (state.project?.id !== projectId || state.view !== "experiments" || state.validationMode !== "theory") return;
    const previous = $("#lean-workspace");
    if (!previous || !leanUI) return;
    const focused = previous.contains(document.activeElement) ? document.activeElement : null;
    const focusId = focused?.id;
    const focusAction = focused?.dataset?.action;
    const expanded = Array.from(previous.querySelectorAll("details[data-lean-detail][open]"), item => item.dataset.leanDetail);
    previous.outerHTML = leanUI.render(state.project);
    const next = $("#lean-workspace");
    if (next) {
      next.querySelectorAll("details[data-lean-detail]").forEach(item => { item.open = expanded.includes(item.dataset.leanDetail); });
      const replacement = focusId ? $("#" + focusId, next) : focusAction ? Array.from(next.querySelectorAll("[data-action]")).find(item => item.dataset.action === focusAction) : null;
      if (replacement && !replacement.disabled) replacement.focus({ preventScroll: true });
    }
    syncMutationControls();
  }
  async function performLean(action, button) {
    const project = state.project;
    if (!project || !leanUI || button.dataset.projectId !== project.id) return;
    if (state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    // Lean updates only its own panel; preserve the independent mathematical draft.
    captureTheoryDraft();
    try {
      const operation = action === "lean-run" ? leanUI.run(project) : leanUI.load(project, { force: true });
      syncMutationControls();
      const result = await operation;
      if (state.project?.id === project.id && result?.message) toast(result.message, result.ok === false);
    } catch {
      // The controller presents request errors per project; never auto-retry.
      if (state.project?.id === project.id) toast("本次核验请求未完成，请先刷新运行历史查看执行状态。", true);
    } finally { syncMutationControls(); }
  }
  async function api(path, options = {}) {
    let response;
    try { response = await fetch(path, { ...options, headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers } }); }
    catch { throw new Error("暂时连接不到本地服务。请确认工作台已经启动，再重试。"); }
    let body;
    try { body = await response.json(); } catch { throw new Error("服务没有返回可读取的结果，请稍后重试。"); }
    if (!response.ok) {
      const detail = typeof body.detail === "string" ? body.detail : typeof body.error === "string" ? body.error : null;
      const error = new Error(detail || `这一步没有完成（${response.status}），你的已有记录仍然保留。`);
      // Preserve structured failure results (for example an executed Lean result
      // that the server could not persist) without treating them as success.
      error.status = response.status;
      error.body = body;
      throw error;
    }
    return body;
  }
  function startReasoningHud(label) {
    const hud = $("#reasoning-telemetry-hud");
    if (!hud || !/(判断|比较|处理|推演|修订|红方)/.test(String(label || ""))) return () => {};
    const started = Date.now();
    hud.innerHTML = `<div class="telemetry-hud-top"><span class="telemetry-live-badge"><span class="spinner" aria-hidden="true"></span>${escape(label)}</span><span class="telemetry-clock" aria-hidden="true"></span></div>`;
    const clock = hud.querySelector(".telemetry-clock");
    const paint = () => { if (clock) clock.textContent = `等待服务返回 · ${Math.floor((Date.now() - started) / 1000)} 秒`; };
    hud.hidden = false;
    paint();
    const timer = setInterval(paint, 1000);
    timer?.unref?.();
    return () => { clearInterval(timer); hud.hidden = true; hud.innerHTML = ""; };
  }
  function busy(button, label) {
    const previous = button.innerHTML;
    button.disabled = true;
    button.innerHTML = `<span class="spinner" aria-hidden="true"></span>${escape(label)}`;
    const stopHud = startReasoningHud(label);
    return () => { stopHud(); if (button.isConnected) { button.disabled = false; button.innerHTML = previous; } };
  }
  function activateValidationProject(project) {
    if (!project) { state.validationProjectId = null; return; }
    if (state.validationProjectId === project.id) return;
    let preferred = null;
    try { preferred = localStorage.getItem(`yanzheng.validationMode.${project.id}`); } catch { /* Use the project's research preference if browser storage is unavailable. */ }
    state.validationMode = ["numeric", "theory"].includes(preferred) ? preferred : project.intake_form?.goal === "theory" || project.theory?.card ? "theory" : "numeric";
    state.validationProjectId = project.id;
  }
  function chooseValidationMode(mode) {
    state.validationMode = mode;
    state.validationProjectId = state.project?.id || null;
    if (state.project) {
      try { localStorage.setItem(`yanzheng.validationMode.${state.project.id}`, mode); } catch { /* Keep the active tab for this browser session. */ }
    }
  }
  function setView(view, updateHash = true) {
    if (!["explore", "projects", "records", "literature", "experiments", "benchmark", "library", "about"].includes(view)) view = "explore";
    state.view = view;
    $$(".screen").forEach(screen => { screen.hidden = screen.id !== `screen-${view}`; });
    $$(".nav-item").forEach(button => { const active = button.dataset.view === view; button.classList.toggle("is-active", active); active ? button.setAttribute("aria-current", "page") : button.removeAttribute("aria-current"); });
    $("#view-label").textContent = { explore: "方向探索", projects: "研究项目", records: "研究记录", literature: "文献工作台", experiments: "实验工作台", benchmark: "实证评估", library: "案例与证据", about: "关于研证" }[view];
    $(".sidebar").classList.remove("is-open");
    $("#mobile-menu").setAttribute("aria-expanded", "false");
    $("#mobile-menu").setAttribute("aria-label", "展开导航");
    $("#mobile-menu").innerHTML = icon("menu");
    if (updateHash && location.hash !== `#${view}`) history.replaceState(null, "", `#${view}`);
    if (view === "projects") renderProjects();
    if (view === "records") renderRecords();
    if (view === "literature") renderLiterature();
    if (view === "experiments") loadExperiments();
    if (view === "benchmark") loadBenchmark();
    if (view === "library") loadLibrary();
  }
  function refreshStats() {
    $("#nav-project-count").textContent = state.projects.length;
    $("#top-project-count").textContent = `${state.projects.length} 个研究项目`;
    $("#stat-projects").textContent = state.projects.length;
    $("#stat-selected").textContent = state.projects.filter(project => project.stage === "topic_selected" || project.selected_topic_title).length;
    $("#stat-sources").textContent = state.project?.direction_map?.sources?.length || 0;
  }
  async function refreshProjects(renderLiteratureView = true) {
    const result = await api("/api/projects");
    state.projects = Array.isArray(result.projects) ? result.projects : [];
    refreshStats();
    if (state.view === "projects") renderProjects();
    if (state.view === "records") renderRecords();
    if (state.view === "literature" && renderLiteratureView) renderLiterature();
    if (state.view === "experiments") renderExperiments();
  }
  function mapOf(project) { return project?.direction_map || {}; }
  function activeProviderName() {
    const model = state.status?.model;
    if (model?.provider === "deepseek" || model?.active_provider === "deepseek") return "DeepSeek";
    return model?.provider_label || "千问";
  }
  function activeServiceName() {
    const model = state.status?.model;
    if (model?.provider === "deepseek" || model?.active_provider === "deepseek") return "DeepSeek 官方接口";
    return model?.service_label || "百炼";
  }
  function mapGeneratorLabel(map) {
    const gen = map?.provenance?.generator;
    if (["deepseek", "deepseek_skill_workflow"].includes(gen) || map?.provenance?.provider === "deepseek") return "DeepSeek";
    if (["qwen", "qwen_skill_workflow"].includes(gen)) return "千问";
    return null;
  }
  function isQwenMap(map) { return Boolean(mapGeneratorLabel(map)); }
  function modelStateLabel() {
    const model = state.status?.model;
    const label = activeProviderName();
    if (!model?.configured) {
      if (model?.active_provider && model.active_provider !== "demo") return `${label}待完善配置`;
      return "模型未配置 · 点击设置";
    }
    if (model.state === "verified") return `${label}最近调用成功`;
    if (model.state === "error") return `${label}最近调用失败`;
    return `${label}已配置 · 待验证`;
  }
  function syncMutationControls() {
    const locked = state.mutating || state.literatureBusy || state.experimentBusy || leanBusy();
    const providerLabel = activeProviderName();
    $$('[data-action="open-model-config"]').forEach(button => {
      button.hidden = Boolean(state.status?.cloud_demo);
      button.disabled = locked || state.modelConfigSaving;
    });
    $$('[data-action="select"], [data-action="reopen"], [data-action="create-public-sample"], #answers-form button[type="submit"], .reading-note-form button[type="submit"], [data-sample]').forEach(button => { button.disabled = locked; });
    $$('[data-action="generate"], [data-action="advance"], [data-action="revise-from-literature"], #material-form button[type="submit"]').forEach(button => {
      button.disabled = locked || !state.status?.model?.configured;
      if (button.dataset.action === "revise-from-literature" && state.project?.stage === "topic_selected") button.disabled = true;
      if (button.dataset.action === "generate" || button.dataset.action === "advance") button.innerHTML = state.generating ? `<span class="spinner" aria-hidden="true"></span>${escape(providerLabel)}正在处理` : `${icon("sparkles")}${state.project?.workflow?.state === "failed" ? "重试这一步" : state.project?.workflow?.mode === "skill" ? `请 ${escape(providerLabel)} 判断下一步` : "使用模型辅助研究"}`;
    });
    const literatureButton = $('#literature-form button[type="submit"]');
    if (literatureButton) literatureButton.disabled = locked;
    const importButton = $('#reference-import-form button[type="submit"]');
    if (importButton) importButton.disabled = locked;
    $$('#reference-input, #research-provider').forEach(field => { field.disabled = locked; });
    $$('.paper-document-upload input, .paper-document-upload button, [data-action="document-excerpt"], [data-action="clear-document-anchor"], [data-action="restore-document-draft"]').forEach(field => { field.disabled = locked; });
    $$('[data-action="research-plan-create"], [data-action="research-plan-pause"], [data-action="research-action-run"]').forEach(button => {
      button.disabled = locked || button.dataset.blocked === "true";
    });
    $$('[data-action="search-idea"]').forEach(button => { button.disabled = locked; });
    $$('[data-action="revise-from-experiments"]').forEach(button => { button.disabled = locked || !state.status?.model?.configured; });
    const experimentButton = $('#experiment-form button[type="submit"]');
    if (experimentButton) experimentButton.disabled = locked;
    $$('.checking-form input, .checking-form textarea, .checking-form select, .checking-form button, [data-action="artifact-describe"], [data-action="artifact-read"], #theory-card-form input, #theory-card-form textarea, #theory-card-form button, #theory-review-reason, [data-failure-review], [data-action="failure-review"], [data-action="failure-rebase"], [data-action="theory-preview"], [data-action="theory-accept"], [data-action="theory-reject"], [data-action="theory-example"], [data-action="theory-discard-draft"]').forEach(field => { field.disabled = locked; });
    const theoryPropose = $('[data-action="theory-propose"]');
    if (theoryPropose) theoryPropose.disabled = locked || !state.status?.model?.configured || !theoryContextPreviews[state.project?.id] || theoryContextPreviews[state.project?.id]?.blocked || !!theoryDraft(state.project?.id);
    const theoryAccept = $('[data-action="theory-accept"]');
    if (theoryAccept) theoryAccept.disabled = locked || !!(state.project && theoryDraft(state.project.id));
    const ideaButton = $("#create-button");
    if (ideaButton) ideaButton.disabled = locked;
    $$('[data-action="restore-backup"], #backup-file').forEach(field => { field.disabled = locked; });
    $$('#lean-workspace [data-action], #lean-case-picker').forEach(field => {
      // Restore only this app's lock; keep the panel's environment restrictions.
      if (locked) {
        if (!field.dataset.appLocked) field.dataset.appWasDisabled = String(field.disabled);
        field.dataset.appLocked = "true"; field.disabled = true;
      } else if (field.dataset.appLocked) {
        field.disabled = field.dataset.appWasDisabled === "true";
        delete field.dataset.appLocked; delete field.dataset.appWasDisabled;
      }
    });
    $$('#experiment-project, #record-project, #literature-project').forEach(field => { field.disabled = locked; });
    $$('#idea-form input, #idea-form textarea, #idea-form select, #answers-form textarea, #material-form textarea, .reading-note-form input, .reading-note-form textarea, .reading-note-form select, #experiment-form input').forEach(field => { field.disabled = locked; });
  }
  function selectConfigProviderTab(provider) {
    const modal = $("#model-config-modal");
    if (!modal) return;
    const chosen = ["deepseek", "qwen", "demo"].includes(provider) ? provider : "deepseek";
    const input = $("#model-provider-input", modal);
    if (input) input.value = chosen;
    $$(".provider-tab", modal).forEach(tab => {
      const active = tab.dataset.provider === chosen;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", String(active));
    });
    ["deepseek", "qwen", "demo"].forEach(id => {
      const pane = $(`#config-pane-${id}`, modal);
      if (pane) pane.hidden = id !== chosen;
    });
    const label = $("#save-model-config-label", modal);
    if (label) label.textContent = chosen === "deepseek" ? "保存并启用 DeepSeek" : chosen === "qwen" ? "保存并启用通义千问" : "切换为本地演示模式";
    const clearBtn = $("#clear-provider-key-btn", modal);
    if (clearBtn) {
      const hasKey = Boolean(state.modelConfig?.providers?.[chosen]?.has_key);
      clearBtn.hidden = chosen === "demo" || !hasKey;
    }
    message($("#model-config-message"), "");
  }
  function syncModelConfigModalUI() {
    const modal = $("#model-config-modal");
    if (!modal) return;
    const cfg = state.modelConfig || {};
    const ds = cfg.providers?.deepseek || {};
    const qw = cfg.providers?.qwen || {};
    const dsModel = $("#deepseek-model", modal);
    if (dsModel && ds.model) {
      if (!$(`option[value="${CSS.escape ? CSS.escape(ds.model) : ds.model}"]`, dsModel)) {
        const opt = document.createElement("option");
        opt.value = ds.model; opt.textContent = ds.model;
        dsModel.appendChild(opt);
      }
      dsModel.value = ds.model;
    }
    const qwModel = $("#qwen-model", modal);
    if (qwModel && qw.model) {
      if (!Array.from(qwModel.options).some(o => o.value === qw.model)) {
        const opt = document.createElement("option");
        opt.value = qw.model; opt.textContent = qw.model;
        qwModel.appendChild(opt);
      }
      qwModel.value = qw.model;
    }
    const dsBadge = $("#deepseek-key-badge", modal), dsKey = $("#deepseek-api-key", modal);
    if (dsBadge) {
      dsBadge.textContent = ds.has_key ? "本机已保存密钥" : "待填写密钥";
      dsBadge.classList.toggle("is-saved", Boolean(ds.has_key));
    }
    if (dsKey) {
      dsKey.value = "";
      dsKey.type = "password";
      dsKey.placeholder = ds.has_key ? "已在本机保存密钥（留空则保持不变，输入新密钥可覆盖）" : "粘贴 DeepSeek API Key（例如 sk-...）";
    }
    const qwBadge = $("#qwen-key-badge", modal), qwKey = $("#qwen-api-key", modal), qwUrl = $("#qwen-base-url", modal);
    if (qwBadge) {
      qwBadge.textContent = qw.has_key ? "本机已保存密钥" : "待填写密钥";
      qwBadge.classList.toggle("is-saved", Boolean(qw.has_key));
    }
    if (qwKey) {
      qwKey.value = "";
      qwKey.type = "password";
      qwKey.placeholder = qw.has_key ? "已在本机保存密钥（留空则保持不变，输入新密钥可覆盖）" : "粘贴阿里云百炼 API Key（sk-...）";
    }
    if (qwUrl) {
      qwUrl.value = "";
      qwUrl.placeholder = qw.has_base_url ? "已保存百炼官方兼容地址（留空则保持不变）" : "https://dashscope.aliyuncs.com/compatible-mode/v1";
    }
    $$('[data-action="toggle-key-visibility"]', modal).forEach(btn => { btn.textContent = "显示"; });
    const preferred = cfg.active_provider && cfg.active_provider !== "demo" ? cfg.active_provider : "deepseek";
    selectConfigProviderTab(preferred);
  }
  async function openModelConfigModal() {
    if (state.status?.cloud_demo) return;
    const modal = $("#model-config-modal");
    if (!modal) return;
    $$(".mode-info").forEach(element => { element.open = false; });
    modal.hidden = false;
    message($("#model-config-message"), "");
    try {
      state.modelConfig = await api("/api/model/config");
    } catch (error) {
      message($("#model-config-message"), error.message);
    }
    syncModelConfigModalUI();
    const activePane = $("#model-provider-input", modal)?.value || "deepseek";
    const firstInput = activePane === "deepseek" ? $("#deepseek-api-key", modal) : activePane === "qwen" ? $("#qwen-api-key", modal) : $("#save-model-config-btn", modal);
    firstInput?.focus();
  }
  function closeModelConfigModal() {
    const modal = $("#model-config-modal");
    if (!modal) return;
    ["#deepseek-api-key", "#qwen-api-key"].forEach(sel => {
      const el = $(sel, modal);
      if (el) { el.value = ""; el.type = "password"; }
    });
    modal.hidden = true;
    message($("#model-config-message"), "");
  }
  async function submitModelConfig(clearKey = false) {
    const modal = $("#model-config-modal");
    if (!modal || state.modelConfigSaving) return;
    const provider = $("#model-provider-input", modal)?.value || "deepseek";
    const payload = { provider, api_key: "", model: "", base_url: "", clear_api_key: Boolean(clearKey) };
    if (provider === "deepseek") {
      payload.model = $("#deepseek-model", modal)?.value || "deepseek-chat";
      payload.base_url = ($("#deepseek-base-url", modal)?.value || "https://api.deepseek.com").trim();
      payload.api_key = ($("#deepseek-api-key", modal)?.value || "").trim();
    } else if (provider === "qwen") {
      payload.model = $("#qwen-model", modal)?.value || "qwen-plus";
      payload.base_url = ($("#qwen-base-url", modal)?.value || "").trim();
      payload.api_key = ($("#qwen-api-key", modal)?.value || "").trim();
    }
    if (clearKey) {
      payload.api_key = "";
      if (provider !== "demo") payload.provider = "demo";
    }
    state.modelConfigSaving = true;
    const submitBtn = $("#save-model-config-btn", modal);
    const done = submitBtn ? busy(submitBtn, "正在保存配置") : () => {};
    message($("#model-config-message"), "");
    syncMutationControls();
    try {
      const targetPayload = clearKey
        ? { provider: "demo", api_key: "", model: "", base_url: "", clear_api_key: true }
        : payload;
      const result = await api("/api/model/config", { method: "POST", body: JSON.stringify(targetPayload) });
      ["#deepseek-api-key", "#qwen-api-key"].forEach(sel => { const el = $(sel, modal); if (el) { el.value = ""; el.type = "password"; } });
      state.modelConfig = result.config || state.modelConfig;
      state.status = result.status || await api("/api/status");
      if (state.status?.model?.configured) {
        const field = $("#planning-mode");
        if (field) { delete field.dataset.chosen; field.value = "skill"; }
      }
      renderCapabilities();
      if (state.project) renderProject();
      syncMutationControls();
      closeModelConfigModal();
      toast(clearKey ? "已清除本机保存的模型密钥，并切换回本地演示模式。" : state.status?.model?.configured ? `已启用 ${activeProviderName()}（${state.status.model.model}），密钥已安全保存在本机。` : "已切换为本地规则演示模式。");
    } catch (error) {
      message($("#model-config-message"), error.message);
    } finally {
      state.modelConfigSaving = false;
      done();
      syncMutationControls();
    }
  }
  async function refreshModelStatus(button) {
    if (state.statusLoading) return;
    state.statusLoading = true;
    const done = button ? busy(button, "读取状态") : () => {};
    try {
      state.status = await api("/api/status");
      renderCapabilities();
      const panel = $("#model-generation-panel");
      if (panel) {
        const material = $("#revision-material", panel);
        if (material && state.project) state.materialDrafts[state.project.id] = material.value;
        const container = panel.closest(".model-gate") || panel;
        const expanded = container.open === true;
        container.outerHTML = renderGenerationPanel(mapOf(state.project));
        if (expanded) $("#model-generation-panel")?.closest(".model-gate")?.setAttribute("open", "");
      }
      syncMutationControls();
      if (button) toast("模型配置状态已刷新，未调用模型。");
    } catch (error) { if (button) { message($("#global-message"), error.message); toast(error.message, true); } }
    finally { state.statusLoading = false; done(); }
  }
  function empty(symbol, title, description, button = true) { return `<div class="empty-state"><span class="empty-symbol">${icon(symbol)}</span><h2>${escape(title)}</h2><p>${escape(description)}</p>${button ? `<button type="button" class="button button-primary" data-action="new">开始一个研究 ${icon("arrow-right")}</button>` : ""}</div>`; }
  function projectHeader(project) {
    const genLabel = mapGeneratorLabel(mapOf(project));
    const origin = list(mapOf(project).topics).length ? `<span class="project-origin">${genLabel ? `${escape(genLabel)}生成候选` : "本地模板候选"}</span>` : "";
    const stage = project.stage || mapOf(project).stage;
    return `<div class="project-context"><div><span class="section-kicker">YOUR CURRENT RESEARCH</span><h2>${escape(project.title || project.initial_idea || mapOf(project).initial_idea)}</h2><div class="project-meta">${stagePill(stage)}${origin}<span>${escape(date(project.updated_at, true))} 更新</span></div>${project.backup_restore ? '<p class="restored-project-note">从备份恢复 · 历史为导入声明，未在本机重新核验；原行动计划已暂停。</p>' : ""}</div><button class="text-button" data-action="new" type="button">新建研究 ${icon("plus")}</button></div>`;
  }
  function updateSteps(stage) {
    const current = state.project ? researchProgress(state.project).current : 1;
    $$("#stepper li").forEach(item => { const number = Number(item.dataset.step); item.classList.toggle("is-current", number === current); item.classList.toggle("is-done", number < current); number === current ? item.setAttribute("aria-current", "step") : item.removeAttribute("aria-current"); });
    document.body.dataset.researchStage = state.project ? stage : "empty";
    document.dispatchEvent(new CustomEvent("yanzheng:stage", { detail: { stage: state.project ? stage : "empty", projectId: state.project?.id || null } }));
  }
  function researchProgress(project) {
    const map = mapOf(project), runs = list(project.literature_searches);
    const notes = list(project.reading_notes).filter(note => (!note.origin || note.origin === "user_attested") && note.confirmed === true &&
      ["abstract_checked", "fulltext_checked"].includes(note.level) && note.locator?.trim() && note.content?.trim() &&
      typeof note.checked_at === "string" && !Number.isNaN(Date.parse(note.checked_at)) &&
      runs.some(run => run.id === note.run_id && list(run.sources).some(source => source.id === note.source_id)));
    const selected = !!map.selected_topic_id;
    const current = project.workflow?.pending_proposal ? 5 : project.stage === "clarifying" ? 1 : !notes.length ? 2 : !selected ? 3 : 4;
    return { notes, runs, selected, current };
  }
  function renderResearchJourney(project) {
    const facts = researchProgress(project), pending = project.workflow?.pending_proposal;
    const steps = [
      ["澄清问题", project.stage !== "clarifying" ? "已整理研究简报" : "补齐会影响方向的条件", "journey-compare"],
      ["阅读证据", `${facts.notes.length} 条已确认笔记 · ${facts.runs.reduce((n, run) => n + list(run.sources).length, 0)} 条题录`, "journey-read"],
      ["比较方向", facts.selected ? "已记录你的选择" : `${list(mapOf(project).topics).length} 个候选，等待你比较`, "journey-compare"],
      ["形成计划", facts.selected ? "研究决策包可导出" : "选定方向后整理验证步骤", facts.selected ? "download-decision-package" : "journey-compare"],
      ["反馈修订", pending ? "有一份提议等待审阅" : "将阅读发现与验证结果带回研究", "journey-review"],
    ];
    const next = pending ? "审阅修订前后差异和所用证据，再决定接受或放弃。" : facts.current === 1 ? "补充下方澄清问题，明确本轮目标与资源。" : facts.current === 2 ? "导入导师给定的论文，或查询公开文献；读过后保存位置与笔记。" : facts.current === 3 ? "核对各候选的依据、验证步骤与停止条件，再记录你的选择理由。" : "导出决策包用于讨论；用导师反馈或验证结果开启下一轮修订。";
    const primary = pending ? ["journey-review", "审阅这次修订"] : facts.current === 1 ? ["journey-compare", "补充研究条件"] : facts.current === 2 ? ["journey-read", "导入论文，开始阅读"] : facts.current === 3 ? ["journey-compare", "比较候选方向"] : ["download-decision-package", "导出研究决策包"];
    return `<section class="panel research-journey" aria-labelledby="research-journey-title">
      <div class="journey-heading"><div><span class="section-kicker">YOUR RESEARCH TASK</span><h2 id="research-journey-title">把这次研究推进一步</h2></div><span class="journey-deliverable">本轮成果：一份可审阅的研究决策包</span></div>
      <ol class="journey-stages">${steps.map((step, i) => `<li class="${facts.current === i + 1 ? "is-current" : ""}" ${facts.current === i + 1 ? 'aria-current="step"' : ""}><span class="journey-number">0${i + 1}</span><h3>${step[0]}</h3><p>${escape(step[1])}</p></li>`).join("")}</ol>
      <div class="journey-next"><div><strong>现在做什么</strong><p>${escape(next)}</p></div><button type="button" class="button button-primary" data-action="${primary[0]}">${primary[1]} ${icon("arrow-right")}</button></div>
      ${facts.selected && !facts.notes.length ? '<p class="journey-caveat">计划草案尚缺已确认的阅读依据，建议先补证据再用于研究判断。</p>' : ""}
      ${renderResearchActions(project, facts)}
    </section>`;
  }
  function renderResearchActions(project, facts = researchProgress(project)) {
    const plan = project.research_plan, pending = project.workflow?.pending_proposal;
    const canCreate = !pending;
    const create = `<div class="research-plan-controls"><label for="research-provider">公开检索服务<select id="research-provider"><option value="crossref">Crossref</option><option value="arxiv">arXiv</option></select></label><button type="button" class="button button-secondary" data-action="research-plan-create" data-blocked="${!canCreate}" ${canCreate ? "" : "disabled"}>${plan ? "保存新一轮行动计划" : "安排本轮行动"}</button></div>`;
    if (!plan) return `<details class="research-actions"><summary>行动计划 · 先看安排，再逐项执行</summary><p>从研究简报或模型建议检索词生成计划。保存计划不发请求；每次点击只执行一项行动。先检索、人工确认阅读，再提出方向修订。</p>${create}</details>`;
    const blocked = plan.status !== "active" || plan.context_stale || !!pending;
    const labels = { planned: "尚未执行", running: "已开始 · 结果待确认", succeeded: "已返回题录", empty: "未返回题录", failed: "未完成", awaiting_review: "等待审阅", interrupted_result_unknown: "结果未知", accepted: "修订已接受", rejected: "修订已放弃" };
    return `<details class="research-actions" open><summary>本轮行动计划 · ${plan.status === "paused" ? "已暂停" : plan.context_stale ? "研究问题已变化" : pending ? "等待你审阅" : "由你逐项推进"}</summary>
      <p class="action-budget">操作预算：公开检索 ${Number(plan.used?.search_operations) || 0} / ${Number(plan.limits?.search_operations) || 0} 次；模型推进 ${Number(plan.used?.model_operations) || 0} / ${Number(plan.limits?.model_operations) || 0} 次。预算按本轮保存，模型推进可能消耗 API 额度。</p>
      ${plan.context_stale ? '<p class="message is-error">研究问题或候选已改变，旧计划已停止；请审阅后保存新一轮计划。</p>' : ""}
      <ol class="research-action-list">${list(plan.actions).map(action => {
        const proposal = list(project.workflow?.proposals).find(item => item.id === action.proposal_id);
        const status = ["accepted", "rejected"].includes(proposal?.status) ? proposal.status : action.status;
        const revision = action.kind === "direction_revision";
        const disabled = blocked || action.status !== "planned" || (revision && (!facts.notes.length || facts.selected || !state.status?.model?.configured));
        return `<li><div class="research-action-heading"><strong>${escape(action.title)}</strong><span class="action-status">${escape(labels[status] || "状态待核查")}</span></div>
          ${revision ? `<p>使用当前已确认的 ${facts.notes.length} 条阅读笔记提出提议；你接受后才应用。${!facts.notes.length ? "请先完成下方阅读确认节点。" : facts.selected ? "请先返回候选比较。" : !state.status?.model?.configured ? "需先配置模型。" : ""}</p>` : `<p class="research-action-query">${escape(action.provider)} · ${escape(action.query)} · 最多 ${Number(action.limit) || 0} 条</p>`}
          ${action.summary ? `<p>${escape(action.summary)}</p>` : ""}
          <div class="research-action-buttons"><button type="button" class="button button-secondary button-small" data-action="research-action-run" data-plan-id="${escape(plan.id)}" data-action-id="${escape(action.id)}" data-blocked="${!!disabled}" ${disabled ? "disabled" : ""}>${revision ? "请求一次修订提议" : "执行这次公开检索"}</button>
          ${action.run_id ? `<button type="button" class="text-button" data-action="journey-result" data-run-id="${escape(action.run_id)}">查看实际结果</button>` : ""}${action.proposal_id ? '<button type="button" class="text-button" data-action="journey-review">查看修订与依据</button>' : ""}</div></li>`;
      }).join("")}</ol>
      <div class="research-human-checkpoint"><strong>人工确认节点：阅读与证据</strong><p>检索完成后，打开原文核对版本，保存阅读位置与笔记。接口摘要和公开样例不会自动计为你已读。</p><button type="button" class="text-button" data-action="journey-read">去阅读与记录 ${icon("arrow-right")}</button></div>
      <p class="journey-caveat">每项行动只执行一次，失败不自动重试；结果未知时先核对记录。暂停阻止后续行动，已开始的请求仍会保存结果。</p>
      <div class="research-plan-footer">${create}<button type="button" class="text-button" data-action="research-plan-pause" data-blocked="${plan.status === "paused"}" ${plan.status === "paused" ? "disabled" : ""}>暂停后续行动</button></div>
      ${list(project.research_plan_history).length ? `<details class="research-plan-history"><summary>此前 ${list(project.research_plan_history).length} 轮行动记录</summary>${[...project.research_plan_history].reverse().map(old => `<p>${escape(date(old.created_at, true))} · ${list(old.actions).map(a => escape(labels[a.status] || a.status)).join(" / ")}</p>`).join("")}${project.research_plans_pruned ? `<p>另有 ${Number(project.research_plans_pruned)} 轮较早计划已按历史上限清理。</p>` : ""}</details>` : ""}
    </details>`;
  }
  async function performResearchAction(kind, button) {
    if (!state.project || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    const project = state.project, token = state.opening;
    const path = kind === "create" ? "research-plan" : kind === "pause" ? "research-plan/pause" : `research-plan/actions/${encodeURIComponent(button.dataset.actionId)}/run`;
    const body = kind === "create" ? { provider: $("#research-provider")?.value || "crossref" } : kind === "pause" ? {} : { plan_id: button.dataset.planId, request_id: crypto.randomUUID() };
    state.mutating = true;
    const done = busy(button, kind === "run" ? "正在执行这一项" : "保存行动计划");
    syncMutationControls();
    try {
      const result = await api(`/api/projects/${encodeURIComponent(project.id)}/${path}`, { method: "POST", body: JSON.stringify(body) });
      if (token !== state.opening || state.project?.id !== project.id) return;
      state.project = result.project || result;
      renderProject();
      await refreshProjects();
      const current = list(state.project.research_plan?.actions).find(a => a.id === button.dataset.actionId);
      toast(kind === "create" ? "行动计划已保存，尚未发出工具或模型请求。" : kind === "pause" ? "已暂停后续行动。" : current?.summary || "行动记录已保存。", ["failed", "interrupted_result_unknown"].includes(current?.status));
    } catch (error) {
      if (token === state.opening && state.project?.id === project.id) {
        try { state.project = await api(`/api/projects/${encodeURIComponent(project.id)}`); renderProject(); } catch { /* Keep existing content. */ }
        message($("#global-message"), error.message); toast(error.message, true);
      }
    } finally { state.mutating = false; done(); syncMutationControls(); }
  }
  function renderDecisionTrajectory(project) {
    const map = mapOf(project);
    const stage = project.stage || map.stage || "clarifying";
    const current = stage === "topic_selected" ? 2 : stage === "directions_ready" ? 1 : 0;
    const steps = [
      ["clarifying", "澄清问题", "补齐目标、资源与限制"],
      ["directions_ready", "比较方向", "保留候选、推荐与选择依据"],
      ["topic_selected", "形成计划", "确认选择并导出决策记录"],
    ];
    const selected = list(map.topics).find(topic => topic.id === map.selected_topic_id);
    const reason = map.intake?.known?.selection_reason || "未填写额外选择理由。";
    const candidates = current === 2 ? `<div class="trajectory-candidates" aria-label="全部候选方向">${list(map.topics).map((topic, index) => {
      const isSelected = topic.id === selected?.id;
      const isRecommended = topic.id === map.recommendation?.topic_id;
      return `<article class="trajectory-candidate ${isSelected ? "is-selected" : ""} ${isRecommended ? "is-recommended" : ""}"><span>候选 ${String(index + 1).padStart(2, "0")}${isRecommended ? " · 推荐" : ""}${isSelected ? " · 已选择" : ""}</span><strong>${escape(topic.title)}</strong><p>${escape(topic.question)}</p></article>`;
    }).join("")}</div><div class="trajectory-final"><span>最终选择</span><strong>${escape(selected?.title || "选题记录待恢复")}</strong><p>${escape(reason)}</p></div>` : `<p class="trajectory-guidance">${escape(current === 0 ? "先澄清研究问题，候选生成后会保留比较依据。" : "全部候选、推荐理由和最终选择会在此形成可追溯轨迹。")}</p>`;
    return `<section class="panel decision-trajectory" aria-labelledby="decision-trajectory-title"><div class="trajectory-head"><div><span class="section-kicker">DECISION TRAIL</span><h2 id="decision-trajectory-title">研究决策轨迹</h2></div><span class="trajectory-caption">只记录研究过程，不证明结论成立</span></div><ol class="trajectory-steps">${steps.map((entry, index) => `<li class="${index === current ? "is-current" : index < current ? "is-done" : ""}" ${index === current ? 'aria-current="step"' : ""}><span>${index + 1}</span><div><strong>${escape(entry[1])}</strong><small>${escape(entry[2])}</small></div></li>`).join("")}</ol>${candidates}</section>`;
  }
  function renderValidationPanel(project) {
    return project && typeof window.YanzhengValidation?.render === "function"
      ? window.YanzhengValidation.render(project.validation_report, { projectId: project.id, ...validationViews[project.id] }) : "";
  }
  function patchValidationPanels(project, focusIndex = -1) {
    const panels = $$(".model-validation-panel").filter(panel => panel.dataset.projectId === project.id);
    const expanded = panels.map(panel => panel.open);
    panels.forEach(panel => { panel.outerHTML = renderValidationPanel(project); });
    $$(".model-validation-panel").filter(panel => panel.dataset.projectId === project.id).forEach((panel, index) => {
      panel.open = expanded[index] === true;
      const button = $('[data-action="validation-refresh"]', panel);
      if (index === focusIndex && button && !button.disabled) button.focus({ preventScroll: true });
    });
  }
  async function refreshValidationReport(button) {
    const project = state.project;
    if (!project || button.dataset.projectId !== project.id || validationViews[project.id]?.refreshing) return;
    const projectId = project.id, token = state.opening, revision = project.updated_at;
    const panels = $$(".model-validation-panel").filter(panel => panel.dataset.projectId === projectId);
    const focusIndex = panels.indexOf(button.closest(".model-validation-panel"));
    validationViews[projectId] = { refreshing: true, message: "正在重新计算已保存记录，不执行模型或 Lean。", stale: validationViews[projectId]?.stale === true };
    patchValidationPanels(project);
    try {
      const report = await api(`/api/projects/${encodeURIComponent(projectId)}/validation`);
      if (token !== state.opening || state.project?.id !== projectId) return;
      if (report?.schema_version !== "model-validation-pipeline-v1" || report.project_id !== projectId || !Array.isArray(report.lanes)) throw new Error("返回的验证报告与当前项目不一致，已保留上次记录。");
      if (state.project.updated_at !== revision) throw new Error("读取期间研究记录已变化，请重新刷新；已有验证报告保留。");
      state.project.validation_report = report;
      validationViews[projectId] = { refreshing: false, stale: false, message: "验证记录已刷新，仅计算已保存事实；没有执行模型或 Lean。" };
    } catch (error) {
      if (token === state.opening && state.project?.id === projectId) validationViews[projectId] = { refreshing: false, stale: true, message: `刷新未完成，显示上次记录。${error.message}` };
    } finally {
      if (validationViews[projectId]) validationViews[projectId].refreshing = false;
      if (token === state.opening && state.project?.id === projectId) patchValidationPanels(state.project, focusIndex);
    }
  }
  function renderProject() {
    const project = state.project;
    activateValidationProject(project);
    if (project && state.theoryWorkspaces[project.id] && state.theoryWorkspaceRevisions[project.id] !== project.updated_at) delete state.theoryWorkspaces[project.id];
    $("#intake-panel").hidden = !!project;
    $("#project-content").hidden = !project;
    if (!project) { $("#project-content").innerHTML = ""; updateSteps("clarifying"); refreshStats(); return; }
    const map = mapOf(project);
    const stage = project.stage || map.stage;
    const hasPending = !!project.workflow?.pending_proposal;
    let content = projectHeader(project) + renderResearchJourney(project) + renderValidationPanel(project) + renderBrief(project) + `<details class="journey-decision-detail"><summary>回看候选与选择轨迹</summary>${renderDecisionTrajectory(project)}</details>`;
    if (hasPending) {
      content += renderDirectionProposal(project);
    } else {
      if (stage !== "topic_selected") content += renderGenerationPanel(map);
      if (stage === "clarifying") content += renderQuestions(map);
      else if (stage === "topic_selected") content += renderPlan(map);
      else content += renderDirections(map);
    }
    $("#project-content").innerHTML = content;
    syncMutationControls();
    updateSteps(stage);
    refreshStats();
  }
  function renderBrief(project) {
    const map = mapOf(project), form = project.intake_form || {}, intake = map.intake || {}, known = intake.known || {};
    const labels = { goal: { experimental: "动手做实验", theory: "理论与证明", comparison: "比较与评估" }, resources: { laptop: "个人电脑", gpu: "GPU / 云算力" }, time_horizon: { week: "一周以内", month: "一个月左右", flexible: "暂不设限" } };
    const pair = (label, value) => `<div><dt>${label}</dt><dd>${escape(value || "尚未提供")}</dd></div>`;
    const answers = list(known.clarification_answers);
    const materials = list(project.workflow?.provided_materials);
    const additions = `${answers.length ? `<section class="brief-saved-input"><h3>已保存的澄清问答</h3><dl>${answers.map(answer => pair(answer.question || answer.id, answer.answer)).join("")}</dl></section>` : ""}${materials.length ? `<section class="brief-saved-input"><h3>你补充的资料</h3>${materials.map(material => `<div><time>${escape(date(material.created_at, true))}</time><p>${escape(material.content)}</p></div>`).join("")}</section>` : ""}`;
    return `<details class="panel research-brief"><summary><span>${icon("folder")}<strong>研究简报</strong><small>输入、假设与待确认条件</small></span>${icon("chevron")}</summary><div class="brief-content"><h3>你提供的信息</h3><dl class="brief-grid">${pair("原始想法", map.initial_idea || form.initial_idea)}${pair("研究偏好", labels.goal[form.goal] || known.goal)}${pair("可用资源", labels.resources[form.resources] || text(known.resources))}${pair("首轮时间", labels.time_horizon[form.time_horizon] || known.time_horizon)}${pair("背景与约束", form.context || known.provided_context)}${pair("具体研究对象", known.research_object)}${pair("希望得到的结果", known.desired_result)}${pair("已有材料", known.available_material)}</dl>${additions}<div class="brief-uncertainties"><section><h3>原记录中的假设</h3>${list(intake.assumptions).length ? `${stringList(intake.assumptions)}<p class="brief-origin-note">如含执行状态说明，仅对应生成候选时点；后续查询以文献工作台日志为准。</p>` : '<p>当前记录没有额外科研假设。</p>'}</section><section><h3>仍待确认</h3>${list(intake.unknowns).length ? stringList(intake.unknowns) : '<p>当前没有记录额外待确认项；这不代表课题已经验证。</p>'}</section></div></div></details>`;
  }
  function renderQuestions(map) {
    const questions = list(map.questions);
    const skillMode = state.project?.workflow?.mode === "skill";
    const answers = { ...(state.project?.workflow?.pending_answers || {}), ...(state.answerDrafts[state.project?.id] || {}) };
    if (!questions.length) return `<section class="panel clarification-panel"><h2>你的想法已保存。</h2><p class="panel-subtitle">请重试上方流程，或补充资料后再请 ${escape(activeProviderName())} 判断下一步。</p></section>`;
    return `<section class="panel clarification-panel" aria-labelledby="clarify-title"><div class="panel-head"><div><span class="section-kicker">LET'S MAKE IT CLEAR</span><h2 id="clarify-title">先把问题问清楚。</h2></div><span class="panel-corner">?</span></div><p class="panel-subtitle">补充这 ${questions.length} 个问题，我们会判断是否已能形成候选。${skillMode ? "提交后会把简报与回答发送至百炼，消耗 API 额度。" : "本次采用本地演示规则，不调用模型。"}</p><form id="answers-form">${questions.map((question, index) => `<div class="question-field"><label for="answer-${index}"><span>${String(index + 1).padStart(2, "0")}</span>${escape(question.question)}</label><p>${escape(question.why_it_matters)}</p><textarea id="answer-${index}" name="${escape(question.id)}" required maxlength="2000" placeholder="说说你的情况；暂不确定也可以直接说明。">${escape(answers[question.id] || "")}</textarea></div>`).join("")}<div class="message" id="answers-message" role="alert" hidden></div><div class="form-actions"><span class="save-note">${icon("shield")}回答先保存，失败后可重试</span><button type="submit" class="button button-primary">${skillMode ? "提交回答并继续" : "整理演示候选"} ${icon("arrow-right")}</button></div></form></section>${map.next_action ? `<div class="next-action">${icon("compass")}<span>${escape(map.next_action)}</span></div>` : ""}`;
  }
  function renderDirectionProposal(project) {
    const pending = project?.workflow?.pending_proposal;
    if (!pending || typeof pending !== "object") return "";
    const diff = pending.diff || {};
    const stale = project?.workflow?.pending_proposal_stale === true;
    const stageLabel = value => ({ clarifying: "待澄清", directions_ready: "待选择方向", topic_selected: "已选题" }[value] || value || "未知");
    const titles = items => list(items).map(item => `${item.title || item.id || "未命名"}`).join("、") || "无";
    const questions = list(diff.questions?.after);
    const bound = list(diff.bound_notes);
    return `<section class="panel direction-proposal${stale ? " is-stale" : ""}" data-direction-proposal="${escape(pending.id)}">
      <div class="theory-section-head"><div><span class="section-kicker">REVIEW BEFORE APPLYING</span><h2>待确认的方向修订</h2></div><span class="stage-pill ${stale ? "purple" : "purple"}">${stale ? "上下文已变化 · 需重新生成" : (pending.source === "model" ? "模型建议" : "建议") + " · 尚未应用"}</span></div>
      ${stale ? '<div class="message is-error" role="alert"><strong>上下文已变化，需重新生成。</strong><p>本修订基于旧输入或旧证据；接受已禁用，可放弃本次修订后重新请求。旧地图和你的选择保持不变。</p></div>' : ""}
      <p class="theory-notice">接受前，当前方向地图、候选和你的选择都不会改变。若期间修改简报、补充资料、阅读笔记、方向选择或已有方向，本修订会过期，需要重新请求。</p>
      <div class="proposal-diff">
        <section><h3>阶段</h3><p>${escape(stageLabel(diff.stage?.before))} → <strong>${escape(stageLabel(diff.stage?.after))}</strong></p></section>
        <section><h3>候选（建议 ${list(diff.topics?.after).length}）</h3><p>当前：${escape(titles(diff.topics?.before))}</p><p>建议：${escape(titles(diff.topics?.after))}</p></section>
        ${questions.length ? `<section><h3>澄清问题</h3><ol>${questions.map(question => `<li>${escape(question.question || "")}</li>`).join("")}</ol></section>` : ""}
        ${diff.recommendation?.after?.reason ? `<section><h3>推荐（仅建议，不会自动选择）</h3><p>${escape(diff.recommendation.after.reason)}</p></section>` : ""}
        ${list(diff.search_queries).length ? `<section><h3>检索建议 · 尚未执行</h3>${stringList(diff.search_queries)}</section>` : ""}
        ${diff.revision_note ? `<section><h3>修订说明</h3><p>${escape(diff.revision_note)}</p></section>` : ""}
        ${bound.length ? `<section><h3>绑定阅读笔记（${bound.length}）</h3>${bound.map(note => `<p><strong>${escape(note.note_id)}</strong> · ${escape(note.relation)} · ${sourceVerification(note.level)} · 定位：${escape(note.locator || "未记录")} · 笔记 SHA256：${escape(String(note.note_sha256 || "").slice(0, 20))}…<br>${escape(declaredFingerprintText(note))}</p>`).join("")}</section>` : ""}
      </div>
      <label for="direction-review-reason">审阅意见（放弃时保存）<textarea id="direction-review-reason" maxlength="2000" rows="3" data-proposal-id="${escape(pending.id)}" placeholder="记录证据缺口、定义错误或需要收窄的范围。">${escape(directionReviewDrafts[`${project.id}:${pending.id}`] || "")}</textarea></label>
      <div class="theory-actions"><button type="button" class="button button-primary" data-action="direction-accept" data-proposal-id="${escape(pending.id)}" ${stale ? "disabled" : ""}>${icon("check")}接受并应用修订</button><button type="button" class="button button-secondary" data-action="direction-reject" data-proposal-id="${escape(pending.id)}">放弃本次修订</button></div>
      <details class="theory-history"><summary>查看本次修订的输入与旧地图身份 ${icon("chevron")}</summary><p>上下文 SHA256：${escape(pending.context_sha256 || "未记录")}</p><p>旧方向地图 SHA256：${escape(pending.base_map_sha256 || "未记录")}</p><p>模型输入 SHA256：${escape(pending.input_sha256 || "未记录")}</p><p>提醒：接受会归档旧方向地图；推荐仍不是你的选择，字节/哈希一致也不构成科学核验。</p></details>
    </section>`;
  }
  async function performDirectionProposal(action, button) {
    if (!state.project || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    const projectId = state.project.id, proposalId = button.dataset.proposalId;
    const pending = state.project.workflow?.pending_proposal;
    if (!pending || pending.id !== proposalId) { toast("待确认修订已变化，请刷新后重试。", true); return; }
    if (action === "accept" && state.project.workflow?.pending_proposal_stale === true) { toast("上下文已变化，需重新生成；接受已禁用，可放弃本次修订。", true); return; }
    state.mutating = true;
    const done = busy(button, action === "accept" ? "正在应用修订" : "正在放弃修订");
    syncMutationControls();
    try {
      const endpoint = action === "accept"
        ? `/api/projects/${encodeURIComponent(projectId)}/direction/proposals/${encodeURIComponent(proposalId)}/accept`
        : `/api/projects/${encodeURIComponent(projectId)}/direction/proposals/${encodeURIComponent(proposalId)}/reject`;
      const body = action === "accept" ? {} : { reason: $("#direction-review-reason")?.value.trim() || "" };
      const result = await api(endpoint, { method: "POST", body: JSON.stringify(body) });
      if (state.project?.id !== projectId) return;
      state.project = result.project || result;
      delete directionReviewDrafts[`${projectId}:${proposalId}`];
      delete state.answerDrafts[projectId];
      delete state.materialDrafts[projectId];
      delete state.reasonDrafts[projectId];
      renderProject();
      await refreshProjects(false);
      message($("#global-message"), "");
      toast(action === "accept"
        ? "已接受并应用修订；旧方向已归档，推荐仍不是你的选择。"
        : "已放弃本次修订；当前方向地图和你的选择保持不变。", false);
    } catch (error) {
      try {
        const latest = await api(`/api/projects/${encodeURIComponent(projectId)}`);
        if (state.project?.id === projectId) { state.project = latest.project || latest; renderProject(); }
      } catch { /* Keep the last saved project. */ }
      message($("#global-message"), error.message);
      toast(error.message, true);
    } finally {
      state.mutating = false;
      done();
      syncMutationControls();
      await refreshModelStatus();
    }
  }
  function stringList(values, ordered = false) {
    const items = list(values).filter(value => value !== null && value !== "");
    if (!items.length) return '<p>暂未确定，需进一步补充。</p>';
    const tag = ordered ? "ol" : "ul";
    return `<${tag}>${items.map(value => `<li>${escape(value)}</li>`).join("")}</${tag}>`;
  }
  function sourceVerification(value) { return { unverified: "待核实", metadata_checked: "已核对书目信息", abstract_checked: "已核对摘要", fulltext_checked: "已核对相关正文" }[value] || "待核实"; }
  function declaredScopeLabel(value) { return { user_declared_fulltext_file: "用户声明为全文文件", user_declared_metadata: "用户声明为元数据" }[value] || "未声明范围"; }
  function declaredFingerprint(item) {
    if (!item || typeof item !== "object") return null;
    const nested = item.source_fingerprint && typeof item.source_fingerprint === "object" ? item.source_fingerprint : {};
    const version = item.source_version || nested.source_version;
    const sha256 = item.source_sha256 || nested.source_sha256;
    const scope = item.source_sha256_scope || nested.source_sha256_scope;
    const caveat = item.source_fingerprint_caveat || nested.caveat;
    if (!(typeof version === "string" && version.trim() && typeof sha256 === "string" && /^[0-9a-f]{64}$/.test(sha256))) return null;
    if (!["user_declared_fulltext_file", "user_declared_metadata"].includes(scope)) return null;
    return { version: version.trim(), sha256, scope, caveat: typeof caveat === "string" && caveat.trim() ? caveat : "用户声明的版本/文件哈希；程序没有读取/认证原文，不证明内容真实性、版本正确性或科学结论。" };
  }
  function declaredFingerprintText(item) {
    if (item?.document_anchor) return `${inspectDocumentAnchor(item.document_anchor).available ? "已定位到导入文字" : "已保存导入文字定位，当前定位待核对"}；文件与题录对应由用户确认，不能认证出版物或研究结论。`;
    const fingerprint = declaredFingerprint(item);
    if (!fingerprint) return "未登记原文版本/指纹（程序未读取/认证原文）";
    return `用户声明原文版本：${fingerprint.version}；声明文件 SHA256（${declaredScopeLabel(fingerprint.scope)}）：${fingerprint.sha256}；${fingerprint.caveat}`;
  }
  function renderSource(source, notes = [], runId = null) {
    const url = safeUrl(source.url);
    const title = url ? `<a href="${url}" class="source-title" target="_blank" rel="noopener noreferrer">${escape(source.title)}</a>` : `<span class="source-title">${escape(source.title)}</span>`;
    const authors = text(source.authors);
    const localSourceId = source.source_id || source.id;
    const sourceRunId = runId || source.run_id;
    const sourceNotes = list(notes).filter(note => note && note.source_id === localSourceId && (sourceRunId ? note.run_id === sourceRunId : !note.run_id));
    const excerpt = sourceNotes.length ? `<div class="source-excerpts"><span class="source-excerpt-label">已记录阅读摘录 · 优先阅读</span>${sourceNotes.map(note => `<blockquote>${note.document_anchor ? `<p class="source-document-quote">${escape(note.document_anchor.quote)}</p><p class="source-note-explanation"><strong>阅读解释：</strong>${escape(note.content)}</p>${renderDocumentAnchorLink(note.document_anchor)}` : `<p>${escape(note.content)}</p>`}<footer>${sourceVerification(note.level)} · ${note.origin === "curated_example" ? "公开样例材料；不是用户阅读确认" : "用户确认"} · 位置：${escape(note.locator || "未记录")}</footer></blockquote>`).join("")}</div>` : '<p class="source-no-excerpt">尚无已记录阅读摘录；题录不等同全文证据</p>';
    const relation = { supports: "支持", limits: "限制", background: "背景", unverified_lead: "待核实线索" }[source.relation] || null;
    const unbound = relation && ["支持", "限制"].includes(relation) && !sourceNotes.length ? '<p class="source-unbound">未绑定阅读笔记</p>' : "";
    const sample = source.origin === "curated_example" || sourceNotes.some(note => note.origin === "curated_example") ? '<span class="source-sample">公开样例材料；不是用户阅读确认</span>' : "";
    return `<article class="source-item source-item-excerpt-first">${excerpt}${sample}<div class="source-heading">${title}</div><div class="source-meta"><span>${escape(authors || "作者信息未提供")}${source.year_or_version ? " · " : ""}${escape(source.year_or_version)}</span><span class="source-verification ${source.verification === "unverified" ? "unverified" : ""}">${sourceVerification(source.verification)}</span></div>${relation ? `<p class="source-relation">关系：${escape(relation)}</p>` : ""}${unbound}<p class="source-metadata-caveat">题录信息不等同全文证据。</p><div class="source-scope"><span>核对位置：${escape(source.locator || "尚未记录")}</span><span>核对日期：${source.checked_at ? `<time datetime="${escape(source.checked_at)}">${escape(date(source.checked_at, true))}</time>` : "尚未核对"}</span></div>${source.abstract ? `<details class="returned-abstract"><summary>接口返回的摘要 · 不自动标记为已读 ${icon("chevron")}</summary><p>${escape(source.abstract)}</p></details>` : ""}</article>`;
  }
  function renderSources(map) {
    const sources = list(map.sources), notes = list(state.project?.reading_notes);
    return `<section class="panel sources-panel"><span class="section-kicker">SOURCES & EVIDENCE</span><h3>来源记录与阅读范围</h3><p class="sources-description">${isQwenMap(map) ? "千问可依据简报、补充材料、真实检索题录与用户确认的阅读摘录修订候选。模型不会自动读取全文；题录核对、阅读记录和论断支持分别留存，仍需人工审查。" : map.provenance?.live_search_performed ? "按方向地图展示实际取得的来源与核对范围；内容仍需人工审查。" : "生成这些候选时未执行检索。下列来源来自此前材料；本项目后续的独立检索见文献工作台，阅读范围按来源记录展示。"}</p>${sources.length ? sources.map(source => renderSource(source, notes, source.run_id || null)).join("") : '<p class="sources-description">当前方向没有可引用的来源。请先检索、阅读并核实文献依据。</p>'}</section>`;
  }
  function renderEvidence(topic, map) {
    const evidence = list(topic.evidence);
    if (!evidence.length) return '<p>尚未建立可核查的文献支持。</p>';
    return evidence.map(entry => {
      const source = list(map.sources).find(item => item.id === entry.source_id);
      const relation = { supports: "支持", limits: "限制", background: "背景", unverified_lead: "待核实线索" }[entry.relation] || "待审查";
      const url = source && safeUrl(source.url);
      const snapshot = entry.note_snapshot && typeof entry.note_snapshot === "object" ? entry.note_snapshot : null;
      const unbound = !snapshot && ["supports", "limits"].includes(entry.relation);
      const unboundNotice = unbound ? '<p class="evidence-caution"><strong>历史关联 · 未绑定阅读笔记</strong>。原始声明予以保留，不等于已核验证据；重新生成时必须绑定已确认阅读笔记。</p>' : "";
      const liveNote = list(state.project?.reading_notes).find(note => note && note.id === (snapshot?.note_id || entry.note_id));
      const excerpt = typeof snapshot?.content === "string" ? snapshot.content : typeof liveNote?.content === "string" ? liveNote.content : "";
      const anchor = snapshot?.document_anchor || liveNote?.document_anchor;
      const changed = !!snapshot && !!liveNote && ((typeof snapshot.content === "string" && snapshot.content !== liveNote.content) || !sameDocumentAnchor(snapshot.document_anchor, liveNote.document_anchor));
      const noteBlock = snapshot || liveNote ? `<div class="evidence-note"><p><strong>${snapshot ? "已绑定用户确认阅读笔记" : "当前笔记可查 · 未保存校验快照"}</strong> · ${sourceVerification(snapshot?.level || liveNote?.level)} · 阅读定位：${escape(snapshot?.locator || liveNote?.locator || "未记录")}</p>${changed ? '<p class="evidence-context-changed">旧上下文快照 · 当前笔记或定位已变化，请重新核对这条候选判断。</p>' : ""}${anchor ? `<div class="evidence-document-quote"><strong>原文摘录</strong><blockquote>${escape(anchor.quote)}</blockquote>${renderDocumentAnchorLink(anchor)}</div>` : ""}${excerpt ? `<p class="evidence-excerpt">${anchor ? '<strong>阅读解释</strong><br>' : ""}${escape(excerpt.slice(0, 600))}${excerpt.length > 600 ? "…" : ""}</p>` : '<p class="evidence-excerpt">当前项目阅读记录中未找到该笔记原文；快照仍保留哈希与定位。</p>'}<small>note_id：${escape(snapshot?.note_id || liveNote?.id || "未记录")} · 笔记 SHA256：${escape(snapshot?.note_sha256 || "未记录")} · 内容 SHA256：${escape(snapshot?.content_sha256 || "未记录")}${snapshot?.checked_at ? ` · 核对时间：${escape(date(snapshot.checked_at, true))}` : ""}</small><p class="evidence-fingerprint">${escape(declaredFingerprintText(snapshot || liveNote))}</p><p class="evidence-caution">${escape(snapshot?.caveat || "笔记快照不是程序核验，也不证明论断与摘录相符。")}</p></div>` : "";
      const scope = snapshot ? `阅读定位：${escape(snapshot.locator || "未记录")}` : `位置：${escape(entry.locator || source.locator || "尚未记录")}`;
      return `<div class="evidence-entry"><p class="evidence-line"><strong>${escape(relation)}</strong> · ${url ? `<a href="${url}" target="_blank" rel="noopener noreferrer">${escape(source.title)} ↗</a>` : escape(source?.title || entry.source_id)}<br>${escape(entry.claim)}</p>${unboundNotice}${source ? `<p class="evidence-scope">${sourceVerification(source.verification)} · ${scope} · 核对：${escape(source.checked_at ? date(source.checked_at, true) : "尚未核对")}</p>` : '<p class="evidence-scope">关联来源暂不可用，请核查原始记录。</p>'}${noteBlock}</div>`;
    }).join("");
  }
  function renderDirections(map) {
    const topics = list(map.topics);
    const recommendation = map.recommendation || {};
    const recommended = topics.find(topic => topic.id === recommendation.topic_id);
    const reason = state.reasonDrafts[state.project?.id] || "";
    const genLabel = mapGeneratorLabel(map);
    const providerLabel = activeProviderName();
    return `<div class="workflow-link"><div><strong>先核查文献，再决定方向。</strong><p>${genLabel ? `当前候选由 ${escape(genLabel)} 生成，内容与潜在切入点仍需人工审查。` : `当前候选由本地模板整理，可选择使用 ${escape(providerLabel)} 重新生成。`}公开题录检索可帮助你找到阅读入口。</p></div><button type="button" class="button button-secondary" data-action="literature">${icon("book")}先核查文献</button></div>${recommended ? `<div class="recommendation"><span>${icon("sparkles")}</span><div><strong>优先参考：${escape(recommended.title)}</strong><p>${escape(recommendation.reason)}</p><small>推荐供你比较，最终方向由你选择。</small></div></div>` : ""}<details class="panel selection-reason"><summary>记录你为什么选择一个方向 <span>选填</span>${icon("chevron")}</summary><label for="selection-reason">选择理由</label><textarea id="selection-reason" maxlength="1000" placeholder="例如：已有相关数据，首轮验证成本可控；仍需要核对……">${escape(reason)}</textarea><p>点击任一“选择这个方向”后，这段理由会和你的选择一起保存。最多 1000 字。</p></details><div class="direction-head"><h3>${topics.length} 个可以比较的方向</h3><span>${genLabel ? `${escape(genLabel)}生成 · 待审查` : "本地模板 · 待审查"}</span></div>${topics.map((topic, index) => renderTopic(topic, index, map)).join("")}${map.next_action ? `<div class="next-action">${icon("compass")}<span>${escape(map.next_action)}</span></div>` : ""}${renderSources(map)}`;
  }
  function renderGenerationPanel(map) {
    const model = state.status?.model || {};
    const providerLabel = activeProviderName();
    const serviceLabel = activeServiceName();
    const genLabel = mapGeneratorLabel(map);
    const disabled = !model.configured || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy();
    const workflow = state.project?.workflow || {};
    const failure = workflow.state === "failed" ? `<div class="message is-error workflow-failure" role="alert"><strong>这一步尚未完成，当前输入与已有候选已保留。</strong><p>${escape(typeof workflow.last_error === "string" ? workflow.last_error : workflow.last_error?.message || workflow.last_error?.summary || "模型调用或输出校验未完成，请重试。")}</p></div>` : "";
    const material = state.materialDrafts[state.project?.id] ?? (workflow.state === "failed" ? list(workflow.provided_materials).at(-1)?.content : "") ?? "";
    const configError = model.configuration_error ? `<p class="model-config-note">${escape(model.configuration_error)}</p>` : "";
    const configAction = !state.status?.cloud_demo ? `<button type="button" class="button button-secondary" data-action="open-model-config">${icon("cpu")}${model.configured ? "切换模型 / 更新密钥" : "配置 DeepSeek / API Key"}</button>` : "";
    const panel = `<section class="panel model-generation-panel" id="model-generation-panel" aria-labelledby="model-generation-title"><div class="model-generation-head"><div><span class="section-kicker">SKILL GUIDED WORKFLOW</span><h3 id="model-generation-title">按研究进展，判断下一步。</h3></div><span class="stage-pill ${model.state === "verified" ? "mint" : ""}">${escape(modelStateLabel())}</span></div>${failure}<p class="generation-origin">本项目当前候选：<strong>${list(map.topics).length ? (genLabel ? `${escape(genLabel)}生成` : "本地模板") : "尚未生成"}</strong>。</p><p>点击后会把当前简报、澄清回答、补充材料、真实检索题录和用户确认的笔记/摘录发送至${escape(serviceLabel)}（不会自动发送上传的整篇原文），发起一次模型请求并消耗 API 额度。Skill 规则决定继续澄清或返回候选，选题始终由你决定。</p>${configError}${!model.configured ? '<p class="model-config-note">点击下方「配置 DeepSeek / API Key」即可在网页中直接填写密钥（仅保存在本机 <code>webapp/.env</code>，不向页面回显）。</p>' : `<p class="model-config-note">当前模型：${escape(providerLabel)} · <code>${escape(model.model || providerLabel)}</code>。${model.state === "error" ? "最近调用未成功，可核对 API Key 或模型配置；已有候选仍保留。" : model.state === "verified" ? "配置已通过最近一次实际调用；每次生成均需手动发起。" : "已保存本机配置，尚未通过实际调用验证。"}</p>`}<div class="model-generation-actions"><button type="button" class="button button-primary" data-action="advance" ${disabled ? "disabled" : ""}>${state.generating ? `<span class="spinner" aria-hidden="true"></span>${escape(providerLabel)}正在生成` : `${icon("sparkles")}用 ${escape(providerLabel)} 生成方向`}</button>${configAction}<button type="button" class="button button-secondary" data-action="refresh-model-status">刷新状态</button><span>刷新状态不会调用模型</span></div><details class="material-revision"><summary>补充资料后修订 ${icon("chevron")}</summary><form id="material-form"><label for="revision-material">补充背景、约束或阅读发现</label><textarea id="revision-material" name="material" required maxlength="6000" placeholder="例如：我已读到某篇论文的某节，发现原方案已有类似工作；希望把首轮验证改为……">${escape(material)}</textarea><p>资料会保存到项目。提交时连同当前简报、题录和已确认的阅读摘录发给${escape(serviceLabel)}，消耗 API 额度。</p><button type="submit" class="button button-secondary" ${disabled ? "disabled" : ""}>保存资料并请 ${escape(providerLabel)} 修订</button></form></details></section>`;
    return !model.configured && workflow.state !== "failed"
      ? `<details class="panel model-gate"><summary class="model-disclosure"><span>${icon("sparkles")}<strong>AI 辅助（DeepSeek / 千问）</strong><small>点击展开并填写 API Key</small></span>${icon("chevron")}</summary>${panel}</details>`
      : panel;
  }
  function renderTopic(topic, index, map) {
    const recommended = topic.id === map.recommendation?.topic_id;
    const selected = topic.id === map.selected_topic_id;
    const validation = topic.first_validation || {};
    return `<article class="panel topic-card ${recommended ? "is-recommended" : ""} ${selected ? "is-selected" : ""}"><div class="topic-top"><span class="topic-index">DIRECTION ${String(index + 1).padStart(2, "0")}</span><div class="topic-badges">${recommended ? '<span class="badge-recommended">优先参考</span>' : ""}${selected ? '<span class="badge-selected">你已选择</span>' : ""}</div></div><h3>${escape(topic.title)}</h3><p class="topic-question">${escape(topic.question)}</p><div class="topic-difference"><strong>潜在切入点 · 待审查</strong><p>${escape(topic.potential_difference)}</p></div><div class="topic-info"><div><strong>首轮验证</strong><p>${escape(list(validation.steps)[0] || "需进一步明确验证步骤")}</p></div><div><strong>资源与约束</strong><p>${line(topic.resources) || "需进一步明确"}</p></div></div><details class="topic-details"><summary>展开依据、验证与风险 ${icon("chevron")}</summary><div class="topic-detail-grid"><div class="detail-block"><h4>已有工作</h4>${stringList(topic.known_work)}</div><div class="detail-block"><h4>文献关联</h4>${renderEvidence(topic, map)}</div><div class="detail-block"><h4>验证步骤</h4>${stringList(validation.steps, true)}</div><div class="detail-block"><h4>基线与判断方式</h4><p>${escape(validation.baseline)}</p>${stringList(validation.metrics)}<p>${escape(validation.success_signal)}</p></div><div class="detail-block"><h4>停止条件</h4>${stringList(topic.stop_conditions)}</div><div class="detail-block"><h4>风险与开放问题</h4>${stringList([...list(topic.risks), ...list(topic.open_questions)])}</div>${recommended && list(map.recommendation?.would_change_if).length ? `<div class="detail-block"><h4>何时改变推荐</h4>${stringList(map.recommendation.would_change_if)}</div>` : ""}</div></details><div class="topic-actions"><span>${topic.readiness === "ready_to_plan" ? "可形成首轮计划，依据仍需审查" : "暂定方向，需要继续澄清"}</span><button type="button" class="button ${recommended ? "button-primary" : "button-secondary"}" data-action="select" data-topic-id="${escape(topic.id)}">选择这个方向 ${icon("arrow-right")}</button></div></article>`;
  }
  function renderPlan(map) {
    const topic = list(map.topics).find(item => item.id === map.selected_topic_id);
    if (!topic) return '<div class="message is-error">选题记录暂时无法读取，请重新打开此项目。</div>';
    const validation = topic.first_validation || {};
    return `<section class="panel plan-panel"><div class="plan-selected-label">${icon("check")}你已选择方向 · 首轮计划草案</div><h2>${escape(topic.title)}</h2><p class="plan-question">${escape(topic.question)}</p><div class="plan-section"><h3>你的选择理由</h3><p>${escape(map.intake?.known?.selection_reason || "你未填写额外选择理由。")}</p><p class="selection-basis">选择依据已留在研究记录。</p></div><div class="plan-section"><h3>此方向的文献关联</h3>${renderEvidence(topic, map)}</div><div class="plan-section"><h3>首轮验证步骤</h3>${stringList(validation.steps, true)}</div><div class="plan-grid"><div class="plan-section"><h3>对照基线</h3><p>${escape(validation.baseline)}</p></div><div class="plan-section"><h3>判断方式</h3>${stringList(validation.metrics)}<p>${escape(validation.success_signal)}</p></div><div class="plan-section"><h3>需要准备</h3>${stringList(topic.resources)}</div><div class="plan-section"><h3>何时停下来</h3>${stringList(topic.stop_conditions)}</div></div><div class="plan-section"><h3>保留的风险与问题</h3>${stringList([...list(topic.risks), ...list(topic.open_questions)])}</div><div class="plan-warning">这是首轮研究计划草案。潜在贡献与文献支持仍需核实；新实验是否实际执行，以实验工作台中的独立运行记录为准。</div><div class="plan-actions"><button class="button button-primary" type="button" data-action="experiments">${icon("cpu")}进入实验工作台</button><button class="button button-secondary" type="button" data-action="open-reproducibility-audit">${icon("shield")}NeurIPS / ICML 可复现性审计</button><button class="button button-secondary" type="button" data-action="download-decision-package-tex">${icon("download")}导出 LaTeX 立项包 (.tex)</button><button class="button button-secondary" type="button" data-action="download-reproducibility-tex">${icon("download")}导出 LaTeX 复现声明 (.tex)</button><button class="button button-secondary" type="button" data-action="download-plan">${icon("download")}导出计划草案</button><button class="button button-secondary" type="button" data-action="download-decision-package">${icon("download")}导出研究决策包 (.md)</button><button class="button button-secondary" type="button" data-action="download-json">导出完整研究记录</button><button class="button button-secondary" type="button" data-action="literature">继续核查文献</button></div><div class="plan-review"><span>你的选择与依据已加入研究记录</span><button class="text-button" type="button" data-action="reopen">重新比较方向</button></div></section>${renderSources(map)}`;
  }
  function renderReferenceImport(project) {
    let draft = referenceDrafts[project.id];
    if (draft === undefined) { try { draft = localStorage.getItem(`yanzheng.referenceDraft.${project.id}`) || ""; } catch { draft = ""; } }
    return `<section class="panel reference-import" aria-labelledby="reference-import-title"><span class="section-kicker">START WITH A PAPER</span><h2 id="reference-import-title">从一篇论文开始</h2><p>粘贴 DOI、arXiv 编号或官方链接。导入后打开原文、确认阅读位置，把发现留在项目里。</p>
      <form id="reference-import-form"><label for="reference-input">DOI / arXiv 编号或链接</label><div class="reference-import-row"><input id="reference-input" name="reference" required maxlength="300" value="${escape(draft)}" placeholder="例如 10.1137/090771806 或 arxiv.org/abs/0909.4061v2"><button type="submit" class="button button-primary">导入这篇文献</button></div><p class="reference-import-note">取得 Crossref / arXiv 官方题录与版本，不下载全文或调用模型。阅读状态由你确认。</p><div id="reference-import-message" class="message" role="alert" hidden></div></form></section>`;
  }
  function renderImportedMetadata(source, record, projectId) {
    const facts = source.import_metadata;
    if (!facts) return "";
    return `<div class="imported-metadata"><strong>精确导入 · ${escape(text(source.versions) || source.identifiers?.doi || "官方题录")}</strong><p>取得时间：${escape(date(facts.retrieved_at, true))}。原文位置与阅读结论需你核对。</p>${source.abstract ? `<button type="button" class="text-button" data-action="prepare-abstract-note" data-project-id="${escape(projectId)}" data-run-id="${escape(record.id)}" data-source-id="${escape(source.id)}">将接口摘要放入待核对草稿 ${icon("arrow-right")}</button>` : ""}<details><summary>题录版本与指纹</summary><p>${escape(facts.caveat)}</p><code>${escape(facts.response_sha256)}</code></details></div>`;
  }
  async function importReference(form) {
    if (!state.project || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    const project = state.project, token = state.opening, reference = $("#reference-input").value.trim();
    referenceDrafts[project.id] = reference;
    state.literatureBusy = true;
    const done = busy($("button[type=submit]", form), "正在核对官方题录");
    syncMutationControls();
    let failure = "";
    try {
      const result = await api(`/api/projects/${encodeURIComponent(project.id)}/literature-import`, { method: "POST", body: JSON.stringify({ reference }) });
      if (token !== state.opening || state.project?.id !== project.id) return;
      state.project = result.project;
      if (result.import_status === "success") {
        delete referenceDrafts[project.id];
        try { localStorage.removeItem(`yanzheng.referenceDraft.${project.id}`); } catch { /* Optional draft. */ }
      }
      renderProject(); await refreshProjects();
      toast(result.import_status === "success" ? result.duplicate ? "这篇文献已在项目中，已复用原导入记录。" : "官方题录已导入，接下来核对原文并保存阅读笔记。" : "导入未取得有效题录；实际失败或未命中记录已保存。", result.import_status !== "success");
    } catch (error) { failure = error.message; toast(failure, true); }
    finally {
      state.literatureBusy = false; done();
      if (state.view === "literature" && token === state.opening && state.project?.id === project.id) {
        renderLiterature(); if (failure) message($("#reference-import-message"), failure);
      }
      syncMutationControls();
    }
  }
  function prepareAbstractNote(button) {
    const project = state.project;
    if (!project || button.dataset.projectId !== project.id || state.mutating || state.literatureBusy) return;
    const run = list(project.literature_searches).find(item => item.id === button.dataset.runId);
    const source = list(run?.sources).find(item => item.id === button.dataset.sourceId);
    if (!source?.abstract) return;
    const key = `${project.id}:${run.id}:${source.id}`, previous = state.readingDrafts[key];
    if (previous?.content?.trim()) { toast("已有未提交的阅读草稿，已保留；可在下方继续核对。"); }
    else state.readingDrafts[key] = { level: "abstract_checked", locator: `${text(source.versions)} 摘要`.trim(), content: source.abstract, confirmed: false };
    renderLiterature();
    const editor = $(`.reading-note-form[data-run-id="${run.id}"][data-source-id="${source.id}"]`);
    if (editor) { editor.closest("details").open = true; editor.querySelector('[name="content"]').focus(); }
    toast("摘要只是待核对草稿，请实际阅读后勾选确认；尚未保存为阅读记录。");
  }
  function renderLiteratureOverview(project) {
    const facts = researchProgress(project), records = facts.runs.reduce((n, run) => n + list(run.sources).length, 0);
    const ownNotes = facts.notes, curated = list(project.reading_notes).filter(note => note.origin === "curated_example").length;
    return `<div class="literature-overview" aria-label="本研究阅读进度"><div><strong>${records}</strong><span>题录记录</span></div><div><strong>${ownNotes.length}</strong><span>已确认阅读笔记</span></div><p>${ownNotes.length ? "下一步：把阅读发现带回方向比较，核对它支持或限制了什么。" : records ? "下一步：打开一篇原文，记录阅读位置与自己的发现。" : "先导入已知论文，或展开下方关键词检索寻找线索。"}${curated ? `另有 ${curated} 条公开案例预置笔记，不计入你的阅读确认。` : ""}</p></div>`;
  }
  function renderLiterature() {
    const target = $("#literature-content");
    if (!state.projects.length) { target.innerHTML = empty("book", "先给论文一个研究归属", "创建研究后，题录、阅读位置与笔记会保存在同一项目里。"); return; }
    const project = state.project;
    const picker = `<label class="project-picker" for="literature-project">当前研究项目<select id="literature-project"><option value="">请选择研究项目</option>${state.projects.map(item => `<option value="${escape(item.id)}" ${item.id === project?.id ? "selected" : ""}>${escape(item.title)}</option>`).join("")}</select></label>`;
    if (!project) { target.innerHTML = `${picker}${empty("book", "继续哪一项研究的阅读？", "从上方选择项目，查看已保存论文或添加新的阅读记录。", false)}`; return; }
    const queries = list(project.workflow?.suggested_queries).map(item => typeof item === "string" ? item : item?.query).filter(Boolean);
    const draft = state.literatureDrafts[project.id] || { query: queries[0] || "", provider: "crossref", limit: 5 };
    const searches = list(project.literature_searches), notes = list(project.reading_notes), facts = researchProgress(project);
    const revisable = project.stage !== "topic_selected" && state.status?.model?.configured;
    const searchForm = `<details class="panel literature-search-tools" ${searches.length ? "" : "open"}><summary>还没有确定的论文？按关键词寻找 ${icon("chevron")}</summary><section class="literature-form-panel"><h2>寻找相关论文</h2><p class="literature-disclosure">查询发送到所选公开题录服务，请勿填入私密资料。每次执行一个查询，不调用模型。</p><form id="literature-form"><label class="field-label" for="literature-query">公开检索词 <span>最多 300 字</span></label><input id="literature-query" name="query" type="text" required maxlength="300" value="${escape(draft.query)}" placeholder="例如：randomized singular value decomposition" autocomplete="off">${queries.length ? `<div class="literature-samples query-suggestions"><span>根据研究建议 · 点击填入</span>${queries.map(query => `<button type="button" class="sample-chip" data-literature-sample="${escape(query.slice(0, 300))}">${escape(query)}</button>`).join("")}</div>` : ""}<div class="literature-samples"><span>公开示例</span><button type="button" class="sample-chip" data-literature-sample="randomized singular value decomposition">随机低秩逼近</button><button type="button" class="sample-chip" data-literature-sample="retrieval augmented generation citation accuracy">AI 引用准确性</button></div><div class="literature-form-bottom"><label for="literature-provider">题录服务<select id="literature-provider" name="provider"><option value="crossref" ${draft.provider === "crossref" ? "selected" : ""}>Crossref</option><option value="arxiv" ${draft.provider === "arxiv" ? "selected" : ""}>arXiv</option></select></label><label for="literature-limit">最多返回<select id="literature-limit" name="limit">${[1, 2, 3, 4, 5].map(number => `<option value="${number}" ${Number(draft.limit) === number ? "selected" : ""}>${number} 条</option>`).join("")}</select></label><button type="submit" class="button button-secondary" ${state.literatureBusy ? "disabled" : ""}>${state.literatureBusy ? '<span class="spinner" aria-hidden="true"></span>正在检索' : `${icon("book")}检索题录`}</button></div><div class="idea-search-action"><button type="button" class="text-button" data-action="search-idea" ${state.literatureBusy ? "disabled" : ""}>使用研究想法查询</button><span>先使用框内查询；留空时使用首条建议或研究想法</span></div><div id="literature-message" class="message" role="alert" hidden></div></form></section></details>`;
    const revision = searches.length ? `<div class="workflow-link literature-revise"><div><strong>把阅读发现带回候选方向</strong><p>${facts.notes.length} 条已确认笔记可供核对。${project.stage === "topic_selected" ? "请先返回研究页重新比较，再请求修订。" : "修订将把简报、资料、题录与已确认笔记/摘录发送至百炼，调用模型并消耗额度；上传文件不会整篇自动发送，结果由你审阅。"}</p></div><button type="button" class="button button-secondary" data-action="revise-from-literature" ${revisable ? "" : "disabled"}>依据资料修订方向</button></div>` : "";
    target.innerHTML = `<div class="literature-toolbar">${picker}<button type="button" class="button button-secondary" data-action="return-research">${icon("arrow-left")}${project.stage === "topic_selected" ? "查看计划草案" : project.stage === "directions_ready" ? "返回方向比较" : "返回当前研究"}</button></div>${renderLiteratureOverview(project)}${renderReferenceImport(project)}${searchForm}${revision}<div class="direction-head"><h3>${searches.length} 轮检索与导入记录</h3><span>${notes.length} 条阅读记录</span></div><p class="literature-record-note">题录用于找到原文；笔记保存你实际读过的范围和判断，论断是否成立仍需核查。</p>${searches.length ? [...searches].reverse().map(record => renderSearchRun(record, project.id)).join("") : '<div class="empty-state small-empty"><h2>你的第一篇阅读记录，从这里开始</h2><p>导入论文后，打开原文并展开“记录我读过的内容”，保存位置与发现。无结果与失败也会留下记录。</p></div>'}`;
    syncMutationControls();
  }
  function documentKey(projectId, runId, sourceId) { return `${projectId}:${runId}:${sourceId}`; }
  function documentContext(project, runId, sourceId) {
    const documents = list(project?.paper_documents).filter(doc => doc.run_id === runId && doc.source_id === sourceId);
    const key = documentKey(project?.id, runId, sourceId);
    const view = documentViews[key] || { documentId: documents[0]?.id, page: 1, query: "", matchIndex: -1 };
    return { documents, key, view, document: documents.find(doc => doc.id === view.documentId) || documents[0] };
  }
  function inspectDocumentAnchor(anchor, project = state.project, binding = null) {
    if (!anchor || typeof anchor !== "object") return { available: false, reason: "这条笔记未保存文件内定位。" };
    if (typeof anchor.document_id !== "string" || !anchor.document_id || !Number.isInteger(anchor.page) || anchor.page < 1 || !/^[a-f0-9]{64}$/.test(anchor.file_sha256 || "") || !/^[a-f0-9]{64}$/.test(anchor.page_sha256 || "")) return { available: false, reason: "原文定位缺少有效文档、页码或指纹，请重新核对。" };
    const doc = list(project?.paper_documents).find(item => item.id === anchor.document_id);
    if (!doc) return { available: false, reason: "定位对应的文档不在当前项目中；请核对备份或重新上传原件。" };
    if (binding && (doc.run_id !== binding.run_id || doc.source_id !== binding.source_id)) return { available: false, reason: "定位与当前题录不一致，请重新选择对应文件中的摘录。" };
    const page = list(doc.pages).find(item => item.number === anchor.page);
    if (!page || typeof page.text !== "string") return { available: false, reason: "定位页的文字快照不可用，不能精确跳转。" };
    if (anchor.file_sha256 !== doc.file_sha256 || anchor.page_sha256 !== page.text_sha256) return { available: false, reason: "文档或页指纹已变化，这是旧定位；请重新核对。" };
    const points = Array.from(page.text);
    if (!Number.isInteger(anchor.start) || !Number.isInteger(anchor.end) || anchor.start < 0 || anchor.end <= anchor.start || anchor.end > points.length || typeof anchor.quote !== "string" || !anchor.quote.trim() || Array.from(anchor.quote).length > 4000 || points.slice(anchor.start, anchor.end).join("") !== anchor.quote) return { available: false, reason: "摘录与保存页的字符范围不一致，不能高亮为准确定位。" };
    return { available: true, document: doc, page, anchor };
  }
  function sameDocumentAnchor(left, right) { return ["document_id", "page", "start", "end", "quote", "file_sha256", "page_sha256"].every(key => left?.[key] === right?.[key]); }
  function documentOriginalStatus(doc, project = state.project) {
    if (doc?.original_available === true) return "available";
    if (doc?.original_available === false) return "missing";
    return doc?.backup_restore || project?.backup_restore ? "snapshot_unknown" : "unknown";
  }
  function renderDocumentAnchorLink(anchor, project = state.project) {
    if (!anchor) return "";
    const checked = inspectDocumentAnchor(anchor, project);
    return checked.available ? `<button type="button" class="text-button document-anchor-link" data-action="document-anchor-open" data-project-id="${escape(project?.id)}" data-anchor="${escape(JSON.stringify(anchor))}">查看原文 · 第 ${Number(anchor.page)} 页 ${icon("arrow-right")}</button>${["missing", "snapshot_unknown"].includes(documentOriginalStatus(checked.document, project)) ? '<p class="document-anchor-caveat">可定位保存的文字快照；本机原件缺失或尚未确认，未重新提取核验。</p>' : ""}` : `<p class="document-anchor-caveat">${escape(checked.reason)}</p>`;
  }
  function renderDocumentText(value, highlight) {
    const points = Array.from(value || "");
    if (!highlight || !Number.isInteger(highlight.start) || !Number.isInteger(highlight.end) || highlight.start < 0 || highlight.end <= highlight.start || highlight.end > points.length || (highlight.quote !== undefined && points.slice(highlight.start, highlight.end).join("") !== highlight.quote)) return escape(value);
    return `${escape(points.slice(0, highlight.start).join(""))}<mark class="${highlight.kind === "search" ? "document-search-highlight" : "document-exact-highlight"}">${escape(points.slice(highlight.start, highlight.end).join(""))}</mark>${escape(points.slice(highlight.end).join(""))}`;
  }
  function renderPaperDocuments(source, record, project) {
    const context = documentContext(project, record.id, source.id), doc = context.document;
    const originalStatus = documentOriginalStatus(doc, project);
    const pages = list(doc?.pages), page = pages.find(item => item.number === context.view.page) || pages[0];
    const highlight = page?.number === context.view.highlight?.page ? context.view.highlight : null;
    return `<section class="paper-documents" data-run-id="${escape(record.id)}" data-source-id="${escape(source.id)}" aria-label="导入原文与文件阅读"><details class="paper-document-import"><summary>${context.documents.length ? "补充或更换原文文件" : "上传原文，在工作台阅读与摘录"} ${icon("chevron")}</summary><form class="paper-document-upload" data-project-id="${escape(project.id)}" data-run-id="${escape(record.id)}" data-source-id="${escape(source.id)}"><label>原文文件（PDF 文字层 / UTF-8 TXT、MD，最多 8 MiB）<input name="document_file" type="file" accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown" required></label><label class="document-binding-confirmation"><input name="binding_confirmed" type="checkbox" required><span>我已核对：这个文件对应上方题录，版本与内容由我确认。</span></label><p>文件上传至当前工作台服务，保存并提取文字。上传不算已读，不调用模型；后续仅由你确认的笔记和摘录用于显式修订。</p><button type="submit" class="button button-secondary button-small">上传并提取文字</button><p class="document-upload-message" role="status" hidden></p></form></details>
      ${context.documents.length ? `<div class="document-list" aria-label="已保存的原文文件">${context.documents.map(item => `<button type="button" class="button button-secondary button-small ${item.id === doc?.id ? "is-selected" : ""}" data-action="document-open" data-document-id="${escape(item.id)}" data-project-id="${escape(project.id)}" data-run-id="${escape(record.id)}" data-source-id="${escape(source.id)}" aria-pressed="${item.id === doc?.id}">${escape(item.filename)} · ${list(item.pages).length} 页</button>`).join("")}</div>` : ""}
      ${doc && page ? `<section class="paper-document-reader" data-document-id="${escape(doc.id)}" data-project-id="${escape(project.id)}" data-run-id="${escape(record.id)}" data-source-id="${escape(source.id)}" data-page="${Number(page.number)}"><header class="document-reader-heading"><div><h4>${escape(doc.filename)}</h4><p>${escape(doc.extraction?.kind || "本机文字提取")} · ${Number(doc.byte_count) || 0} 字节 · ${pages.length} 页</p></div>${originalStatus === "available" ? `<a class="text-button" href="/api/projects/${encodeURIComponent(project.id)}/documents/${encodeURIComponent(doc.id)}/original" download>下载已保存原件 ${icon("download")}</a>` : `<div class="document-original-missing">${originalStatus === "missing" ? "本机原件缺失，仅可查看文字快照" : '原件状态尚未确认 <button type="button" class="text-button" data-action="document-refresh">刷新研究确认原件</button>'}</div>`}</header>
        <p class="document-reader-caution">${["missing", "snapshot_unknown"].includes(originalStatus) ? "这是保存的文字快照；原件缺失或可用性尚未确认，当前未重新提取。" : "以下是文件提取文字，公式、分栏与排版可能有误，关键引用请对照原件。"}文件与题录的对应关系由你确认。</p>
        <div class="document-navigation"><button type="button" class="button button-secondary button-small" data-action="document-prev" ${page.number === pages[0]?.number ? "disabled" : ""}>上一页</button><label>页码<select class="document-page-select" aria-label="选择原文页码">${pages.map(item => `<option value="${Number(item.number)}" ${item.number === page.number ? "selected" : ""}>第 ${Number(item.number)} 页</option>`).join("")}</select></label><button type="button" class="button button-secondary button-small" data-action="document-next" ${page.number === pages.at(-1)?.number ? "disabled" : ""}>下一页</button></div>
        <form class="document-search-form"><label><span class="sr-only">搜索保存的原文文字（区分大小写）</span><input name="query" type="search" maxlength="200" value="${escape(context.view.queryInput ?? context.view.query)}" placeholder="搜索原文文字（区分大小写）" required></label><button type="submit" class="button button-secondary button-small">查找下一处</button></form><p class="document-search-status" role="status">${escape(context.view.searchMessage || "可切换页码，或在保存的文字中查找词句。")}</p>
        ${renderDocumentStructureDrawer(doc)}
        <pre class="document-page-text" tabindex="0" data-document-id="${escape(doc.id)}" data-page="${Number(page.number)}" aria-label="第 ${Number(page.number)} 页提取文字">${renderDocumentText(page.text, highlight)}</pre>
        <div class="document-excerpt-controls"><p>在本页选中文字，再放入草稿。键盘可先搜索，再用“选中高亮文字”建立选区。最多 4000 字符，不跨页。</p>${highlight ? '<button type="button" class="button button-secondary button-small" data-action="document-select-match">选中高亮文字</button>' : ""}<button type="button" class="button button-secondary" data-action="document-excerpt">将所选原文放入阅读草稿</button></div><p class="document-reader-message" role="status" hidden></p><details class="document-file-facts"><summary>文件与文字指纹</summary><p>文件 SHA256：<code>${escape(doc.file_sha256)}</code></p><p>本页文字 SHA256：<code>${escape(page.text_sha256)}</code></p><p>指纹绑定本次保存内容，不自动证明文件与出版原件一致。</p></details></section>` : ""}</section>`;
  }
  function extractClientDocumentBlocks(doc) {
    const blocks = [];
    const headerRules = [
      ["theorem", "定理 Theorem", /^\s*(?:Theorem|THEOREM|定理)\s*[\dA-Za-z.]*/],
      ["lemma", "引理/命题 Lemma", /^\s*(?:Lemma|Proposition|Corollary|LEMMA|PROPOSITION|引理|命题|推论)\s*[\dA-Za-z.]*/],
      ["definition", "定义/假设 Definition", /^\s*(?:Definition|Assumption|Condition|Remark|定义|假设|条件|注记)\s*[\dA-Za-z.]*/],
      ["algorithm", "算法 Algorithm", /^\s*(?:Algorithm|Procedure|算法|步骤)\s*[\dA-Za-z.]*/],
    ];
    const formulaRx = /(?:\|\|[^|]+\|\||\\(?:sigma|lambda|sum|frac|norm|sqrt|leq|geq)|[A-Za-z0-9_)\]]\s*(?:<=|>=|≈|≤|≥|=)\s*[A-Za-z0-9_(\\|]|\b(?:diag|rank|trace|svd|qr)\s*\()/i;
    for (const pg of list(doc?.pages)) {
      const pText = String(pg?.text || "");
      const cps = Array.from(pText);
      if (!cps.length) continue;
      const rawLines = pText.match(/[^\r\n]*(?:\r\n|\r|\n|$)/g) || [];
      const linesMeta = [];
      let cpOffset = 0;
      for (const rl of rawLines) {
        if (!rl) continue;
        const cpLen = Array.from(rl).length;
        const stripped = rl.replace(/[\r\n]+$/, "");
        linesMeta.push([cpOffset, cpOffset + Array.from(stripped).length, stripped]);
        cpOffset += cpLen;
      }
      for (let i = 0; i < linesMeta.length && blocks.length < 40; i++) {
        const [sCp, eCp, lStr] = linesMeta[i];
        const hit = headerRules.find(([, , rx]) => rx.test(lStr));
        if (hit) {
          let endIdx = eCp, j = i + 1;
          while (j < linesMeta.length && j < i + 6) {
            const [, nEnd, nStr] = linesMeta[j];
            if (!nStr.trim() || headerRules.some(([, , rx]) => rx.test(nStr)) || nEnd - sCp > 600) break;
            endIdx = nEnd; j++;
          }
          const quote = cps.slice(sCp, endIdx).join("");
          if (quote.trim()) blocks.push({ kind: hit[0], label: hit[1], page: pg.number, start: sCp, end: endIdx, quote, page_sha256: pg.text_sha256 });
          i = j - 1;
          continue;
        }
        if (lStr.trim().length >= 8 && formulaRx.test(lStr)) {
          const lead = Array.from(lStr).length - Array.from(lStr.trimStart()).length;
          const fs = sCp + lead, quote = cps.slice(fs, eCp).join("");
          if (quote.length >= 6 && quote.length <= 360) blocks.push({ kind: "formula", label: "关键公式 Equation", page: pg.number, start: fs, end: eCp, quote, page_sha256: pg.text_sha256 });
        }
      }
    }
    return blocks;
  }
  function renderDocumentStructureDrawer(doc) {
    const blocks = extractClientDocumentBlocks(doc);
    if (!blocks.length) return "";
    return `<details class="document-structure-drawer"><summary><span>智能定理 / 引理 / 公式结构索引（自动识别 ${blocks.length} 处 · 支持一键精确字符区间锚定）</span>${icon("chevron")}</summary><div class="doc-blocks-grid">${blocks.map((b, idx) => `<div class="doc-block-chip"><div class="doc-block-top"><span class="repro-item-code">${escape(b.label)} · P${Number(b.page)} [${Number(b.start)}..${Number(b.end)}]</span><div class="doc-block-btns"><button type="button" class="text-button" data-action="doc-block-locate" data-block-idx="${idx}">定位高亮</button><button type="button" class="button button-secondary button-small" data-action="doc-block-anchor" data-block-idx="${idx}">填入锚点草稿</button></div></div><p class="doc-block-preview">${escape(b.quote.slice(0, 140))}${b.quote.length > 140 ? "…" : ""}</p></div>`).join("")}</div></details>`;
  }
  function updateDocumentView(reader, changes) {
    const project = state.project;
    if (!project || reader?.dataset.projectId !== project.id) return false;
    const context = documentContext(project, reader.dataset.runId, reader.dataset.sourceId);
    documentViews[context.key] = { ...context.view, documentId: reader.dataset.documentId, ...changes };
    renderLiterature(); return true;
  }
  function findDocumentText(reader, query) {
    const project = state.project;
    if (!project || reader?.dataset.projectId !== project.id) return;
    const context = documentContext(project, reader.dataset.runId, reader.dataset.sourceId), doc = context.documents.find(item => item.id === reader.dataset.documentId);
    if (!doc || !query.trim() || Array.from(query).length > 200) return;
    const matches = [];
    for (const page of list(doc.pages)) {
      let offset = 0, found;
      while (matches.length < 2000 && (found = page.text.indexOf(query, offset)) !== -1) {
        const start = Array.from(page.text.slice(0, found)).length;
        matches.push({ page: page.number, start, end: start + Array.from(query).length, quote: query, kind: "search" }); offset = found + Math.max(query.length, 1);
      }
    }
    const index = matches.length ? (context.view.query === query ? (Number(context.view.matchIndex) + 1) % matches.length : 0) : -1;
    updateDocumentView(reader, { query, queryInput: query, matchIndex: index, ...(index >= 0 ? { page: matches[index].page } : {}), highlight: matches[index], searchMessage: index >= 0 ? `第 ${index + 1} / ${matches.length}${matches.length === 2000 ? "（最多显示 2000）" : ""} 处匹配，位于第 ${matches[index].page} 页。` : "保存的文字中没有找到这个词句。可以换个关键词，或核对原件的提取质量。" });
    const input = $(`.paper-document-reader[data-document-id="${doc.id}"] .document-search-form input`); input?.focus({ preventScroll: true });
  }
  function selectedDocumentAnchor(reader, selection = window.getSelection?.()) {
    const project = state.project;
    if (!project || reader?.dataset.projectId !== project.id) throw new Error("请在当前研究的原文阅读区选择文字。");
    const element = $(".document-page-text", reader);
    if (!element || !selection || selection.rangeCount !== 1 || selection.isCollapsed) throw new Error("请先在本页原文中选中一段非空文字。");
    const range = selection.getRangeAt(0);
    if (!element.contains(range.startContainer) || !element.contains(range.endContainer)) throw new Error("摘录必须完整位于同一页原文中，不能跨页或选择页面其他内容。");
    const context = documentContext(project, reader.dataset.runId, reader.dataset.sourceId), doc = context.documents.find(item => item.id === reader.dataset.documentId);
    const page = list(doc?.pages).find(item => item.number === Number(reader.dataset.page));
    if (!doc || !page || element.textContent !== page.text) throw new Error("当前显示的文字与保存页不一致，请重新打开原文后选取。");
    const prefix = document.createRange(); prefix.selectNodeContents(element); prefix.setEnd(range.startContainer, range.startOffset);
    const quote = range.toString(), start = Array.from(prefix.toString()).length;
    const anchor = { document_id: doc.id, page: page.number, start, end: start + Array.from(quote).length, quote, file_sha256: doc.file_sha256, page_sha256: page.text_sha256 };
    const checked = inspectDocumentAnchor(anchor, project, { run_id: reader.dataset.runId, source_id: reader.dataset.sourceId });
    if (!checked.available) throw new Error(Array.from(quote).length > 4000 ? "一次摘录最多 4000 字符，请缩小选择范围。" : checked.reason);
    return anchor;
  }
  function selectDocumentHighlight(reader) {
    if (!state.project || reader?.dataset.projectId !== state.project.id) return;
    const context = documentContext(state.project, reader.dataset.runId, reader.dataset.sourceId), selected = context.view.highlight;
    const element = $(".document-page-text", reader);
    if (!element || !selected || selected.page !== Number(reader.dataset.page)) return;
    const walker = document.createTreeWalker(element, 4), range = document.createRange();
    let node, offset = 0, startFound = false, endFound = false;
    while ((node = walker.nextNode())) {
      const points = Array.from(node.textContent), limit = offset + points.length;
      if (!startFound && selected.start >= offset && selected.start <= limit) { range.setStart(node, points.slice(0, selected.start - offset).join("").length); startFound = true; }
      if (selected.end >= offset && selected.end <= limit) { range.setEnd(node, points.slice(0, selected.end - offset).join("").length); endFound = true; break; }
      offset = limit;
    }
    if (!startFound || !endFound) { message($(".document-reader-message", reader), "高亮范围不可选取，请重新搜索或选择文字。", true); return; }
    element.focus({ preventScroll: true });
    const selection = window.getSelection(); selection.removeAllRanges(); selection.addRange(range);
    message($(".document-reader-message", reader), "高亮文字已设为真实选区，可以放入未确认阅读草稿。", false);
  }
  function putDocumentExcerpt(reader, selection) {
    try {
      const anchor = selectedDocumentAnchor(reader, selection), key = documentKey(state.project.id, reader.dataset.runId, reader.dataset.sourceId);
      const form = $(`.reading-note-form[data-run-id="${reader.dataset.runId}"][data-source-id="${reader.dataset.sourceId}"]`);
      if (form) captureReadingDraft(form);
      const previous = state.readingDrafts[key] || {};
      if (previous.document_anchor && !sameDocumentAnchor(previous.document_anchor, anchor)) documentDraftBackups[key] = { ...previous, document_anchor: { ...previous.document_anchor } };
      state.readingDrafts[key] = { ...previous, level: "fulltext_checked", locator: `导入正文《${inspectDocumentAnchor(anchor).document.filename}》 · 第 ${anchor.page} 页 · 字符 ${anchor.start}—${anchor.end}（从0计，右端不含）`, document_anchor: anchor, confirmed: false };
      renderLiterature();
      const next = $(`.reading-note-form[data-run-id="${reader.dataset.runId}"][data-source-id="${reader.dataset.sourceId}"]`);
      if (next) { next.closest("details").open = true; next.querySelector('[name="content"]').focus(); next.scrollIntoView({ behavior: "smooth", block: "center" }); }
      toast("原文摘录已放入未确认草稿；原有解释保留，请核对后确认阅读并保存。");
    } catch (error) { const target = $(".document-reader-message", reader); if (target) message(target, error.message, true); else toast(error.message, true); }
  }
  function openDocumentAnchor(button) {
    if (!state.project || button.dataset.projectId !== state.project.id) return;
    let anchor; try { anchor = JSON.parse(button.dataset.anchor); } catch { toast("原文定位格式不可读取，请核对保存记录。", true); return; }
    const checked = inspectDocumentAnchor(anchor);
    if (!checked.available) { toast(checked.reason, true); return; }
    const key = documentKey(state.project.id, checked.document.run_id, checked.document.source_id);
    documentViews[key] = { ...(documentViews[key] || {}), documentId: checked.document.id, page: anchor.page, highlight: { ...anchor, kind: "note" }, searchMessage: "已定位到这条已保存摘录；解释与论断是否吻合仍需你核对。" };
    setView("literature");
    const target = $(`.paper-document-reader[data-document-id="${checked.document.id}"] .document-page-text`);
    target?.scrollIntoView({ behavior: "smooth", block: "center" }); target?.focus({ preventScroll: true });
  }
  async function uploadedDocumentSelection(before, after, file) {
    const previousIds = new Set(before.map(doc => doc.id));
    const added = after.filter(doc => !previousIds.has(doc.id));
    if (added.length === 1) return added[0];
    // Duplicate imports retain their original ID; match the actual uploaded bytes.
    const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
    const sha256 = Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, "0")).join("");
    return after.find(doc => doc.file_sha256 === sha256) || null;
  }
  async function uploadPaperDocument(form) {
    if (!state.project || form.dataset.projectId !== state.project.id || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    const target = $(".document-upload-message", form), file = $('[name="document_file"]', form)?.files?.[0];
    if (!file || !$('[name="binding_confirmed"]', form)?.checked) { message(target, "请选择文件，并确认它对应当前题录与版本。", true); return; }
    if (file.size > 8 * 1024 * 1024) { message(target, "文件超过 8 MiB，请选择较小的 PDF、TXT 或 MD 原文。", true); return; }
    const project = state.project, token = state.opening;
    const previousDocuments = documentContext(project, form.dataset.runId, form.dataset.sourceId).documents;
    state.mutating = true; const done = busy($('button[type="submit"]', form), "正在本机提取文字"); syncMutationControls();
    message(target, "正在保存原文并提取文字；上传本身不算已阅读。", false);
    let succeeded = false;
    try {
      const params = new URLSearchParams({ run_id: form.dataset.runId, source_id: form.dataset.sourceId, filename: file.name, binding_confirmed: "true" });
      const result = await api(`/api/projects/${encodeURIComponent(project.id)}/documents?${params}`, { method: "POST", body: file, headers: { "Content-Type": file.type || "application/octet-stream" } });
      if (token !== state.opening || state.project?.id !== project.id) return;
      state.project = result.project || result;
      const context = documentContext(state.project, form.dataset.runId, form.dataset.sourceId);
      let doc;
      try { doc = await uploadedDocumentSelection(previousDocuments, context.documents, file); } catch { /* Keep the current reader if the browser cannot fingerprint the uploaded file. */ }
      if (doc) documentViews[context.key] = { documentId: doc.id, page: 1, query: "", matchIndex: -1 };
      renderProject(); succeeded = true;
      try { await refreshProjects(false); } catch { /* The document is saved even if the separate summary refresh fails. */ }
      toast(doc ? "原文文字已保存；请阅读、选择摘录并人工确认笔记。" : "原文已保存，未能自动匹配阅读位置；请从文件列表选择本次原件。");
    } catch (error) { if (token === state.opening && state.project?.id === project.id) message(target, error.message, true); }
    finally { state.mutating = false; done(); if (succeeded && state.view === "literature") renderLiterature(); syncMutationControls(); }
  }
  function renderNoteCandidateLinks(note) {
    const links = note.id ? list(mapOf(state.project).topics).flatMap(topic => list(topic.evidence).filter(entry => entry.note_id === note.id || entry.note_snapshot?.note_id === note.id).map(entry => ({ topic, entry }))) : [];
    if (!links.length) return '<p class="note-candidate-links">尚未关联候选判断；保存笔记不会自动证明某个方向成立。</p>';
    const relationLabels = { supports: "支持", limits: "限制", background: "背景", unverified_lead: "待核实线索" };
    return `<div class="note-candidate-links"><strong>关联的候选判断</strong>${links.map(({ topic, entry }) => {
      const oldAnchor = entry.note_snapshot?.document_anchor;
      const changed = (!!oldAnchor && !sameDocumentAnchor(oldAnchor, note.document_anchor)) || (typeof entry.note_snapshot?.content === "string" && entry.note_snapshot.content !== note.content);
      return `<p><span>${escape(relationLabels[entry.relation] || "待审查")}</span> · ${escape(topic.title)}${changed ? ' <em>旧上下文快照 · 请核对</em>' : ""}<br>${escape(entry.claim)}</p>`;
    }).join("")}</div>`;
  }
  function renderReadingNotes(source, record, projectId) {
    const key = documentKey(projectId, record.id, source.id);
    const notes = list(state.project?.reading_notes).filter(note => note.run_id === record.id && note.source_id === source.id);
    const draft = state.readingDrafts[key] || {}, anchor = draft.document_anchor;
    const anchorCheck = anchor ? inspectDocumentAnchor(anchor, state.project, { run_id: record.id, source_id: source.id }) : null;
    const savedNotes = notes.map(note => `<article class="reading-note" data-note-id="${escape(note.id)}"><div><span class="source-verification">${sourceVerification(note.level)}</span><span>${note.origin === "curated_example" ? "公开案例整理 · 非你的阅读确认" : "用户确认"} · ${escape(date(note.checked_at, true))}</span></div><p class="reading-locator">阅读位置：${escape(note.locator)}</p>${note.document_anchor ? `<div class="saved-document-quote"><strong>原文摘录 · 与你的解释分别保存</strong><blockquote>${escape(note.document_anchor.quote)}</blockquote>${renderDocumentAnchorLink(note.document_anchor)}</div>` : ""}<p class="reading-content">${note.document_anchor ? '<strong>你的解释与研究关联</strong><br>' : ""}${escape(note.content)}</p>${renderNoteCandidateLinks(note)}<p class="reading-fingerprint">${escape(declaredFingerprintText(note))}</p></article>`).join("");
    const anchorDraft = anchor ? `<section class="document-anchor-draft"><strong>待确认的原文摘录</strong><blockquote>${escape(anchor.quote)}</blockquote><p>第 ${Number(anchor.page)} 页 · 字符 ${Number(anchor.start)}—${Number(anchor.end)}（从 0 计，右端不含）${anchorCheck?.available ? " · 已与保存的文字逐字对应" : ""}</p>${anchorCheck?.available ? renderDocumentAnchorLink(anchor) : `<p class="document-anchor-caveat">${escape(anchorCheck?.reason)}</p>`}<button type="button" class="text-button" data-action="clear-document-anchor" data-draft-key="${escape(key)}">移除此定位，改为手动记录</button>${documentDraftBackups[key] ? `<button type="button" class="text-button" data-action="restore-document-draft" data-draft-key="${escape(key)}">恢复上一个摘录草稿</button>` : ""}</section>` : "";
    return `<div class="reading-records">${savedNotes}<details class="reading-note-editor"><summary>记录我读过的内容 ${icon("chevron")}</summary><form class="reading-note-form" data-run-id="${escape(record.id)}" data-source-id="${escape(source.id)}" data-draft-key="${escape(key)}">${anchorDraft}<label>实际阅读范围<select name="level"><option value="abstract_checked" ${draft.level === "abstract_checked" ? "selected" : ""} ${anchor ? "disabled" : ""}>已阅读并核对摘要</option><option value="fulltext_checked" ${draft.level === "fulltext_checked" || anchor ? "selected" : ""}>已阅读相关正文</option></select></label><label>阅读位置<input name="locator" required maxlength="300" value="${escape(draft.locator || "")}" ${anchor ? "readonly" : ""} placeholder="例如：摘要；v2 第 3.1 节 / 第 6 页"></label>${anchor ? '<p class="document-anchor-location-note">定位来自所选页的精确字符范围，保存时由服务再次核对。修改下面的解释不会改变原文摘录。</p>' : ""}<label>${anchor ? "你的解释与研究关联（与原文摘录分别保存）" : "原文摘录或阅读笔记"}<textarea name="content" required maxlength="6000" placeholder="${anchor ? "解释这段原文能支持或限制什么，以及仍需核查的问题。" : "记录实际读到的内容，以及它能支持或限制什么。"}">${escape(draft.content || "")}</textarea></label><details class="reading-fingerprint-details" ${draft.source_version || draft.source_sha256 ? "open" : ""}><summary>补充原文版本与文件指纹（选填）</summary><fieldset class="reading-fingerprint-fields"><legend>原文声明 · 程序不认证</legend><label>原文版本<input name="source_version" maxlength="300" value="${escape(draft.source_version || "")}" placeholder="例如：v2 / arXiv:2001.00001v3"></label><label>声明文件 SHA256<input name="source_sha256" maxlength="64" value="${escape(draft.source_sha256 || "")}" placeholder="64 位小写十六进制"></label><label>哈希范围<select name="source_sha256_scope"><option value="" ${!draft.source_sha256_scope ? "selected" : ""}>不声明</option><option value="user_declared_fulltext_file" ${draft.source_sha256_scope === "user_declared_fulltext_file" ? "selected" : ""}>用户声明：全文文件</option><option value="user_declared_metadata" ${draft.source_sha256_scope === "user_declared_metadata" ? "selected" : ""}>用户声明：元数据</option></select></label><p>三项须同时填写或同时留空。声明只用于记录你核对的版本，程序不认证原文件。</p></fieldset></details><label class="reading-confirmation"><input name="confirmed" type="checkbox" required ${draft.confirmed ? "checked" : ""}><span>我确认已阅读上述范围，位置与笔记由我填写。</span></label><button type="submit" class="button button-secondary">保存阅读记录</button></form></details></div>`;
  }
  function captureLiteratureDraft() {
    const query = $("#literature-query");
    if (!state.project || !query) return;
    state.literatureDrafts[state.project.id] = { query: query.value, provider: $("#literature-provider")?.value || "crossref", limit: Number($("#literature-limit")?.value || 5) };
  }
  function renderSearchRun(record, projectId) {
    const logs = list(record.search_log), sources = list(record.sources);
    const unknown = record.execution_state_unknown || record.provenance?.execution_state_unknown;
    const statusLabels = { success: "已返回题录", empty: "本次未命中", failed: "检索失败", planned: "尚未执行" };
    const nextAction = record.next_action === "Review relevance and bibliographic metadata, then read selected abstracts or permitted full text and record precise locators before adding claim evidence." ? "先核对题录与相关性，再阅读选中的摘要或合法全文；记录版本、位置和日期后再建立证据关联。" : record.next_action;
    return `<article class="panel search-run"><div class="search-run-head"><div><span class="section-kicker">SAVED SEARCH RECORD</span><h3>${escape(text(record.request?.queries) || "文献检索记录")}</h3></div>${record.id ? `<a class="button button-secondary button-small" href="/api/projects/${encodeURIComponent(projectId)}/literature/${encodeURIComponent(record.id)}/export" download>${icon("download")}导出 JSON</a>` : ""}</div><p class="search-run-provenance">${unknown ? "客户端异常，无法确认请求执行状态。" : record.provenance?.live_search_performed ? "已实际尝试实时查询；返回不代表已阅读。" : "本记录未发出实时查询请求。"}保存 ${sources.length} 条题录。</p>${logs.map(log => `<div class="search-log"><div><span class="search-status ${escape(["success", "empty", "failed", "planned"].includes(log.status) ? log.status : "failed")}">${statusLabels[log.status] || "状态待核查"}</span><strong>${escape(log.provider)}</strong><span>${escape(log.query)}</span></div><p>时间：${escape(log.searched_at ? date(log.searched_at, true) : "未记录")} · ${unknown ? "请求执行次数未确认" : `实际请求 ${Number(log.attempts) || 0} 次`} · ${unknown ? "返回状态未确认" : `返回 ${Number(log.result_count) || 0} 条`}</p>${log.error ? `<p class="search-error">${escape(log.error)}</p>` : ""}${log.status === "empty" ? '<p>本次没有返回可用题录，不能据此推断相关研究不存在。</p>' : ""}</div>`).join("")}<div class="search-source-list">${sources.map(source => `<div class="search-reading-source">${renderSource(source, list(state.project?.reading_notes), record.id)}${renderImportedMetadata(source, record, projectId)}${renderPaperDocuments(source, record, state.project)}${renderReadingNotes(source, record, projectId)}</div>`).join("")}</div>${list(record.limitations).length ? `<details class="record-limitations"><summary>检索范围与限制 ${icon("chevron")}</summary>${stringList(record.limitations)}</details>` : ""}${nextAction ? `<p class="search-next-action">下一步：${escape(nextAction)}</p>` : ""}</article>`;
  }
  async function searchLiterature(form) {
    if (!state.project || state.literatureBusy || state.mutating || leanBusy()) return;
    const project = state.project, token = state.opening;
    const body = { query: $("#literature-query").value.trim(), provider: $("#literature-provider").value, limit: Number($("#literature-limit").value) };
    if (!body.query || body.query.length > 300) { message($("#literature-message"), "请填写 1—300 字的公开检索词。"); return; }
    state.literatureDrafts[project.id] = body;
    state.literatureBusy = true;
    syncMutationControls();
    const done = busy($("button[type=submit]", form), "正在检索");
    let failure = "";
    message($("#literature-message"), "");
    try {
      const result = await api(`/api/projects/${encodeURIComponent(project.id)}/literature-search`, { method: "POST", body: JSON.stringify(body) });
      if (token !== state.opening || state.project?.id !== project.id) { await refreshProjects(false); return; }
      state.project = result.project || result;
      renderProject();
      await refreshProjects();
      toast("本次查询记录已保存，结果与阅读等级分别留存。");
    } catch (error) {
      if (token === state.opening && state.project?.id === project.id) { failure = error.message; message($("#literature-message") || $("#global-message"), failure); toast(failure, true); }
    } finally {
      state.literatureBusy = false;
      done();
      syncMutationControls();
      if (state.view === "literature") {
        if (token === state.opening && state.project?.id === project.id) renderLiterature();
        else {
          const currentButton = $("#literature-form button[type=submit]");
          if (currentButton) { currentButton.disabled = false; currentButton.innerHTML = `${icon("book")}检索题录`; }
        }
      }
      if (failure && state.view === "literature" && token === state.opening && state.project?.id === project.id) message($("#literature-message"), failure);
    }
  }
  async function loadExperiments(force = false) {
    if (state.validationMode === "theory") { await loadTheory(force); return; }
    if (!state.projects.length || !state.project) { renderExperiments(); return; }
    const projectId = state.project.id, token = state.opening;
    if (state.experimentWorkspaces[projectId] && !force) { renderExperiments(); return; }
    if (state.experimentLoading) return;
    state.experimentLoading = true;
    renderExperiments();
    try {
      const result = await api(`/api/projects/${encodeURIComponent(projectId)}/experiments`);
      state.experimentWorkspaces[projectId] = result;
      if (token === state.opening && state.project?.id === projectId && state.view === "experiments") renderExperiments();
    } catch (error) {
      if (token === state.opening && state.project?.id === projectId) $("#experiments-content").innerHTML = workbenchTabs() + `<div class="message is-error">${escape(error.message)}</div><button type="button" class="button button-secondary" data-action="reload-experiments">重新读取实验工作台</button>`;
    } finally { state.experimentLoading = false; if (state.view === "experiments" && state.project && state.project.id !== projectId) loadExperiments(); }
  }
  function workbenchTabs() {
    return `<div class="validation-tabs" role="group" aria-label="研究验证方式"><button type="button" data-action="validation-numeric" aria-pressed="${state.validationMode === "numeric"}">${icon("cpu")}数值实验<span>参数与结果</span></button><button type="button" data-action="validation-theory" aria-pressed="${state.validationMode === "theory"}">${icon("book")}理论论证<span>命题、证据与证明路线</span></button></div>`;
  }
  function renderExperiments() {
    activateValidationProject(state.project);
    if (state.validationMode === "theory") renderTheory();
    else { renderNumericalExperiments(); $("#experiments-content").insertAdjacentHTML("afterbegin", workbenchTabs()); }
  }
  function renderNumericalExperiments() {
    const target = $("#experiments-content"), project = state.project;
    if (!state.projects.length) { target.innerHTML = empty("cpu", "先从研究想法开始。", "由你选择课题后，再查看适合的首轮实验。"); return; }
    const picker = `<label class="project-picker" for="experiment-project">当前研究项目<select id="experiment-project"><option value="">请选择研究项目</option>${state.projects.map(item => `<option value="${escape(item.id)}" ${item.id === project?.id ? "selected" : ""}>${escape(item.title)}</option>`).join("")}</select></label>`;
    const toolbar = `<div class="literature-toolbar">${picker}<button class="button button-secondary" type="button" data-action="return-research">${icon("arrow-left")}返回当前研究</button></div>`;
    if (!project) { target.innerHTML = toolbar + empty("cpu", "选择要继续验证的研究。", "实验运行与结果将归入对应项目。", false); return; }
    const workspace = state.experimentWorkspaces[project.id];
    if (!workspace) { target.innerHTML = toolbar + '<div class="loading-state"><span class="spinner" aria-hidden="true"></span>正在核对可运行的实验……</div>'; return; }
    const config = state.experimentDrafts[project.id] || workspace.defaults || {};
    const runs = list(project.experiments).length ? list(project.experiments) : list(workspace.runs);
    const topic = list(mapOf(project).topics).find(item => item.id === mapOf(project).selected_topic_id);
    const input = (name, label, min, max) => `<label for="experiment-${name}">${label}<input type="number" id="experiment-${name}" name="${name}" required min="${min}" max="${max}" step="1" value="${escape(config[name])}"></label>`;
    const supportedForm = `<section class="panel experiment-config"><span class="section-kicker">A SMALL, REPRODUCIBLE EXPERIMENT</span><h2>随机低秩逼近 · 首轮验证</h2><p class="experiment-topic">你已选择：${escape(topic?.title || "研究方向")}</p><p class="experiment-disclosure">在本机运行固定 NumPy 程序，对 3 类合成矩阵比较过采样 p 与幂迭代 q，并与截断 SVD 基线对照。不会调用模型、上传数据或执行用户代码。单次运行上限约 20 秒。</p><form id="experiment-form"><div class="experiment-fields">${input("rows", "矩阵行数（40—240）", 40, 240)}${input("cols", "矩阵列数（20—160）", 20, 160)}${input("rank", "目标秩（2—32）", 2, 32)}${input("repeats", "每配置随机重复（1—5）", 1, 5)}<label for="experiment-p">过采样 p（最多 3 个）<input id="experiment-p" name="p_values" required value="${escape(Array.isArray(config.p_values) ? config.p_values.join(", ") : config.p_values || "")}" placeholder="4, 8, 16"></label><label for="experiment-q">幂迭代 q（0—2，最多 3 个）<input id="experiment-q" name="q_values" required value="${escape(Array.isArray(config.q_values) ? config.q_values.join(", ") : config.q_values || "")}" placeholder="0, 1"></label>${input("data_seed", "数据种子", 0, 2147483647)}</div><p class="experiment-config-note">目标秩必须小于行列数的较小值；p 不超过 min(64, 较小维度 − 目标秩)。固定数据种子用于复现，多个采样种子不算多个独立数据集。</p><div id="experiment-message" class="message" role="alert" hidden></div><button type="submit" class="button button-primary" ${state.experimentBusy ? "disabled" : ""}>${state.experimentBusy ? '<span class="spinner" aria-hidden="true"></span>本地实验正在运行' : `${icon("cpu")}运行首轮实验`}</button></form></section>`;
    const unsupported = `<section class="panel experiment-pending"><span class="section-kicker">EXPERIMENT PLAN</span><h2>${project.stage === "topic_selected" ? "这个课题的实验仍待实现。" : "先由你选择研究方向。"}</h2><p>${escape(workspace.reason || "当前方向不在固定实验支持范围内。")}</p>${topic ? `<h3>已选课题的首轮步骤</h3>${stringList(topic.first_validation?.steps, true)}` : ""}<p class="experiment-disclosure">当前可执行范围为随机低秩逼近的合成矩阵实验。其他课题保留各自计划，不会套用 SVD 或把计划显示为已运行。</p><button type="button" class="button button-secondary" data-action="return-research">返回研究方向</button></section>`;
    const microSuiteHtml = renderMicroExperimentSuite(project, workspace, topic);
    target.innerHTML = toolbar + (workspace.supported ? supportedForm : unsupported) + microSuiteHtml + `<div class="direction-head"><h3>${runs.length} 轮实际运行记录</h3><span>与历史示例档案分别保存</span></div>${runs.length ? [...runs].reverse().map(run => renderExperimentRun(run, project.id)).join("") : '<div class="empty-state small-empty"><h2>这个项目还没有运行实验。</h2><p>参数、真实结果、检查与失败状态会在运行后保存。</p></div>'}${runs.length ? `<div class="workflow-link experiment-revise"><div><strong>让实际结果影响下一轮问题。</strong><p>点击后将重新打开方向比较，把实验结果摘要、简报与研究资料发送至${escape(activeServiceName())}，发起一次模型请求并消耗额度。先前选题与运行快照保留，修订后仍由你重新选择。</p></div><button type="button" class="button button-secondary" data-action="revise-from-experiments" ${state.status?.model?.configured ? "" : "disabled"}>依据结果修订方向</button></div>` : ""}`;
    syncMutationControls();
  }
  function renderMicroExperimentSuite(project, workspace, topic) {
    if (!project || project.stage !== "topic_selected" || state.status?.cloud_demo) return "";
    const meta = workspace?.micro_templates;
    const templates = list(meta?.templates);
    if (!templates.length) return "";
    const activeTid = state.selectedMicroTemplate[project.id] || meta?.recommended_template || templates[0].id;
    const spec = templates.find(t => t.id === activeTid) || templates[0];
    const draft = (state.microExperimentDrafts[project.id] || {})[spec.id] || spec.defaults || {};
    const numField = (name, label, min, max, val) => `<label>${label}<input type="number" name="${name}" required min="${min}" max="${max}" step="1" value="${escape(val)}"></label>`;
    let fieldsHtml = "";
    if (spec.id === "convex_opt") {
      fieldsHtml = `${numField("dim", "问题维度 dim（20—120）", 20, 120, draft.dim ?? 60)}${numField("steps", "迭代步数 steps（20—200）", 20, 200, draft.steps ?? 80)}<label>病态条件数 κ（1—3 个整数）<input name="condition_numbers" required value="${escape(Array.isArray(draft.condition_numbers) ? draft.condition_numbers.join(", ") : draft.condition_numbers || "10, 50, 200")}"></label>${numField("repeats", "随机初值重复（1—5）", 1, 5, draft.repeats ?? 3)}${numField("data_seed", "数据种子", 0, 2147483647, draft.data_seed ?? 20261130)}`;
    } else if (spec.id === "lora_rank") {
      fieldsHtml = `${numField("d_model", "隐藏层维数 d（32—128）", 32, 128, draft.d_model ?? 64)}${numField("true_rank", "真实低秩增量 r*（2—16）", 2, 16, draft.true_rank ?? 6)}<label>测试 LoRA 秩列表（1—4 个整数）<input name="lora_ranks" required value="${escape(Array.isArray(draft.lora_ranks) ? draft.lora_ranks.join(", ") : draft.lora_ranks || "2, 6, 12, 24")}"></label>${numField("noise_std_pct", "训练观测噪声百分比（1—30%）", 1, 30, draft.noise_std_pct ?? 12)}${numField("repeats", "独立采样重复（1—5）", 1, 5, draft.repeats ?? 3)}${numField("data_seed", "数据种子", 0, 2147483647, draft.data_seed ?? 20261130)}`;
    } else {
      fieldsHtml = `${numField("n_samples", "核矩阵样本数 n（60—180）", 60, 180, draft.n_samples ?? 100)}<label>地标数列表 m（1—3 个整数）<input name="landmarks" required value="${escape(Array.isArray(draft.landmarks) ? draft.landmarks.join(", ") : draft.landmarks || "10, 20, 40")}"></label>${numField("rbf_gamma_tenths", "RBF 核宽度参数 10γ（1—20）", 1, 20, draft.rbf_gamma_tenths ?? 5)}${numField("repeats", "采样重复（1—5）", 1, 5, draft.repeats ?? 3)}${numField("data_seed", "数据种子", 0, 2147483647, draft.data_seed ?? 20261130)}`;
    }
    return `<section class="panel experiment-config micro-bench-panel"><div class="benchmark-section-head"><div><span class="section-kicker">DECLARATIVE MULTI-DOMAIN MICRO-BENCHMARKS · 隔离进程受控数值验证</span><h2>多领域科研微实验模板库（无需编写任意代码 · 覆盖优化 / LoRA 微调 / 核近似）</h2><p class="experiment-disclosure">针对已选课题「${escape(topic?.title || "")}」，选择下方标准数理微实验模板在本机隔离 Python 进程中运行带 <code>SHA-256</code> 数据指纹与不变量检验的对照实验。</p></div></div><div class="provider-tabs micro-template-tabs" role="tablist">${templates.map(t => `<button type="button" class="provider-tab ${t.id === spec.id ? "is-active" : ""}" data-action="select-micro-template" data-template-id="${escape(t.id)}"><div class="provider-tab-top"><strong>${escape(t.domain)}</strong>${t.recommended ? '<span class="provider-badge">智能适配</span>' : ""}</div><small>${escape(t.title)}</small></button>`).join("")}</div><p class="micro-template-summary">${escape(spec.summary)}</p><form id="micro-experiment-form" data-template-id="${escape(spec.id)}"><input type="hidden" name="template" value="${escape(spec.id)}"><div class="experiment-fields">${fieldsHtml}</div><div id="micro-experiment-message" class="message" role="alert" hidden></div><button type="submit" class="button button-primary" ${state.experimentBusy ? "disabled" : ""}>${state.experimentBusy ? '<span class="spinner" aria-hidden="true"></span>微实验运行中' : `${icon("cpu")}运行此微实验模板`}</button></form></section>`;
  }
  const theoryFields = { title: "命题标题", domain: "领域与定义域", statement: "当前命题", definitions: "定义与符号", assumptions: "假设与量词", target: "研究与审阅目标" };
  function blankTheoryCard() { return { title: "", domain: "", statement: "", definitions: [], assumptions: [], target: "" }; }
  function theoryDraft(projectId) {
    if (Object.hasOwn(state.theoryDrafts, projectId)) return state.theoryDrafts[projectId];
    try {
      const saved = JSON.parse(localStorage.getItem(`yanzheng.theoryDraft.${projectId}`) || "null");
      state.theoryDrafts[projectId] = saved && typeof saved.card === "object" && Number.isInteger(saved.baseVersion) ? saved : null;
    } catch { state.theoryDrafts[projectId] = null; }
    return state.theoryDrafts[projectId];
  }
  function clearTheoryDraft(projectId) {
    state.theoryDrafts[projectId] = null;
    try { localStorage.removeItem(`yanzheng.theoryDraft.${projectId}`); } catch { /* Server records remain available. */ }
  }
  function captureTheoryDraft() {
    const form = $("#theory-card-form"), project = state.project;
    if (!form || !project) return null;
    if (state.mutating || state.theoryBusy || state.literatureBusy || state.experimentBusy || leanBusy()) return theoryDraft(project.id);
    const raw = Object.fromEntries(new FormData(form));
    const card = Object.fromEntries(Object.keys(theoryFields).map(key => [key, ["definitions", "assumptions"].includes(key) ? String(raw[key] || "").split(/\r?\n/).map(item => item.trim()).filter(Boolean) : String(raw[key] || "").trim()]));
    const workspace = state.theoryWorkspaces[project.id] || project.theory || {};
    const previous = theoryDraft(project.id);
    const draft = { card, baseVersion: previous?.baseVersion ?? workspace.card_version ?? 0 };
    if (!previous && JSON.stringify(card) === JSON.stringify(Object.fromEntries(Object.keys(theoryFields).map(key => [key, (workspace.card || blankTheoryCard())[key]])))) return draft;
    state.theoryDrafts[project.id] = draft;
    try { localStorage.setItem(`yanzheng.theoryDraft.${project.id}`, JSON.stringify(draft)); } catch { /* Keep the in-memory draft if storage is unavailable. */ }
    const status = $("#theory-draft-status"); if (status) status.textContent = "本机草稿已保留 · 尚未保存到项目";
    const accept = $('[data-action="theory-accept"]'); if (accept) accept.disabled = true;
    return draft;
  }
  async function loadTheory(force = false) {
    renderExperiments();
    const project = state.project;
    if (project && leanUI) void leanUI.load(project, { force }).catch(() => {});
    if (!project || (state.theoryWorkspaces[project.id] && !force) || state.theoryLoading[project.id]) return;
    const projectId = project.id, token = state.opening;
    state.theoryLoading[projectId] = true;
    try {
      const result = await api(`/api/projects/${encodeURIComponent(projectId)}/theory`);
      state.theoryWorkspaces[projectId] = result;
      state.theoryWorkspaceRevisions[projectId] = project.updated_at;
    } catch (error) { state.theoryErrors[projectId] = error.message; }
    finally {
      state.theoryLoading[projectId] = false;
      if (token === state.opening && state.project?.id === projectId && state.view === "experiments" && state.validationMode === "theory") renderExperiments();
    }
  }
  function renderTheoryEvidence(note, binding = null) {
    const url = safeUrl(note.url), origin = note.origin === "curated_example" ? "公开案例预置摘录 · 非你的阅读声明" : "用户确认的阅读笔记";
    const relation = { supports: "支持线索", limits: "适用限制", contradicts: "反驳线索", background: "背景参考" }[binding?.relation] || "关联线索";
    return `<details class="theory-evidence"><summary><span>${escape(note.title || "阅读笔记")}<small>${escape(note.year_or_version || "版本未记录")} · ${escape(note.locator || "位置未记录")}</small></span>${icon("chevron")}</summary><div><span class="theory-origin">${origin}</span>${binding ? `<p><strong>${relation}：</strong>${escape(binding.claim)}</p>` : ""}<p class="theory-quote">${escape(note.content)}</p>${url ? `<a href="${url}" target="_blank" rel="noopener noreferrer">查看原始出处 ↗</a>` : '<p>当前笔记未记录可用的原文链接。</p>'}<small>笔记 ID：${escape(note.note_id || note.id)}${note.content_sha256 ? ` · 内容指纹：${escape(note.content_sha256)}` : ""}</small></div></details>`;
  }
  function renderProofRoutes(routes, pending = false, archived = false) {
    if (!list(routes).length) return `<div class="theory-empty"><strong>${pending ? "本次未提供证明路线。" : "尚未确认可继续推进的证明路线。"}</strong><p>保存命题、核对阅读资料后，可请 ${escape(activeProviderName())} 提出路线；接受修订后会保留在这里。</p></div>`;
    return list(routes).map((route, index) => `<article class="theory-route"><div class="theory-route-head"><span class="section-kicker">ROUTE ${String(index + 1).padStart(2, "0")}</span><span class="stage-pill">${archived ? "历史建议" : pending ? "待审阅建议" : "已采用的规划"} · 未形式核验</span></div><h3>${escape(route.title)}</h3><h4>证明步骤</h4>${stringList(route.steps, true)}<h4>待核查的证明义务</h4><p class="theory-notice">义务是审查清单；尚未核查不表示已发现数学错误。</p>${list(route.obligations).length ? `<ol class="theory-obligations">${list(route.obligations).map(lemma => `<li><span class="theory-lemma-id">${escape(lemma.id)}</span><p>${escape(lemma.statement)}</p><small>依赖：${list(lemma.depends_on).length ? list(lemma.depends_on).map(escape).join("、") : "无前置引理记录"} · 待核查 · 未形式核验</small></li>`).join("")}</ol>` : '<p>未列出独立引理。</p>'}<div class="theory-gaps"><h4>已发现的缺口与待补证据</h4>${list(route.gaps).length ? stringList(route.gaps) : '<p>未识别额外数学缺口，仍待审阅。空列表不表示完成证明或形式核验。</p>'}</div>${list(route.evidence).length ? `<h4>路线关联的阅读依据</h4>${list(route.evidence).map(binding => renderTheoryEvidence(binding.snapshot || { note_id: binding.note_id }, binding)).join("")}` : '<p class="theory-notice">此路线尚未绑定阅读笔记，需补充核对。</p>'}</article>`).join("");
  }
  function renderTheoryVersions(workspace) {
    const versions = list(workspace.card_versions);
    if (!versions.length) return "";
    return `<details class="panel theory-history"><summary>历史命题版本 <span>${versions.length} 个历史版本 · 当前 v${Number(workspace.card_version) || 0}</span>${icon("chevron")}</summary>${[...versions].reverse().map(version => `<article><strong>命题 v${Number(version.version) || 0}</strong><span>${escape(date(version.replaced_at || version.saved_at, true))}</span><details class="theory-revised-card"><summary>${escape(version.card?.title || "查看此版本完整命题")}${icon("chevron")}</summary><dl>${Object.entries(theoryFields).map(([key, label]) => `<div><dt>${label}</dt><dd>${escape(Array.isArray(version.card?.[key]) ? version.card[key].join("\n") : version.card?.[key] || "（空）")}</dd></div>`).join("")}</dl></details></article>`).join("")}</details>`;
  }
  function theoryProposalSource(item) {
    return item.source === "curated_example" ? "人工整理的公开案例" : item.source === "model" ? `${activeProviderName()}模型提议` : "来源未记录";
  }
  function theoryProposalVersion(item, project) {
    if (item.source === "curated_example") return "不适用（人工整理）";
    const call = list(project?.model_calls).find(entry => entry.id === item.model_call_id);
    // Never relabel an old proposal with the workspace's latest prompt version.
    return item.prompt_version || call?.prompt_version || "未记录";
  }
  function renderTheoryProposalMetadata(item, project) {
    return `<dl class="theory-proposal-meta"><div><dt>内容来源</dt><dd>${escape(theoryProposalSource(item))}</dd></div><div><dt>本条提议的提示版本</dt><dd>${escape(theoryProposalVersion(item, project))}</dd></div></dl>`;
  }
  function renderTheoryFeedback(workspace) {
    const feedback = list(workspace.proposals).filter(item => item.status === "rejected" && item.researcher_reason).slice(-2);
    if (!feedback.length) return '<p class="theory-notice">暂无明确填写的拒绝反馈；接受或拒绝均不会自动发起下一轮请求。</p>';
    return `<details class="theory-feedback"><summary>提议审阅历史 <span>${feedback.length} 条明确意见</span>${icon("chevron")}</summary><p>这些是已保存的历史意见；下一轮实际带入范围以材料预览为准。意见仍待独立核对，不是程序认定的数学事实。</p>${[...feedback].reverse().map(item => `<article><strong>${escape(item.revised_card?.title || "历史建议")} · 基于命题 v${Number(item.base_card_version) || 0}</strong><p>${escape(item.researcher_reason)}</p><small>提议 ID：${escape(item.id)}</small></article>`).join("")}</details>`;
  }
  function renderTheoryProposalHistory(workspace, project) {
    const proposals = list(workspace.proposals);
    if (!proposals.length) return "";
    return `<details class="panel theory-history"><summary>建议历史 <span>${proposals.length} 次提议 · 原输出与审阅分别留存</span>${icon("chevron")}</summary>${[...proposals].reverse().map(item => `<article><div class="theory-history-title"><span class="stage-pill">${{ accepted: "已接受规划", rejected: "已拒绝", pending: "待确认", superseded: "已被后续版本替代", stale: "上下文已变化" }[item.status] || "已留档"}</span><time>${escape(date(item.created_at, true))}</time></div>${renderTheoryProposalMetadata(item, project)}<p>${escape(item.revision_reason)}</p>${item.review_reason ? `<div class="theory-review-record"><strong>本条提议的审阅记录</strong><p>${escape(item.review_reason)}</p><small>记录审阅决定；不等于程序完成数学核验。</small></div>` : ""}<details class="theory-archived-proposal"><summary>查看当时的命题与原建议路线 ${icon("chevron")}</summary><p class="theory-notice">这是历史输出，保留已拒绝或未解决的内容；展开不表示采纳。</p><dl class="theory-archived-card">${Object.entries(theoryFields).map(([key, label]) => `<div><dt>${escape(label)}</dt><dd>${escape(Array.isArray(item.revised_card?.[key]) ? item.revised_card[key].join("\n") : item.revised_card?.[key] || "（空）")}</dd></div>`).join("")}</dl>${renderProofRoutes(item.proof_routes, true, true)}</details></article>`).join("")}</details>`;
  }
  const theoryContextPreviews = {};
  const checkDrafts = {};
  const checkMessages = {};
  function checkingWorkspace() { return (state.theoryWorkspaces[state.project?.id] || state.project?.theory || {}).checking || {}; }
  function checkDraft(projectId, id, checking) {
    const key = `${projectId}:${id}`;
    if (!Object.hasOwn(checkDrafts, key)) {
      try { checkDrafts[key] = JSON.parse(localStorage.getItem(`yanzheng.checkDraft.${key}`) || "null"); } catch {}
    }
    if (!checkDrafts[key]) {
      const item = list(checking.records).find(r => r.id === id);
      checkDrafts[key] = {request_id: crypto.randomUUID(), expected_revision: id === "new" ? checking.revision : id === "case-source" ? checking.case_revision || 0 : item?.review_revision,
        ...(id === "new" ? {context_token: checking.context_token, target_key: checking.targets?.[0]?.target_key || "", proposition:"OTHER",card_proposition:"OTHER",record_origin:"researcher_draft"} : id === "case-source" ? {} : {kind:"assistant_check"})};
    }
    return checkDrafts[key];
  }
  function persistCheckDraft(projectId, id, draft) {
    checkDrafts[`${projectId}:${id}`] = draft;
    try { localStorage.setItem(`yanzheng.checkDraft.${projectId}:${id}`, JSON.stringify(draft)); } catch {}
  }
  function captureCheckDraft(form) {
    if (!state.project || form.dataset.projectId !== state.project.id) return;
    const id = form.dataset.checkId, draft = checkDraft(state.project.id, id, checkingWorkspace());
    const fields = Object.fromEntries(new FormData(form));
    Object.assign(draft, fields);
    if (id !== "new" && id !== "case-source") draft.confirm_record_only = fields.confirm_record_only === "on" || fields.confirm_record_only === true;
    persistCheckDraft(state.project.id, id, draft);
  }
  function checkingTarget(target) {
    if (!target) return '<p class="message is-error">目标已不可用，请选择本项目已保存的案例、卡或义务。</p>';
    if (target.target_scope === "case") return `<p>案例级材料 · ${escape(target.case?.title)}${target.historical ? " · 旧源版本关联" : ""}</p>${checkingCaseSource(target.case)}<p>本条未绑定应用卡、路线或义务。</p>`;
    if (target.target_scope === "card") return `<p>${target.historical ? "旧卡关联 · " : ""}卡级材料 v${Number(target.card_version)}：${escape(target.card?.statement)}</p><p>未绑定具体路线或义务。</p><small>应用卡 SHA256：${escape(target.card_sha256)} · ${escape(target.card_id)}</small>`;
    return `<p>${target.historical ? "旧卡关联 · " : ""}卡 v${Number(target.card_version)}：${escape(target.card?.statement)}</p><p>路线：${escape(target.route?.title)}；义务 ${escape(target.obligation_id)}：${escape(target.obligation?.statement)}</p><small>卡 SHA256：${escape(target.card_sha256)} · ${escape(target.card_id)}</small>`;
  }
  function checkingCaseSource(item) {
    if (!item) return "";
    return `<p>案例 ID：${escape(item.case_id)} · 登记版本 ${Number(item.version)} · 源版本：${escape(item.source_version)}</p><p>声明的源文件字节 SHA256：${escape(item.declared_source_sha256 || "unknown")}</p><details><summary>案例来源身份与声明</summary><p>${escape(item.source_reference)}</p><small>来源元数据 SHA256（不是文件字节）：${escape(item.case_source_metadata_sha256)}<br>本项目案例身份：${escape(item.case_key)}；历史声明 unknown / not_connected</small></details>`;
  }
  function checkingTargetLabel(t) {
    if (t.target_scope === "case") return `案例 · ${t.case.title} · ${t.case.source_version}${t.historical ? "（旧源版本）" : ""}`;
    if (t.target_scope === "card") return `问题卡 v${t.card_version} · ${t.card.title}${t.historical ? "（旧卡）" : ""}`;
    return `义务 v${t.card_version} · ${t.route.title} · ${t.obligation_id}${t.historical ? "（旧卡）" : ""}`;
  }
  function renderReferenceEditor(draft) {
    return Array.from({length:Math.min(Number(draft.ref_count)||0,12)},(_,i)=>`<fieldset><legend>来源 ${i+1}</legend>${[["artifact_id","artifact_id",200],["label","材料名称",300],["source_version","来源版本",300],["locator","出处定位",2000],["support_scope","支持范围",4000],["origin","来源身份（如历史模型/助手推导/网页快照）",200],["original_bytes_sha256","声明的原件字节 SHA256（可空）",64],["acquired_at","取得时间（含时区，可空）",80]].map(([key,label,max])=>`<label>${label}<textarea name="ref_${i}_${key}" rows="2" maxlength="${max}" ${["original_bytes_sha256","acquired_at"].includes(key)?"":"required"}>${escape(draft[`ref_${i}_${key}`]||"")}</textarea></label>`).join("")}</fieldset>`).join("");
  }
  function changeCheckReferences(form, delta) {
    captureCheckDraft(form);
    const d=checkDraft(state.project.id,"new",checkingWorkspace()), count=Number(d.ref_count)||0;
    if (delta>0 && count>=12) { toast("最多12项来源引用。",true); return; }
    if (delta<0 && count===0) return;
    if (delta<0) for(const key of Object.keys(d)) if(key.startsWith(`ref_${count-1}_`)) delete d[key];
    d.ref_count=count+delta;persistCheckDraft(state.project.id,"new",d);
    form.querySelector(".checking-ref-fields").innerHTML=renderReferenceEditor(d);
  }
  function renderArtifactReferences(material) {
    return list(material.artifact_refs).length ? `<details><summary>逐项材料引用（外部声明） · ${material.artifact_refs.length} 项</summary>${material.artifact_refs.map(ref=>`<article><h4>${escape(ref.label)}</h4><p>来源身份：${escape(ref.origin)}；版本：${escape(ref.source_version)}</p><p>定位：${escape(ref.locator)}</p><p>支持范围：${escape(ref.support_scope)}</p><small>artifact_id：${escape(ref.artifact_id)}<br>声明字节 SHA256：${escape(ref.declared_original_bytes_sha256 || "unknown")}<br>取得时间：${escape(ref.declared_acquired_at || "unknown")}；历史声明 unknown / not_connected（不随新核查改写）</small></article>`).join("")}</details>` : "";
  }
  const artifactViews = {};
  function artifactKey(projectId, recordId, artifactId) { return `${projectId}:${recordId}:${artifactId}`; }
  function unsavedArtifactFacts(projectId, recordId) {
    try { return JSON.parse(localStorage.getItem(`yanzheng.artifactUnsaved.${projectId}:${recordId}`) || "[]"); } catch { return []; }
  }
  function renderArtifactFact(fact, saved = true) {
    const r = fact.result || {}, p = r.preview;
    const verified = r.status === "verified" && r.byte_match === true;
    const displayFact = verified ? fact : {...fact,result:{...r,preview:{status:"unavailable",text:null,truncated:false}}};
    return `<article class="artifact-fact"><strong>${saved ? "已保存的历史读取事实" : "未保存到项目 · 本机保留结果"}：${escape(r.status)} · ${verified ? "字节核对通过" : "核对未通过"}</strong><p>artifact_id：${escape(fact.artifact_id)}<br>本次记录：${escape(fact.recorded_at)}；核查时间：${escape(r.read_at || "unknown")}</p><p>实际字节 SHA256：${escape(r.actual?.byte_sha256 || "unknown")}；大小：${escape(r.actual?.bytes ?? "unknown")}<br>登记副本取得时间：${escape(r.acquired_at || "unknown")} · ${escape(r.acquired_at_status || "unknown")}</p>${list(fact.stale_reasons_at_read).length ? `<p class="message is-error">读取时旧关联：${escape(fact.stale_reasons_at_read.join("、"))}</p>` : ""}${list(r.declaration_comparisons).map(c=>`<p>声明 ${Number(c.declaration_index)+1} 与本次字节对照：${escape(c.byte_sha256_comparison)}；原声明取得时间：${escape(c.declared_acquired_at || "unknown")}</p>`).join("")}${verified && p?.text != null ? `<details><summary>查看本次 UTF-8 纯文本预览${p.truncated ? "（已截断至 12000 字符）" : ""}</summary><pre class="theory-raw artifact-preview">${escape(p.text)}</pre></details>` : `<p>纯文本预览：${escape(verified ? (p?.status || "unavailable") : "unavailable")}</p>`}<details><summary>本次完整核查事实</summary><pre class="theory-raw">${escape(JSON.stringify(displayFact,null,2))}</pre></details></article>`;
  }
  function renderArtifactAccess(item, project, service) {
    const ids = [...new Set([item.material.artifact, ...list(item.material.artifact_refs)].filter(Boolean).map(r=>r.artifact_id))];
    const unsaved = unsavedArtifactFacts(project.id,item.id);
    return `<section class="artifact-access"><h3>关联原件 · 显式核对</h3><p>当前注册器：${service?.available ? "可手动核对固定登记副本" : "不可用"}。页面加载不读取原件。字节一致不证明来源真实、支持范围、历史模型已读或数学正确；历史事实不代表当前文件状态。</p>${ids.map(id=>{
      const view = artifactViews[artifactKey(project.id,item.id,id)];
      return `<div class="artifact-controls"><p>${escape(id)}</p><button type="button" class="button button-secondary" data-action="artifact-describe" data-project-id="${escape(project.id)}" data-check-id="${escape(item.id)}" data-artifact-id="${escape(id)}">查看登记元数据</button><button type="button" class="button button-secondary" data-action="artifact-read" data-project-id="${escape(project.id)}" data-check-id="${escape(item.id)}" data-artifact-id="${escape(id)}">重新读取并保存核查事实</button>${view ? `<p role="status">${escape(view.message)}</p>${view.unsaved ? renderArtifactFact(view.unsaved,false) : ""}${view.metadata ? `<details open><summary>登记元数据 · 未读取字节</summary><pre class="theory-raw">${escape(JSON.stringify(view.metadata,null,2))}</pre></details>` : ""}` : ""}</div>`;
    }).join("") || "<p>本条尚无明确 artifact_id；来源文字或案例源哈希不授予原件读取关联。</p>"}${unsaved.map(f=>renderArtifactFact(f,false)).join("")}<details ${list(item.artifact_reads).length ? "open" : ""}><summary>已保存的原件核查历史 · ${list(item.artifact_reads).length} 次</summary>${list(item.artifact_reads).slice().reverse().map(f=>renderArtifactFact(f)).join("")}</details></section>`;
  }
  async function inspectArtifact(button) {
    if (!state.project || button.dataset.projectId !== state.project.id || state.mutating || leanBusy()) return;
    const projectId=state.project.id, recordId=button.dataset.checkId, artifactId=button.dataset.artifactId;
    const action=button.dataset.action === "artifact-read" ? "read" : "describe";
    const key=artifactKey(projectId,recordId,artifactId);
    $$(".checking-form").forEach(captureCheckDraft); captureTheoryDraft();
    state.mutating=true;syncMutationControls();
    try {
      const result=await api(`/api/projects/${encodeURIComponent(projectId)}/theory/checks/${encodeURIComponent(recordId)}/artifacts/${action}`,{method:"POST",body:JSON.stringify({artifact_id:artifactId})});
      artifactViews[key]={message:action === "read" ? (result.fact.result.status === "verified" && result.fact.result.byte_match === true ? "本次字节核对通过，事实已保存。" : `核对未通过（${result.fact.result.status}）；失败事实已保存。`) : `登记状态：${result.status}；本次未读取字节。`,metadata:action === "describe" ? result : null};
      if(action === "read") state.theoryWorkspaces[projectId]=await api(`/api/projects/${encodeURIComponent(projectId)}/theory`);
    } catch(error) {
      artifactViews[key]={message:(action === "describe" ? "元数据查询未完成；本次未读取字节。" : "本次读取未完成。") + error.message};
      if(error.body?.fact && error.body.saved === false) {
        const facts=unsavedArtifactFacts(projectId,recordId);facts.push(error.body.fact);
        try { localStorage.setItem(`yanzheng.artifactUnsaved.${projectId}:${recordId}`,JSON.stringify(facts)); }
        catch { artifactViews[key].unsaved=error.body.fact;artifactViews[key].message+=" 本机存储也不可用，请从下方复制结果。"; }
      }
      if(error.body?.saved === true) {
        try { state.theoryWorkspaces[projectId]=await api(`/api/projects/${encodeURIComponent(projectId)}/theory`); } catch {}
      }
    } finally {
      state.mutating=false;
      if(state.project?.id === projectId) renderTheory();
      syncMutationControls();
    }
  }
  function renderCheckingDerivation(material) {
    let parsed;
    try { parsed = JSON.parse(material.derivation); } catch {}
    if (parsed?.format !== "c-preserved-claim-fields-v1") return `<pre class="theory-raw">${escape(material.derivation)}</pre>`;
    return `<h3>原推导与核查边界</h3><p>${escape(parsed.derivation_verbatim)}</p><p>反例核查：${escape(parsed.counterexample_check)}</p><p>依赖论断：${escape(list(parsed.depends_on_claim_ids).join("、") || "无")}</p><p>待审阅项：${escape(list(parsed.unresolved_questions).join("；"))}</p><p>原核查时间：${escape(parsed.historical_reviewed_at)}；本次保存不增加真实数学审阅次数。</p><details><summary>逐项来源、定位与支持范围（外部声明）</summary>${list(parsed.evidence_refs).filter(e => e && typeof e === "object").map(e => `<article><p>${escape(e.original_path)}</p><p>位置：${escape(e.locator?.text)}；${escape(e.support_boundary)}</p><p>artifact_id：${escape(e.artifact_id)}<br>声明的原件字节 SHA256：${escape(e.byte_sha256 || "unknown")}<br>定位文本 artifact_id：${escape(e.locator?.locator_artifact_id || "unknown")}</p><p>历史模型输入归属：${escape(e.historical_model_input_membership || "unknown")}</p></article>`).join("")}</details>`;
  }
  function renderChecking(workspace, project) {
    if (!workspace.checking) return '<section class="panel theory-checking"><h2>论断与义务核查材料</h2><p>正在读取本项目的卡、路线与义务关联。</p></section>';
    const checking = workspace.checking, records = list(checking.records), targets = list(checking.targets);
    const draft = checkDraft(project.id, "new", checking);
    const caseDraft = checkDraft(project.id, "case-source", checking);
    const input = (d, name, label, max, required = true) => `<label>${label}<textarea name="${name}" rows="2" maxlength="${max}" ${required ? "required" : ""}>${escape(d[name] || "")}</textarea></label>`;
    const select = (d, name, label, values) => `<label>${label}<select name="${name}">${values.map(([value, text]) => `<option value="${escape(value)}" ${d[name] === value ? "selected" : ""}>${escape(text)}</option>`).join("")}</select></label>`;
    const propositions = [["P0","P0 · 原命题/反例"],["P1","P1 · 加强条件充分性"],["P2","P2 · 必要性边界"],["OTHER","其他明确对象"],["H14","H14 · 历史模型论断"],["HISTORICAL","历史事实"],["REVIEW_STATUS","审阅状态"]];
    return `<section class="panel theory-checking"><h2>论断与义务核查材料</h2><p>本地保存 ${records.length} 条材料，${new Set(records.map(r=>r.material.claim_id)).size} 个不同论断。核查意见不认证数学正确性；原义务保持开放、未形式核验。${escape(checking.model_scope || "这些材料不进入模型消息。")}</p><p role="status">${escape(checkMessages[project.id] || "")}</p>
      <details ${caseDraft.title ? "open" : ""}><summary>登记本项目案例来源版本</summary><p>已有 ${list(checking.cases).length} 个来源登记版本。明确登记后可选择案例级目标；不会创建问题卡或证明义务。来源哈希仅为声明；原件读取只针对保存材料中明确关联的固定登记 artifact_id。</p><form class="checking-form" data-check-id="case-source" data-project-id="${escape(project.id)}">${input(caseDraft,"case_id","稳定案例 ID（小写字母、数字、连字符）",80)}${input(caseDraft,"title","案例标题",200)}${input(caseDraft,"source_version","案例来源版本",300)}${input(caseDraft,"source_sha256","声明的源文件字节 SHA256（未知可留空）",64,false)}${input(caseDraft,"source_reference","案例来源说明与位置",2000)}<button type="submit" class="button button-primary">保存案例来源版本</button><button type="button" class="button button-secondary" data-action="check-rebase" data-check-id="case-source">核对后保留草稿并同步版本</button></form></details>
      ${targets.length ? `<details ${draft.claim_text ? "open" : ""}><summary>添加核查材料（选择案例/卡/义务）</summary><form class="checking-form" data-check-id="new" data-project-id="${escape(project.id)}">
      ${select(draft,"target_key","归属层级与实际目标：所属卡、路线与义务 / 案例",targets.map(t => [t.target_key,checkingTargetLabel(t)]))}
      <div class="checking-target">${checkingTarget(targets.find(t => t.target_key === draft.target_key))}</div>
      <div class="theory-fields">${select(draft,"case_key","关联的本项目案例来源版本（明确选择，可空）",[["","未关联案例"],...list(checking.cases).map(c=>[c.case_key,`${c.title} · ${c.source_version}${c.historical ? "（旧源版本）" : ""}`])])}${select(draft,"card_proposition","所属卡标签（案例级选择不归属卡）",[["","不归属卡 · 案例级"],...propositions])}${select(draft,"proposition","实际论证对象",propositions)}${input(draft,"claim_id","稳定论断 ID，如 C01",80)}${input(draft,"claim_text","论断原文",8000)}${input(draft,"assumptions","使用的假设与定义域",4000)}${input(draft,"support_scope","支持范围与不能推出的结论",4000)}${input(draft,"derivation","具体推导或反例核查材料",16000)}${select(draft,"record_origin","记录来源",[["researcher_draft","研究者草稿"],["assistant_check","助手核查（非人工审阅）"],["external_material","外部材料转录"]])}${input(draft,"source_reference","材料来源/版本（未知请明确填写 unknown）",2000)}${select(draft,"note_id","本项目笔记（可不关联）",[["","无笔记 · 来源未核实"],...list(checking.notes).map(n => [n.note_id,`${n.title} · ${n.locator}`])])}${input(draft,"locator","出处定位与阅读范围",2000)}</div>
      <details><summary>外部原件元数据（仅声明，不触发读取）</summary><p>只记录外部声明，不认证字节哈希。不把后补快照当历史模型已读；未知可留空。</p>${input(draft,"artifact_id","artifact_id",200,false)}${input(draft,"original_bytes_sha256","声明的原网页/文件字节 SHA256（非笔记哈希）",64,false)}${input(draft,"acquired_at","声明的取得时间（ISO 含时区）",80,false)}</details>
      <details class="checking-ref-editor"><summary>添加逐项材料引用</summary><p>逐项填写来源身份、版本、定位与支持范围；只保存声明，不注册或读取文件。</p><div class="checking-ref-fields">${renderReferenceEditor(draft)}</div><button type="button" class="button button-secondary" data-action="check-add-reference">增加一项来源</button><button type="button" class="button button-secondary" data-action="check-remove-reference">移除最后一项草稿来源</button></details><p>不同对象可关联：例如 P1 卡内保存 P0 反例，但不能据此证明 P1。保存后原材料不可覆盖，更正请另存一条。</p><button class="button button-primary" type="submit">保存核查材料</button><button class="button button-secondary" type="button" data-action="check-rebase" data-check-id="new">核对后保留草稿并同步版本</button></form></details>` : '<p>先登记本项目案例来源，或保存真实问题卡，即可选择其相应层级；义务级需要已有规划。</p>'}
      ${records.slice().reverse().map(item => {
        const m = item.material, d = checkDraft(project.id,item.id,checking), base = `/api/projects/${encodeURIComponent(project.id)}/theory/checks/${encodeURIComponent(item.id)}/export`;
        return `<details class="checking-record" data-check-record="${escape(item.id)}" ${Object.keys(artifactViews).some(k=>k.startsWith(`${project.id}:${item.id}:`)) || unsavedArtifactFacts(project.id,item.id).length ? "open" : ""}><summary>${escape(m.claim_id)} · ${escape(m.proposition)} · ${escape(item.target.obligation_id || ((item.target.target_scope === "case") ? "案例级" : "卡级"))} · ${item.human_review_status === "recorded_unverified" ? "人工意见已记录，未认证" : "人工审阅 pending"}</summary><p>${escape(m.claim_text)}</p>${checkingTarget(item.target)}${item.case_snapshot && item.target.target_scope !== "case" ? `<details><summary>关联案例来源版本</summary>${checkingCaseSource(item.case_snapshot)}</details>` : ""}${item.association_warning ? `<p class="message is-error">${escape(item.association_warning)}</p>` : ""}${list(item.stale_reasons).length ? '<p class="message is-error">旧关联：卡、证据、研究背景或案例源版本已变化。保留原材料与历史审阅，不自动迁移。</p>' : ""}<p>假设：${escape(m.assumptions)}</p><p>支持范围：${escape(m.support_scope)}</p>${renderCheckingDerivation(m)}${renderArtifactReferences(m)}<p>记录来源：${escape(m.record_origin)}；原件历史声明保持原样，当前核查见下方。</p>${renderArtifactAccess(item,project,checking.evidence_access)}<details><summary>来源版本与原始定位声明</summary><p>材料来源/版本：</p><pre class="theory-raw">${escape(m.source_reference)}</pre><p>原始定位：</p><pre class="theory-raw">${escape(m.locator)}</pre></details><details><summary>完整依据、哈希和历史快照</summary><pre class="theory-raw">${escape(JSON.stringify(item,null,2))}</pre></details>
        <h3>审阅记录 · 不认证身份或正确性</h3>${list(item.reviews).map(r => `<article><p>${escape(r.kind)} · ${escape(r.reviewer)} · ${escape(r.recorded_at)}</p><p>范围：${escape(r.scope)}</p><p>${escape(r.opinion)}</p></article>`).join("") || "<p>pending · 尚无审阅事件。</p>"}
        <form class="checking-form" data-check-id="${escape(item.id)}" data-project-id="${escape(project.id)}">${select(d,"kind","意见类型",[["assistant_check","助手核查"],["human_review","记录外部人工意见（身份未认证）"]])}${input(d,"reviewer","意见提供者（声明，非认证）",200)}${input(d,"scope","实际审阅范围",4000)}${input(d,"opinion","具体意见与待解决问题",8000)}<label><input type="checkbox" name="confirm_record_only" ${d.confirm_record_only ? "checked" : ""} required>确认仅记录意见，不关闭义务或认证证明。</label><button type="submit" class="button button-primary">保存审阅记录</button><button type="button" class="button button-secondary" data-action="check-rebase" data-check-id="${escape(item.id)}">核对后保留草稿并同步版本</button></form><p>保存时间：${escape(item.created_at)}；独立数学审阅 pending。</p><p>${item.target.obligation_id ? "义务 open" : "无绑定义务 · not_applicable"} · not_formally_verified</p><div class="theory-actions"><a class="button button-secondary" download href="${base}?format=json">本条 JSON</a><a class="button button-secondary" download href="${base}?format=md">本条 Markdown</a></div></details>`;
      }).join("")}</section>`;
  }
  async function rebaseCheck(id) {
    if (!state.project || state.mutating || leanBusy()) return;
    const projectId = state.project.id;
    const fresh = await api(`/api/projects/${encodeURIComponent(projectId)}/theory`);
    if (state.project?.id !== projectId) return;
    state.theoryWorkspaces[projectId] = fresh;
    const d = checkDraft(projectId,id,fresh.checking);
    d.expected_revision = id === "new" ? fresh.checking.revision : id === "case-source" ? fresh.checking.case_revision : fresh.checking.records.find(r => r.id === id)?.review_revision;
    if (id === "new") d.context_token = fresh.checking.context_token;
    d.request_id = crypto.randomUUID(); persistCheckDraft(projectId,id,d);
    checkMessages[projectId] = "草稿保留，已同步版本；请再次核对目标、笔记与审阅后保存。";
    captureTheoryDraft(); renderTheory();
  }
  async function saveCheck(form) {
    if (!state.project || form.dataset.projectId !== state.project.id || state.mutating || leanBusy()) return;
    captureCheckDraft(form); captureTheoryDraft();
    const projectId = state.project.id, id = form.dataset.checkId, d = checkDraft(projectId,id,checkingWorkspace());
    let body;
    if (id === "case-source") {
      body = Object.fromEntries(["request_id","expected_revision","case_id","title","source_version","source_reference"].map(k=>[k,d[k]]));
      body.source_sha256 = d.source_sha256 || null;
    } else if (id === "new") {
      body = Object.fromEntries(["request_id","expected_revision","context_token","target_key","claim_id","proposition","card_proposition","claim_text","assumptions","support_scope","derivation","record_origin","source_reference","locator"].map(k => [k,d[k]]));
      body.note_id = d.note_id || null;
      const target = list(checkingWorkspace().targets).find(t=>t.target_key === d.target_key);
      body.target_scope = target?.target_scope || "obligation";
      body.case_key = d.case_key || null;
      body.card_proposition = d.card_proposition || null;
      if (Number(d.ref_count)>0) body.artifact_refs = Array.from({length:Number(d.ref_count)},(_,i)=>Object.fromEntries(["artifact_id","label","source_version","locator","support_scope","origin","original_bytes_sha256","acquired_at"].map(k=>[k,d[`ref_${i}_${k}`] || (["original_bytes_sha256","acquired_at"].includes(k)?null:"")])));
      if (!d.artifact_id && (d.original_bytes_sha256 || d.acquired_at)) { toast("填写原件声明时需要 artifact_id；未知请留空。",true); return; }
      body.artifact = d.artifact_id ? {artifact_id:d.artifact_id, original_bytes_sha256:d.original_bytes_sha256 || null, acquired_at:d.acquired_at || null} : null;
    } else body = Object.fromEntries(["request_id","expected_revision","kind","scope","opinion","reviewer","confirm_record_only"].map(k => [k,d[k]]));
    state.mutating = true; syncMutationControls();
    try {
      const endpoint = id === "case-source" ? "cases" : `checks${id === "new" ? "" : `/${encodeURIComponent(id)}/reviews`}`;
      const result = await api(`/api/projects/${encodeURIComponent(projectId)}/theory/${endpoint}`, {method:"POST",body:JSON.stringify(body)});
      delete checkDrafts[`${projectId}:${id}`]; try { localStorage.removeItem(`yanzheng.checkDraft.${projectId}:${id}`); } catch {}
      if (state.project?.id === projectId) state.project = result;
      checkMessages[projectId] = "已保存；未请求模型，义务仍开放、未形式核验。";
    } catch (error) { checkMessages[projectId] = `${error.message} 本机草稿保留；核对后可显式同步版本。`; toast(checkMessages[projectId],true); }
    finally {
      state.mutating = false; delete state.theoryWorkspaces[projectId];
      if (state.project?.id === projectId) { await loadTheory(true); renderTheory(); }
      syncMutationControls();
    }
  }
  const failureDrafts = {};
  function failureDraft(projectId, item) {
    const key = `${projectId}:${item.id}`;
    if (!Object.hasOwn(failureDrafts, key)) {
      try { failureDrafts[key] = JSON.parse(localStorage.getItem(`yanzheng.failureDraft.${key}`) || "null"); } catch { /* optional local storage */ }
    }
    return failureDrafts[key] || { reason: "", expected_revision: item.review_revision, request_id: crypto.randomUUID() };
  }
  function renderTheoryFailures(workspace, project) {
    const failures = list(workspace.failure_records);
    if (!failures.length) return "";
    const categories = { structural_failure: "结构校验失败", service_failure: "模型服务失败", context_conflict: "上下文冲突" };
    return `<section class="panel theory-failures"><h2>失败材料与具体审阅</h2><p>共 ${failures.length} 条。原错误与人工数学意见分别保存；失败材料不能接受为已证明。</p>${[...failures].reverse().map(item => {
      const draft = failureDraft(project.id, item), capture = item.capture || {};
      return `<details class="theory-failure" data-failure-id="${escape(item.id)}"><summary>${escape(categories[item.category] || item.category)} · ${escape(item.source)} · 命题 v${Number(item.base_card_version)}</summary><p class="message is-error">${escape(item.diagnostic)}</p><p>原调用：${escape(item.source_call_id)} · 提示：${escape(item.prompt_version)} · ${item.source === "historical_replay" ? "历史调用 Token（本轮无新计费）" : "实际总 Token"}：${escape(item.call?.usage?.total_tokens ?? "未知")}</p><p>保存范围：${escape(capture.kind)}；${capture.truncated ? "已截断，不能完整重放" : capture.complete ? "已完整取得" : "未取得正文"}${capture.redacted ? "；凭据回显已脱敏" : ""}。上限 ${Number(capture.limit_characters) || 50000} 字符。</p><details><summary>原文与来源详情</summary><pre class="theory-raw">${escape(capture.text || "（没有可保存的正文）")}</pre><pre class="theory-raw">${escape(JSON.stringify({ call: item.call, historical_origin: item.historical_origin, card_sha256: item.card_sha256, input_sha256: item.input_sha256, capture: { ...capture, text: undefined } }, null, 2))}</pre><details><summary>当时的完整输入上下文</summary><pre class="theory-raw">${escape(JSON.stringify(item.input_messages, null, 2))}</pre></details></details><h3>人工审阅意见 · 未独立核验</h3>${list(item.reviews).map(r => `<p class="theory-review-record">${escape(r.reason)}<small>${escape(date(r.reviewed_at, true))}</small></p>`).join("") || "<p>尚无人工意见；结构失败不能推出命题为假。</p>"}<label>具体反馈<textarea rows="4" maxlength="2000" data-failure-review="${escape(item.id)}" data-project-id="${escape(project.id)}" placeholder="指出原文中的具体步骤、错误原因及需要核查的依据">${escape(draft.reason)}</textarea></label>${draft.expected_revision !== item.review_revision ? '<p class="message is-error">审阅已更新，本机草稿仍保留。请核对历史意见，点击同步版本后提交。</p><button type="button" class="button button-secondary" data-action="failure-rebase" data-failure-id="'+escape(item.id)+'">保留草稿并同步审阅版本</button>' : ""}<div class="theory-actions"><button type="button" class="button button-secondary" data-action="failure-review" data-failure-id="${escape(item.id)}">保存具体反馈</button><a class="button button-secondary" download href="/api/projects/${encodeURIComponent(project.id)}/theory/failures/${encodeURIComponent(item.id)}/export">导出本条原始材料</a><a class="button button-secondary" download href="/api/projects/${encodeURIComponent(project.id)}/theory/failures/${encodeURIComponent(item.id)}/export?format=md">导出本条 Markdown</a></div></details>`;
    }).join("")}</section>`;
  }
  function renderNextContext(projectId) {
    const preview = theoryContextPreviews[projectId];
    if (!preview) return '<p class="theory-notice">先保存命题卡，再检查下一轮材料；检查不会请求模型。</p>';
    const labels = { stale_context: "原卡、研究背景或证据上下文已变化", missing_context_basis: "缺少生成时上下文依据，原件保留", invalid_context_basis: "原输入依据完整性校验失败", no_original_content: "缺少原提交内容", no_review: "尚无具体反馈", no_model_content: "没有模型正文", partial_or_redacted_content: "原文不完整或已脱敏", older_than_latest_two: "不在最近两条适用反馈内", cross_project: "跨项目" };
    return `<details class="theory-next-context" open><summary>下一轮材料预览 · 尚未发送</summary><p>核查材料与其审阅仅本地保存，不进入本次模型消息。</p><p>${preview.blocked ? escape(preview.detail) : `${preview.context_characters} / ${preview.limit_characters} 字符；最近两条适用反馈`}</p>${list(preview.feedback_dispositions || preview.failures).map(item => `<p>${escape(({proposal_rejection:"提议审阅",legacy_rejected_output:"旧结构拒绝",failure_record:"失败材料"})[item.record_kind] || "失败材料")} · ${escape(item.source_call_id || item.record_id || item.failure_id)}：${item.included ? (preview.blocked ? "适用，但总预算阻止发送" : "将带入原文及具体意见") : "不带入 · " + escape(labels[item.exclusion] || item.exclusion)}</p>`).join("")}<details><summary>检查实际将发送的完整消息</summary><pre class="theory-raw">${escape(JSON.stringify(preview.messages, null, 2))}</pre></details></details>`;
  }
  async function inspectNextContext(button) {
    if (!state.project || state.mutating || leanBusy()) return;
    captureTheoryDraft();
    const projectId = state.project.id;
    if (theoryDraft(projectId)) { toast("请先保存命题草稿，再检查下一轮材料。", true); return; }
    const done = busy(button, "检查材料");
    try {
      const preview = await api(`/api/projects/${encodeURIComponent(projectId)}/theory/next-context`);
      theoryContextPreviews[projectId] = preview;
      if (state.project?.id === projectId) renderTheory();
    } catch (error) { toast(error.message, true); }
    finally { done(); syncMutationControls(); }
  }
  async function saveFailureReview(button, rebase = false) {
    if (!state.project || state.mutating || leanBusy()) return;
    const projectId = state.project.id, failureId = button.dataset.failureId;
    const workspace = state.theoryWorkspaces[projectId] || state.project.theory || {};
    const item = list(workspace.failure_records).find(r => r.id === failureId);
    if (!item) return;
    const key = `${projectId}:${failureId}`, draft = failureDraft(projectId, item);
    if (rebase) {
      draft.expected_revision = item.review_revision; draft.request_id = crypto.randomUUID();
      failureDrafts[key] = draft;
      try { localStorage.setItem(`yanzheng.failureDraft.${key}`, JSON.stringify(draft)); } catch {}
      captureTheoryDraft(); renderTheory(); return;
    }
    if (!draft.reason.trim()) { toast("请填写具体审阅意见。", true); return; }
    captureTheoryDraft();
    state.mutating = true; syncMutationControls();
    try {
      const result = await api(`/api/projects/${encodeURIComponent(projectId)}/theory/failures/${encodeURIComponent(failureId)}/reviews`, { method: "POST", body: JSON.stringify(draft) });
      delete failureDrafts[key]; delete theoryContextPreviews[projectId];
      try { localStorage.removeItem(`yanzheng.failureDraft.${key}`); } catch {}
      if (state.project?.id === projectId) state.project = result;
      toast("具体反馈已保存；未请求模型，数学结论仍待核查。");
    } catch (error) { toast(error.message, true); }
    finally {
      state.mutating = false;
      delete state.theoryWorkspaces[projectId];
      if (state.project?.id === projectId) { await loadTheory(true); renderTheory(); }
      syncMutationControls();
    }
  }
  function renderTheory() {
    const target = $("#experiments-content"), project = state.project;
    const tabs = workbenchTabs();
    const exampleButton = `<button type="button" class="button button-secondary" data-action="theory-example">${icon("plus")}创建独立公开案例</button>`;
    const exampleNote = '<p class="theory-notice">公开案例：逐点收敛与一致收敛。用于检查流程可靠性，包含预置资料和待确认修订；不调用模型、不检索、不代表新定理。</p>';
    if (!project) {
      target.innerHTML = tabs + `<section class="panel theory-intro"><span class="section-kicker">FROM CONJECTURE TO ARGUMENT</span><h2>把一个数学想法，拆成能审阅的论证。</h2><p>从研究项目开始，保存定义、假设和目标；让每次修订都能回到具体依据。</p><div class="theory-actions"><button type="button" class="button button-primary" data-action="new">新建研究 ${icon("arrow-right")}</button>${exampleButton}</div>${exampleNote}</section>`;
      syncMutationControls(); return;
    }
    const workspace = state.theoryWorkspaces[project.id] || project.theory || {}, draft = theoryDraft(project.id), card = draft?.card || workspace.card || blankTheoryCard();
    const version = Number(workspace.card_version) || 0, pending = workspace.pending_proposal, notes = list(workspace.evidence_notes), proposals = list(workspace.proposals);
    const stale = draft && draft.baseVersion !== version;
    const picker = `<div class="literature-toolbar"><label class="project-picker" for="experiment-project">当前研究项目<select id="experiment-project"><option value="">请选择研究项目</option>${state.projects.map(item => `<option value="${escape(item.id)}" ${item.id === project.id ? "selected" : ""}>${escape(item.title)}</option>`).join("")}</select></label><button class="button button-secondary" type="button" data-action="return-research">${icon("arrow-left")}返回当前研究</button></div>`;
    const input = (name, rows = 3) => `<label for="theory-${name}" class="${["statement", "target"].includes(name) ? "theory-wide" : ""}"><span>${theoryFields[name]}${["definitions", "assumptions"].includes(name) ? '<small>每行一项</small>' : ""}</span>${["title", "domain"].includes(name) ? `<input id="theory-${name}" name="${name}" maxlength="${name === "title" ? 160 : 300}" required value="${escape(card[name] || "")}" placeholder="${name === "title" ? "例如：连续函数列的极限何时连续？" : "例如：实分析；区间 [0, 1] 上的实值函数"}">` : `<textarea id="theory-${name}" name="${name}" rows="${rows}" maxlength="${{ statement: 4000, target: 2000, definitions: 12000, assumptions: 12000 }[name]}" ${["statement", "target"].includes(name) ? "required" : ""} placeholder="${{ statement: "准确写出待研究命题，包含量词与定义域。", definitions: "例如：逐点收敛是对每个固定 x 分别取极限。", assumptions: "例如：每个 f_n 在定义域上连续。", target: "写出希望证明、解释、修订或寻找反例的具体目标。" }[name]}">${escape(Array.isArray(card[name]) ? card[name].join("\n") : card[name] || "")}</textarea>`}</label>`;
    const exportBase = `/api/projects/${encodeURIComponent(project.id)}/theory/export`;
    const diffValue = value => Array.isArray(value) ? value.join("\n") : value || "（空）";
    const reviewEditor = pending ? `<label class="theory-review-editor" for="theory-review-reason">审阅备注（可选）<textarea id="theory-review-reason" maxlength="2000" rows="3" data-project-id="${escape(project.id)}" data-proposal-id="${escape(pending.id)}" placeholder="例如：第 2 个引理遗漏了定义域条件；请记录你拒绝本次建议的具体理由。">${escape(theoryReviewDrafts[`${project.id}:${pending.id}`] || "")}</textarea><small>拒绝时会随本次建议归档，最多 2000 字。</small></label>` : "";
    const proposal = pending ? `<section class="panel theory-proposal"><div class="theory-section-head"><div><span class="section-kicker">REVIEW BEFORE APPLYING</span><h2>待你确认的修订</h2></div><span class="stage-pill purple">${pending.source === "curated_example" ? "公开案例预置" : "千问建议"} · 尚未应用</span></div><p>${escape(pending.revision_reason)}</p>${renderTheoryProposalMetadata(pending, project)}<p class="theory-notice">基于命题 v${Number(pending.base_card_version) || 0}。${pending.source === "curated_example" ? "这是预置示例，并非本次调用千问生成。" : "模型建议需要审阅；接受后才更新项目命题。"}</p><div class="theory-diff">${list(pending.diff).map(change => `<section><h3>${escape(theoryFields[change.field] || change.field)}</h3><div><article><span>当前版本</span><p>${escape(diffValue(change.before))}</p></article><article><span>建议修订</span><p>${escape(diffValue(change.after))}</p></article></div></section>`).join("") || '<p>本次没有命题字段差异，可审阅证明路线与依据。</p>'}</div><details class="theory-revised-card"><summary>查看完整建议命题 ${icon("chevron")}</summary><dl>${Object.entries(theoryFields).map(([key, label]) => `<div><dt>${label}</dt><dd>${escape(diffValue(pending.revised_card?.[key]))}</dd></div>`).join("")}</dl></details><h3 class="theory-subtitle">建议的证明路线</h3>${renderProofRoutes(pending.proof_routes, true)}${list(pending.search_leads).length ? `<div class="theory-search-leads"><h3>后续检索线索 · 尚未执行查询</h3>${stringList(pending.search_leads)}</div>` : ""}${reviewEditor}<div class="theory-actions"><button type="button" class="button button-primary" data-action="theory-accept" data-proposal-id="${escape(pending.id)}" ${draft ? "disabled" : ""}>${icon("check")}接受修订与路线</button><button type="button" class="button button-secondary" data-action="theory-reject" data-proposal-id="${escape(pending.id)}">拒绝本次建议</button></div><p class="theory-notice">接受表示采用研究规划，不能标记定理已证明。${draft ? "本机还有未保存草稿；接受修订前请先保存或放弃草稿。" : ""}</p></section>` : "";
    target.innerHTML = tabs + picker + renderValidationPanel(project) + `<section class="panel theory-card"><div class="theory-section-head"><div><span class="section-kicker">MATHEMATICAL PROBLEM CARD</span><h2>命题与假设卡</h2></div><span class="stage-pill">${version ? `项目已保存 v${version}` : "尚未保存命题"}</span></div><p class="theory-notice">先写清对象、定义域、量词和目标。命题草稿不会改变已选研究方向；模型修订始终等待你确认。</p>${stale ? `<div class="message is-error">项目命题已更新至 v${version}，本机草稿基于 v${Number(draft.baseVersion)}。请先复制需要保留的内容，再放弃旧草稿以载入最新命题；程序会拒绝旧版本覆盖。</div>` : ""}<form id="theory-card-form"><div class="theory-fields">${input("title")}${input("domain")}${input("statement", 4)}${input("definitions")}${input("assumptions")}${input("target")}</div><div class="theory-actions"><button type="submit" class="button button-primary">${icon("check")}保存命题卡</button>${draft ? '<button type="button" class="button button-secondary" data-action="theory-discard-draft">放弃本机草稿</button>' : ""}<span id="theory-draft-status">${draft ? "本机草稿已恢复 · 尚未保存到项目" : "修改会按项目保留在本机；点击保存后进入项目版本记录"}</span></div></form></section><section class="panel theory-research"><span class="section-kicker">EVIDENCE BEFORE REVISION</span><h2>依据阅读资料，提出下一步。</h2><p>先保存命题卡并检查下一轮材料。再点击请求，才将预览的命题、项目背景、适用反馈与阅读笔记发送至百炼，消耗 API 额度。不会自动检索新文献或接受建议。</p><details class="theory-reading-list"><summary>可用于本次建议的阅读笔记 <span>${notes.length} 条</span>${icon("chevron")}</summary><p>${escape(workspace.evidence_scope || "仅使用可定位的有效确认笔记；关联判断仍需审阅。")}${Number(workspace.omitted_note_count) > 0 ? ` 另有 ${Number(workspace.omitted_note_count)} 条较早笔记未纳入本次请求。` : ""}</p>${notes.length ? notes.map(note => renderTheoryEvidence(note)).join("") : '<p>尚无可引用的确认笔记。可先去文献工作台阅读、核对并记录位置；缺少依据时，建议应保留证据缺口。</p>'}</details>${renderTheoryFeedback(workspace)}${renderNextContext(project.id)}<div class="theory-actions"><button type="button" class="button button-secondary" data-action="theory-preview">检查下一轮材料</button><button type="button" class="button button-primary" data-action="theory-propose">${icon("sparkles")}请千问提出修订</button><button type="button" class="button button-secondary" data-action="literature">${icon("book")}查阅与记录文献</button></div><p class="theory-notice">${state.status?.model?.configured ? `当前模型：${escape(state.status.model.model || "千问")}。` : "千问未配置，可编辑保存并体验独立公开案例。"}证明路线是待核查规划；下方可单独运行固定 Lean 案例；它不核验这些自然语言证明路线。</p><div id="theory-message" class="message" role="alert" ${state.theoryErrors[project.id] || workspace.last_error ? "" : "hidden"}>${escape(state.theoryErrors[project.id] || workspace.last_error?.message || (typeof workspace.last_error === "string" ? workspace.last_error : ""))}</div></section>${renderTheoryFailures(workspace, project)}${renderChecking(workspace, project)}${proposal}<section class="panel theory-confirmed"><div class="theory-section-head"><div><span class="section-kicker">CONTINUE THE ARGUMENT</span><h2>已确认的证明规划</h2></div><span class="stage-pill">未形式核验</span></div>${renderProofRoutes(workspace.proof_routes)}<div class="theory-actions"><a class="button button-secondary" href="${exportBase}?format=md" download>${icon("download")}导出 Markdown</a><a class="button button-secondary" href="${exportBase}?format=json" download>导出完整 JSON</a></div><p class="theory-notice">导出项目已保存的命题、建议与状态；本机未保存草稿不在导出中。</p></section>${leanUI ? leanUI.render(project) : '<section class="panel lean-panel" id="lean-workspace"><h2>Lean 界面未加载</h2><p>请刷新页面；当前命题和理论记录不受影响。</p></section>'}${renderLeanSketchStudio(project)}${renderTheoryProposalHistory(workspace, project)}${renderTheoryVersions(workspace)}<section class="theory-example-block">${exampleButton}${exampleNote}</section>`;
    syncMutationControls();
    const accept = $('[data-action="theory-accept"]'); if (accept && draft) accept.disabled = true;
  }
  async function performTheory(action, button, proposalId = "") {
    if (!state.project || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    const form = $("#theory-card-form");
    const draft = action === "save" ? captureTheoryDraft() : theoryDraft(state.project.id);
    if (action === "save" && !form?.reportValidity()) return;
    if (action === "save" && ["definitions", "assumptions"].some(key => draft.card[key].length > 12 || draft.card[key].some(item => item.length > 1000))) { const error = "定义与假设各最多 12 项，每项最多 1000 字；请分行填写并精简内容。"; message($("#theory-message"), error); toast(error, true); return; }
    if (action === "accept" && draft) { toast("请先保存或放弃本机草稿，再接受修订。", true); return; }
    if (action === "propose" && (!state.status?.model?.configured || theoryDraft(state.project.id) || !theoryContextPreviews[state.project.id] || theoryContextPreviews[state.project.id].blocked)) return;
    const projectId = state.project.id, token = state.opening, base = `/api/projects/${encodeURIComponent(projectId)}/theory`;
    state.mutating = true; state.theoryBusy = true;
    const done = busy(button, action === "propose" ? `${activeProviderName()}正在提出建议` : "正在保存"); syncMutationControls();
    delete state.theoryErrors[projectId];
    try {
      if (action === "save") {
        const saved = await api(`${base}/card`, { method: "POST", body: JSON.stringify({ card: draft.card, expected_version: draft.baseVersion }) });
        if (token !== state.opening || state.project?.id !== projectId) return;
        state.project = saved.project || saved; clearTheoryDraft(projectId); delete theoryContextPreviews[projectId]; delete state.theoryWorkspaces[projectId]; leanUI?.invalidate(projectId);
      }
      if (action !== "save") {
        const path = action === "propose" ? `${base}/propose` : `${base}/proposals/${encodeURIComponent(proposalId)}/${action}`;
        const requestBody = action === "reject" ? { reason: String($("#theory-review-reason")?.value ?? theoryReviewDrafts[`${projectId}:${proposalId}`] ?? "").trim() } : action === "propose" ? { context_token: theoryContextPreviews[projectId].context_token } : {};
        const result = await api(path, { method: "POST", body: JSON.stringify(requestBody) });
        if (token !== state.opening || state.project?.id !== projectId) return;
        state.project = result.project || result; delete state.theoryWorkspaces[projectId]; leanUI?.invalidate(projectId);
        if (action === "reject") delete theoryReviewDrafts[`${projectId}:${proposalId}`];
      }
      toast({ save: "命题已保存，版本记录可恢复。", propose: "修订建议已保存，等待你审阅确认。", accept: "已采用修订与证明规划，仍需数学核查。", reject: "已拒绝本次建议，原命题保留。" }[action]);
    } catch (error) {
      state.theoryErrors[projectId] = error.message;
      try { const latest = await api(`/api/projects/${encodeURIComponent(projectId)}`); if (token === state.opening && state.project?.id === projectId) { state.project = latest.project || latest; delete state.theoryWorkspaces[projectId]; } } catch { /* Preserve the last saved record and local draft. */ }
      if (token === state.opening && state.project?.id === projectId) toast(error.message, true);
    } finally {
      delete theoryContextPreviews[projectId];
      state.mutating = false; state.theoryBusy = false; done(); syncMutationControls();
      if (token === state.opening && state.project?.id === projectId) { renderProject(); await refreshProjects(false); if (state.view === "experiments") { renderExperiments(); await loadTheory(true); } }
    }
  }
  async function createTheoryExample(button) {
    if (state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    captureTheoryDraft();
    const token = state.opening;
    state.mutating = true; const done = busy(button, "正在创建独立案例"); syncMutationControls();
    try {
      const result = await api("/api/theory/examples", { method: "POST", body: JSON.stringify({ name: "uniform-continuity" }) });
      if (token !== state.opening) return;
      state.project = result.project || result; ++state.opening; remember(state.project.id); chooseValidationMode("theory");
      renderProject(); await refreshProjects(false); setView("experiments");
      toast("已创建独立公开案例；原研究项目与本机草稿均保留。");
    } catch (error) { if (token === state.opening) { toast(error.message, true); message($("#theory-message") || $("#global-message"), error.message); } }
    finally { state.mutating = false; done(); syncMutationControls(); }
  }
  const leanSketchTemplates = [
    { id: "pass_budget_compare", domain: "算子预算单调性", title: "随机子空间迭代 2q+2 访问开销严格不等式", defaults: { k: 16, p: 8, q_low: 0, q_high: 2, tactic: "omega" } },
    { id: "grid_cardinality_check", domain: "实验网格防漏乘", title: "多维超参笛卡尔积 d1×d2×d3×repeats 精确恒等核验", defaults: { d1: 3, d2: 3, d3: 3, repeats: 3, claimed_total: 81, tactic: "decide" } },
    { id: "error_budget_split", domain: "全称误差分解", title: "两阶段误差上界 ∀ total, total ≤ e1 + e2 → total ≤ tol", defaults: { stage1_bps: 120, stage2_bps: 80, target_tol_bps: 250, tactic: "omega" } },
    { id: "lora_param_compression", domain: "LoRA 参数压缩界", title: "低秩分解参数量 (d_rows + d_cols)×r < d_rows×d_cols", defaults: { d_rows: 64, d_cols: 64, lora_r: 8, tactic: "decide" } },
  ];
  function renderLeanSketchStudio(project) {
    if (!project || state.status?.cloud_demo) return "";
    const activeTid = state.selectedSketchTemplate[project.id] || "pass_budget_compare";
    const spec = leanSketchTemplates.find(t => t.id === activeTid) || leanSketchTemplates[0];
    const draft = (state.sketchDrafts[project.id] || {})[spec.id] || spec.defaults;
    const fNum = (name, label, min, max, val) => `<label>${label}<input type="number" name="${name}" required min="${min}" max="${max}" step="1" value="${escape(val)}"></label>`;
    let fields = "";
    let previewStmt = "";
    if (spec.id === "pass_budget_compare") {
      const k = Number(draft.k ?? 16), p = Number(draft.p ?? 8), ql = Number(draft.q_low ?? 0), qh = Number(draft.q_high ?? 2);
      fields = `${fNum("k", "目标秩 k (1—512)", 1, 512, k)}${fNum("p", "过采样 p (0—256)", 0, 256, p)}${fNum("q_low", "较少幂迭代 q_low (0—12)", 0, 12, ql)}${fNum("q_high", "较多幂迭代 q_high (0—12)", 0, 12, qh)}`;
      previewStmt = `(2 * ${ql} + 2 < 2 * ${qh} + 2) ∧ ((${k} + ${p}) * (2 * ${ql} + 2) < (${k} + ${p}) * (2 * ${qh} + 2))`;
    } else if (spec.id === "grid_cardinality_check") {
      const d1 = Number(draft.d1 ?? 3), d2 = Number(draft.d2 ?? 3), d3 = Number(draft.d3 ?? 3), r = Number(draft.repeats ?? 3), tot = Number(draft.claimed_total ?? 81);
      fields = `${fNum("d1", "维度 1 取值数", 1, 50, d1)}${fNum("d2", "维度 2 取值数", 1, 50, d2)}${fNum("d3", "维度 3 取值数", 1, 50, d3)}${fNum("repeats", "重复次数 repeats", 1, 20, r)}${fNum("claimed_total", "待核验声称总运行数", 1, 500000, tot)}`;
      previewStmt = `${d1} * ${d2} * ${d3} * ${r} = ${tot}`;
    } else if (spec.id === "error_budget_split") {
      const e1 = Number(draft.stage1_bps ?? 120), e2 = Number(draft.stage2_bps ?? 80), tol = Number(draft.target_tol_bps ?? 250);
      fields = `${fNum("stage1_bps", "阶段一误差上界 e1 (bps)", 0, 100000, e1)}${fNum("stage2_bps", "阶段二误差上界 e2 (bps)", 0, 100000, e2)}${fNum("target_tol_bps", "总目标容忍上限 tol (bps)", 0, 200000, tol)}`;
      previewStmt = `∀ (total : Nat), total ≤ ${e1} + ${e2} → total ≤ ${tol}`;
    } else {
      const dr = Number(draft.d_rows ?? 64), dc = Number(draft.d_cols ?? 64), lr = Number(draft.lora_r ?? 8);
      fields = `${fNum("d_rows", "权重行数 d_rows (8—8192)", 8, 8192, dr)}${fNum("d_cols", "权重列数 d_cols (8—8192)", 8, 8192, dc)}${fNum("lora_r", "LoRA 秩 r (1—1024)", 1, 1024, lr)}`;
      previewStmt = `(${dr} + ${dc}) * ${lr} < ${dr} * ${dc}`;
    }
    const tactic = draft.tactic || spec.defaults.tactic;
    const sketchRuns = list(project.lean_sketch_runs);
    return `<section class="panel lean-sketch-studio" id="lean-sketch-studio">
      <div class="benchmark-section-head"><div><span class="section-kicker">CONTROLLED SKETCH-TO-TACTIC SYNTHESIS · 受控参数化形式合成</span><h2>自定义参数化引理 · Lean 4 参数化核验</h2><p class="theory-notice">填写整数参数。系统构造对应的形式命题，交给 Lean 检查命题或其否定，每次保留代码、耗时与审计结果。</p></div></div>
      <div class="provider-tabs micro-template-tabs" role="tablist">${leanSketchTemplates.map(t => `<button type="button" class="provider-tab ${t.id === spec.id ? "is-active" : ""}" data-action="select-sketch-template" data-template-id="${escape(t.id)}"><div class="provider-tab-top"><strong>${escape(t.domain)}</strong></div><small>${escape(t.title)}</small></button>`).join("")}</div>
      <form id="lean-sketch-form" data-template-id="${escape(spec.id)}">
        <input type="hidden" name="template" value="${escape(spec.id)}">
        <div class="experiment-fields">${fields}<label>白名单证明战术<select name="tactic"><option value="omega" ${tactic === "omega" ? "selected" : ""}>omega（线性整数算术自动决策）</option><option value="decide" ${spec.id === "error_budget_split" ? "disabled" : tactic === "decide" ? "selected" : ""}>decide（可判定命题内核规约）</option></select></label></div>
        <pre class="latex-code-block">theorem VeritheoSketch.synthesized_obligation :\n    ${escape(previewStmt)} := by\n  ${escape(tactic)}</pre>
        <div class="theory-actions"><button type="submit" class="button button-primary" ${state.leanSketchBusy ? "disabled" : ""}>${state.leanSketchBusy ? '<span class="spinner" aria-hidden="true"></span>Lean 4 内核核验中' : `${icon("shield")}提交 Lean 4.33.1 内核实时核验`}</button></div>
      </form>
      ${sketchRuns.length ? `<div class="repro-items-grid" style="margin-top:14px">${[...sketchRuns].reverse().slice(0, 6).map(r => `<article class="repro-item-card ${r.status === "passed" ? "is-yes" : "is-no"}"><div class="repro-item-head"><div><span class="repro-item-code">${escape(r.template_title)} · ${Number(r.duration_ms || 0).toFixed(0)} ms</span><strong><code>${escape(r.statement)}</code></strong></div><span class="validation-status ${r.status === "passed" ? "validation-status-passed" : "validation-status-failed"}">${r.status === "passed" ? "[PASSED] 内核证明通过" : r.status === "refuted" ? (r.checked_polarity === "negation" && r.trust?.passed ? "否定命题已证明" : "旧版未获得否定证明") : escape(r.status)}</span></div><p class="repro-item-evidence">公理闭包：<code>${escape(r.trust?.audit_completed ? list(r.trust.axioms).join(", ") || "未用公理" : "未完成审计")}</code> · 定理 SHA-256：<code>${escape(String(r.synthesized_sha256 || "").slice(0, 16))}...</code></p></article>`).join("")}</div>` : ""}
    </section>`;
  }
  async function runLeanSketch(form) {
    if (!state.project || state.leanSketchBusy || leanBusy()) return;
    const raw = Object.fromEntries(new FormData(form));
    const body = { template: String(raw.template || "pass_budget_compare"), tactic: String(raw.tactic || "omega") };
    for (const [k, v] of Object.entries(raw)) {
      if (k !== "template" && k !== "tactic") body[k] = Number(v);
    }
    const projectId = state.project.id;
    state.sketchDrafts[projectId] = state.sketchDrafts[projectId] || {};
    state.sketchDrafts[projectId][body.template] = raw;
    state.leanSketchBusy = true;
    const btn = $('button[type="submit"]', form);
    const done = btn ? busy(btn, "Lean 4.33.1 内核正在验证") : () => {};
    try {
      const res = await api(`/api/projects/${encodeURIComponent(projectId)}/lean/sketch`, { method: "POST", body: JSON.stringify(body) });
      if (state.project?.id === projectId) {
        state.project.lean_sketch_runs = res.runs || [];
        renderExperiments();
      }
      const st = res.sketch?.status;
      toast(st === "passed" ? `Lean 4 内核盖章通过（耗时 ${Math.round(res.sketch.duration_ms)} ms，零 sorryAx）！` : st === "refuted" ? "Lean 4 内核已拦截证伪：所填参数不等式/计数不成立！" : `核验结束：${st}`, st !== "passed");
    } catch (error) {
      toast(error.message, true);
    } finally {
      state.leanSketchBusy = false;
      done();
    }
  }
  function renderMicroExperimentRun(run, projectId) {
    const number = value => Number.isFinite(value) ? Number(value).toPrecision(4) : "未记录";
    const range = value => value ? `${number(value.median)} [${number(value.min)}, ${number(value.max)}]` : "未记录";
    const succeeded = run.status === "success";
    const base = `/api/projects/${encodeURIComponent(projectId)}/experiments/${encodeURIComponent(run.id)}/export`;
    const metrics = run.metrics || {}, checks = run.checks || {};
    const groups = list(run.groups);
    const primaryHeader = groups[0]?.primary_label || "主评价指标";
    const secondaryHeader = groups[0]?.secondary_label || "辅助评价指标";
    return `<article class="panel experiment-run"><div class="search-run-head"><div><span class="section-kicker">DECLARATIVE MICRO-BENCHMARK · ${escape(run.experiment_type)} · ${escape(date(run.finished_at || run.created_at, true))}</span><h2>${escape(run.template_title || run.selected_topic_snapshot?.title || "声明式数值微实验")}</h2></div><span class="search-status ${succeeded ? "success" : "failed"}">${succeeded ? "不变量核验通过" : "本轮运行失败"}</span></div>${!succeeded ? `<div class="message is-error"><strong>${escape(run.error?.message || "本轮未完成")}</strong></div>` : ""}<div class="archive-stats">${[[metrics.dataset_count ?? metrics.matrix_count, "受控算例"], [metrics.configuration_count, "对照配置"], [metrics.total_run_count ?? metrics.randomized_run_count, "总运行次数"], [checks.passed ? 1 : 0, "不变量通过"]].map(([value, label]) => `<div><strong>${Number(value) || 0}</strong><span>${label}</span></div>`).join("")}</div><div class="experiment-table-scroll" tabindex="0"><table class="experiment-table"><thead><tr><th>算例对象</th><th>方法 / 参数配置</th><th>${escape(primaryHeader)}</th><th>${escape(secondaryHeader)}</th><th>耗时 ms</th></tr></thead><tbody>${groups.map(g => `<tr><td>${escape(g.dataset_name || g.dataset_id)}</td><td>${escape(g.setting)}</td><td>${range(g.primary)}</td><td>${range(g.secondary)}</td><td>${range(g.time_ms)}</td></tr>`).join("")}</tbody></table></div>${list(run.datasets).map(ds => `<p class="experiment-table-note">数据指纹（${escape(ds.name || ds.id)}）：<code>SHA-256 ${escape(ds.matrix_sha256 || "未记录")}</code></p>`).join("")}<details class="record-limitations"><summary>方法学边界与导出原始数据 ${icon("chevron")}</summary>${stringList(run.limitations)}<div class="plan-actions"><a class="button button-secondary button-small" href="${base}?format=csv" download>${icon("download")}下载 CSV 明细</a><a class="button button-secondary button-small" href="${base}?format=json" download>${icon("download")}下载 JSON 契约</a></div></details></article>`;
  }
  function renderExperimentRun(run, projectId) {
    if (run?.experiment_type && run.experiment_type !== "randomized_svd") return renderMicroExperimentRun(run, projectId);
    const number = value => Number.isFinite(value) ? Number(value).toPrecision(4) : "未记录";
    const range = value => value ? `${number(value.median)} [${number(value.min)}, ${number(value.max)}]` : "未记录";
    const succeeded = run.status === "success";
    const base = `/api/projects/${encodeURIComponent(projectId)}/experiments/${encodeURIComponent(run.id)}/export`;
    const metrics = run.metrics || {}, checks = run.checks || {};
    return `<article class="panel experiment-run"><div class="search-run-head"><div><span class="section-kicker">FIXED LOCAL WORKER · ${escape(date(run.finished_at || run.created_at, true))}</span><h2>${escape(run.selected_topic_snapshot?.title || run.selected_topic_snapshot?.topic?.title || "随机低秩逼近实验")}</h2>${checks.spectral_bound_checks ? `<p>本次逐行检验了 ${Number(checks.spectral_bound_checks)} 个投影—截断谱范数上界。CSV 保留两侧数值、正交误差和数值容差。</p>` : ""}</div><span class="search-status ${succeeded ? "success" : "failed"}">${succeeded ? "实际运行完成" : "本轮运行失败"}</span></div>${run.attachment?.selected_topic_matches_current === false ? '<p class="experiment-association">此记录属于运行时的选题快照；当前课题可能已经修订。</p>' : ""}${!succeeded ? `<div class="message is-error"><strong>${escape(run.error?.message || "本轮未完成，请调整参数或稍后重试。")}</strong><p>失败记录已保存，不能据此形成实验结论。</p></div>` : ""}<div class="archive-stats">${[[metrics.matrix_count, "固定数据集"], [metrics.configuration_count, "参数配置"], [metrics.randomized_run_count, "随机运行"], [metrics.baseline_run_count, "基线运行"]].map(([value, label]) => `<div><strong>${Number(value) || 0}</strong><span>${label}</span></div>`).join("")}</div><p class="experiment-check ${checks.passed ? "is-passed" : ""}">${succeeded ? checks.passed ? "程序数值检查通过" : "程序检查未全部通过，请先核查原始数据" : "运行未完成"}${checks.all_numeric_data_finite === true ? " · 数值均有限" : ""}${Number.isInteger(checks.significantly_below_optimum_count) ? ` · 显著低于最优秩误差的异常数量：${checks.significantly_below_optimum_count}` : ""}</p>${list(run.datasets).map(dataset => `<section class="experiment-dataset"><h3>${escape(dataset.name || dataset.id)}</h3><p>尺寸 ${escape(list(dataset.shape).join(" × "))} · 目标秩 ${escape(dataset.target_rank)} · 基线相对 Frobenius 误差 ${number(dataset.baseline?.relative_error)} · 基线耗时中位数 ${number(dataset.baseline?.timing_ms?.median)} ms</p><div class="experiment-table-scroll" tabindex="0" role="region" aria-label="${escape(dataset.name || dataset.id)}配置结果"><table class="experiment-table"><thead><tr><th>p / q</th><th>采样宽度 / 矩阵遍历</th><th>相对误差</th><th>误差 / 基线</th><th>耗时 ms</th></tr></thead><tbody>${list(run.groups).filter(group => group.dataset_id === dataset.id).map(group => `<tr><td>${escape(group.p)} / ${escape(group.q)}</td><td>${escape(group.sample_width)} / ${escape(group.matrix_passes)}</td><td>${range(group.relative_error)}</td><td>${range(group.baseline_error_ratio)}</td><td>${range(group.timing_ms)}</td></tr>`).join("")}</tbody></table></div><p class="experiment-table-note">表内为采样重复的中位数 [最小值, 最大值]。耗时受环境和矩阵规模影响。</p><details class="record-limitations"><summary>数据指纹与构造 ${icon("chevron")}</summary><p class="matrix-fingerprint">SHA-256：${escape(dataset.matrix_sha256)}</p><pre>${escape(typeof dataset.construction === "string" ? dataset.construction : JSON.stringify(dataset.construction || {}, null, 2))}</pre></details></section>`).join("")}<details class="record-limitations"><summary>参数、检查与运行环境 ${icon("chevron")}</summary><pre>${escape(JSON.stringify({ config: run.config, checks: run.checks, environment: run.environment, provenance: run.provenance }, null, 2))}</pre></details><div class="archive-limitations"><h3>结论边界</h3>${stringList(run.limitations || ["仅限当前合成矩阵、参数和运行环境；不代表新算法、一般理论保证或普遍提速。"] )}</div><div class="experiment-downloads"><a class="button button-secondary button-small" href="${base}?format=json" download>${icon("download")}完整 JSON</a><a class="button button-secondary button-small" href="${base}?format=csv" download>逐次结果 CSV</a></div></article>`;
  }
  function captureExperimentDraft() {
    const form = $("#experiment-form");
    if (form && state.project) state.experimentDrafts[state.project.id] = Object.fromEntries(new FormData(form));
    const microForm = $("#micro-experiment-form");
    if (microForm && state.project) {
      const tid = microForm.dataset.templateId;
      state.microExperimentDrafts[state.project.id] = state.microExperimentDrafts[state.project.id] || {};
      state.microExperimentDrafts[state.project.id][tid] = Object.fromEntries(new FormData(microForm));
    }
  }
  async function runMicroExperiment(form) {
    if (!state.project || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    captureExperimentDraft();
    const raw = Object.fromEntries(new FormData(form));
    const parseInts = v => String(v || "").split(/[,，\s]+/).filter(Boolean).map(Number);
    const tid = String(raw.template || "convex_opt");
    const body = { template: tid, repeats: Number(raw.repeats), data_seed: Number(raw.data_seed) };
    if (tid === "convex_opt") {
      body.dim = Number(raw.dim);
      body.steps = Number(raw.steps);
      body.condition_numbers = parseInts(raw.condition_numbers);
    } else if (tid === "lora_rank") {
      body.d_model = Number(raw.d_model);
      body.true_rank = Number(raw.true_rank);
      body.lora_ranks = parseInts(raw.lora_ranks);
      body.noise_std_pct = Number(raw.noise_std_pct);
    } else {
      body.n_samples = Number(raw.n_samples);
      body.landmarks = parseInts(raw.landmarks);
      body.rbf_gamma_tenths = Number(raw.rbf_gamma_tenths);
    }
    if (Object.values(body).flat().some(v => typeof v === "number" && !Number.isInteger(v))) {
      message($("#micro-experiment-message"), "请填写合法整数参数，列表项之间用逗号分隔。");
      return;
    }
    const projectId = state.project.id, token = state.opening;
    state.experimentBusy = true;
    syncMutationControls();
    const submitBtn = $('button[type="submit"]', form);
    const done = submitBtn ? busy(submitBtn, "隔离进程正在运行微实验") : () => {};
    try {
      const updated = await api(`/api/projects/${encodeURIComponent(projectId)}/micro-experiments`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (token === state.opening && state.project?.id === projectId) {
        state.project = updated.project || updated;
        delete state.experimentWorkspaces[projectId];
        await loadExperiments(true);
        toast("声明式微实验已完成并写入独立运行账本。");
      }
    } catch (error) {
      if ($("#micro-experiment-message")) message($("#micro-experiment-message"), error.message);
      toast(error.message, true);
    } finally {
      state.experimentBusy = false;
      done();
      syncMutationControls();
    }
  }
  async function runExperiment(form) {
    if (!state.project || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    captureExperimentDraft();
    const raw = Object.fromEntries(new FormData(form)), body = {};
    const parseValues = value => String(value).split(/[,，\s]+/).filter(Boolean).map(Number);
    for (const key of ["rows", "cols", "rank", "repeats", "data_seed"]) body[key] = Number(raw[key]);
    body.p_values = parseValues(raw.p_values); body.q_values = parseValues(raw.q_values);
    if (Object.values(body).flat().some(value => !Number.isInteger(value)) || !body.p_values.length || !body.q_values.length || body.p_values.length > 3 || body.q_values.length > 3) { message($("#experiment-message"), "请填写整数参数，p 和 q 各填写 1—3 个整数，用逗号分隔。"); return; }
    const projectId = state.project.id, token = state.opening;
    state.experimentBusy = true; syncMutationControls();
    const done = busy($("button[type=submit]", form), "本地实验正在运行");
    let failure = "";
    try {
      const result = await api(`/api/projects/${encodeURIComponent(projectId)}/experiments`, { method: "POST", body: JSON.stringify(body) });
      if (token !== state.opening || state.project?.id !== projectId) { await refreshProjects(false); return; }
      state.project = result.project || result;
      delete state.experimentWorkspaces[projectId];
      renderProject(); await refreshProjects(false);
      const run = list(state.project.experiments).at(-1);
      toast(run?.status === "success" ? "本轮实际结果与参数已保存。" : "实验未完成，失败状态已保存。", run?.status !== "success");
    } catch (error) { failure = error.message; toast(failure, true); }
    finally {
      state.experimentBusy = false; done(); syncMutationControls();
      if (state.view === "experiments" && token === state.opening && state.project?.id === projectId) { await loadExperiments(true); if (failure) message($("#experiment-message") || $("#global-message"), failure); }
    }
  }
  async function reviseFromExperiments(button) {
    if (!state.project || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy() || !state.status?.model?.configured) return;
    const projectId = state.project.id, token = state.opening;
    state.mutating = true; state.generating = true; syncMutationControls();
    const done = busy(button, `${activeProviderName()}正在依据结果修订`);
    try {
      if (state.project.stage === "topic_selected") {
        const reopened = await api(`/api/projects/${encodeURIComponent(projectId)}/reopen`, { method: "POST" });
        state.project = reopened.project || reopened;
        delete state.experimentWorkspaces[projectId];
      }
      const result = await api(`/api/projects/${encodeURIComponent(projectId)}/advance`, { method: "POST", body: "{}" });
      if (token !== state.opening || state.project?.id !== projectId) return;
      state.project = result.project || result; delete state.reasonDrafts[projectId]; delete state.experimentWorkspaces[projectId];
      renderProject(); setView("explore"); await refreshProjects();
      toast("结果摘要已用于修订；请审查后重新选择研究方向。");
    } catch (error) {
      try { const latest = await api(`/api/projects/${encodeURIComponent(projectId)}`); if (token === state.opening && state.project?.id === projectId) state.project = latest.project || latest; } catch { /* Keep the last saved project. */ }
      renderProject(); setView("explore"); message($("#global-message"), error.message); toast(error.message, true);
    } finally { state.mutating = false; state.generating = false; done(); syncMutationControls(); await refreshModelStatus(); }
  }
  async function loadBenchmark(force = false) {
    const target = $("#benchmark-content");
    if (!target) return;
    if (state.benchmark && !force) { renderBenchmark(); return; }
    if (state.benchmarkLoading) return;
    state.benchmarkLoading = true;
    target.innerHTML = `<div class="panel"><p>正在读取五阶验证流水线指标与真实科研任务评估基准……</p></div>`;
    try {
      state.benchmark = await api("/api/evaluation/benchmark");
      const initPid = state.project?.id || state.projects[0]?.id;
      await Promise.allSettled([
        initPid && !state.projectEvaluations[initPid] ? api(`/api/projects/${encodeURIComponent(initPid)}/evaluation`).then(v => { state.projectEvaluations[initPid] = v; }) : Promise.resolve(),
        initPid && !state.reproducibilityAudits[initPid] ? api(`/api/projects/${encodeURIComponent(initPid)}/reproducibility`).then(v => { state.reproducibilityAudits[initPid] = v; }) : Promise.resolve(),
        initPid && !state.falsificationReports[initPid] ? api(`/api/projects/${encodeURIComponent(initPid)}/falsification`).then(v => { state.falsificationReports[initPid] = v; }) : Promise.resolve(),
        initPid && !state.entailmentAudits[initPid] ? api(`/api/projects/${encodeURIComponent(initPid)}/entailment`).then(v => { state.entailmentAudits[initPid] = v; }) : Promise.resolve(),
        initPid && !state.privacyAudits[initPid] ? api(`/api/projects/${encodeURIComponent(initPid)}/privacy-audit`).then(v => { state.privacyAudits[initPid] = v; }) : Promise.resolve(),
        api(`/api/pitfalls${initPid ? `?project_id=${encodeURIComponent(initPid)}` : ""}`).then(v => { state.pitfallLedger = v; }),
      ]);
      renderBenchmark();
    } catch (error) {
      target.innerHTML = `<div class="panel"><p class="message is-error">${escape(error.message)}</p><button type="button" class="button button-secondary" data-action="reload-benchmark">重新加载评估中心</button></div>`;
    } finally {
      state.benchmarkLoading = false;
    }
  }
  async function runProjectEvaluation(projectId, button) {
    if (!projectId) return;
    const done = button ? busy(button, "正在核查项目证据与验证记录") : () => {};
    try {
      const [ev, repro, falsif, entail, priv, pitfalls] = await Promise.all([
        api(`/api/projects/${encodeURIComponent(projectId)}/evaluation`),
        api(`/api/projects/${encodeURIComponent(projectId)}/reproducibility`),
        api(`/api/projects/${encodeURIComponent(projectId)}/falsification`),
        api(`/api/projects/${encodeURIComponent(projectId)}/entailment`),
        api(`/api/projects/${encodeURIComponent(projectId)}/privacy-audit`),
        api(`/api/pitfalls?project_id=${encodeURIComponent(projectId)}`),
      ]);
      state.projectEvaluations[projectId] = ev;
      state.reproducibilityAudits[projectId] = repro;
      state.falsificationReports[projectId] = falsif;
      state.entailmentAudits[projectId] = entail;
      state.privacyAudits[projectId] = priv;
      if (!state.benchmarkProjectId || state.benchmarkProjectId === projectId) state.pitfallLedger = pitfalls;
      if (state.view === "benchmark") renderBenchmark();
      if (button) toast("已更新所选项目的证据、判断与可复现性检查。");
    } catch (error) {
      toast(error.message, true);
    } finally {
      done();
    }
  }
  async function runRedTeamReview(projectId, useModel, button) {
    if (!projectId) return;
    const done = button ? busy(button, useModel ? `${activeProviderName()}红方审稿人正在构造证伪质询` : "正在运行本地符号红方质询") : () => {};
    try {
      const report = await api(`/api/projects/${encodeURIComponent(projectId)}/falsification/red-team`, {
        method: "POST",
        body: JSON.stringify({ use_model: Boolean(useModel) }),
      });
      state.redTeamReports[projectId] = report;
      if (state.view === "benchmark") renderBenchmark();
      toast(report.model_critique ? "红蓝双智能体对抗审稿质询已生成。" : "本地符号红方证伪质询已生成。");
    } catch (error) {
      toast(error.message, true);
    } finally {
      done();
    }
  }
  function renderFalsificationSection(projectId) {
    const falsif = projectId ? state.falsificationReports[projectId] : null;
    const redTeam = projectId ? state.redTeamReports[projectId] : null;
    const probes = list(falsif?.probes);
    const overclaims = list(falsif?.overclaim_warnings);
    return `<section class="panel benchmark-falsification-panel" id="falsification-studio-panel">
      <div class="benchmark-section-head">
        <div>
          <span class="section-kicker">FALSIFICATION-FIRST · RED-TEAM ADVERSARIAL REFEREE</span>
          <h2>「反例优先」有限维证伪探针 & 红蓝双角色审稿博弈</h2>
          <p>针对大模型的“迎合偏见（Sycophancy）”，主动构造带 <code>SHA-256</code> 指纹的有限维反例矩阵/函数探针，并支持一键发起红方审稿人边界质询。</p>
        </div>
        ${projectId ? `<div class="live-audit-controls">
          <button type="button" class="button button-secondary button-small" data-action="run-red-team-local" data-project-id="${escape(projectId)}">生成本地符号红方质询</button>
          <button type="button" class="button button-primary button-small" data-action="run-red-team-model" data-project-id="${escape(projectId)}" ${state.status?.model?.configured ? "" : "disabled"}>${icon("sparkles")}调用 ${escape(activeProviderName())} 红方审稿博弈</button>
        </div>` : ""}
      </div>
      ${overclaims.length ? `<div class="pitfall-alert-box"><strong>迎合/绝对化断言预警（${overclaims.length} 处）：</strong><ul>${overclaims.map(o => `<li>命中「${escape(o.matched_phrase)}」—— ${escape(o.message)} <em>建议：${escape(o.remediation)}</em></li>`).join("")}</ul></div>` : ""}
      ${probes.length ? `<div class="repro-items-grid">${probes.map(p => `<article class="repro-item-card ${p.relevance === "high" ? "is-no" : ""}">
        <div class="repro-item-head">
          <div><span class="repro-item-code">${escape(p.code)} · SHA-256 ${escape(String(p.witness_sha256 || "").slice(0, 12))}...</span><strong>${escape(p.title)}</strong></div>
          <span class="validation-status ${p.relevance === "high" ? "validation-status-review" : "validation-status-passed"}">${p.relevance === "high" ? "当前课题高相关" : "基准反例参照"}</span>
        </div>
        <p class="repro-item-evidence"><strong>证伪目标：</strong>${escape(p.target_claim)}<br><strong>构造与实测：</strong>${escape(p.verdict)}</p>
        <div class="repro-item-fix"><span>防御守卫：${escape(p.recommended_guard)}</span></div>
      </article>`).join("")}</div>` : '<p class="benchmark-empty-note">选择项目后即可自动运行 4 组有限维数值反例探针（重奇异值旋转退化、2/L 步长爆炸、含噪秩膨胀过拟合、高相干均匀采样盲区）。</p>'}
      ${redTeam ? `<div class="red-team-report-box">
        <div class="repro-item-head"><strong>红方审稿人质询报告 · 针对「${escape(redTeam.focus_topic_title)}」</strong><span class="provider-badge">${redTeam.model_critique ? `混合红方 · ${escape(redTeam.model_critique.model)}` : "本地符号红方"}</span></div>
        ${redTeam.model_critique ? `<div class="dual-axis-grid compact">
          <div class="dual-axis-subcard"><h4>潜在致命漏洞假设</h4><p>${escape(redTeam.model_critique.fatal_flaw_hypothesis)}</p><h4>退化边界反例构造</h4><p>${escape(redTeam.model_critique.degenerate_counterexample)}</p></div>
          <div class="dual-axis-subcard"><h4>算力/基线不对称风险</h4><p>${escape(redTeam.model_critique.unfair_baseline_risk)}</p><h4>建议收紧的前置条件</h4><p>${escape(redTeam.model_critique.tightened_assumption)}</p></div>
        </div>` : ""}
        <ul class="axis-check-list">${list(redTeam.challenges).map(c => `<li><div class="axis-check-top"><strong>[${escape(c.dimension)}]</strong><span class="validation-status validation-status-review">${escape(c.severity.toUpperCase())}</span></div><p>${escape(c.challenge)}</p><p class="repro-item-evidence">反证测试建议：${escape(c.counter_experiment)}</p></li>`).join("")}</ul>
      </div>` : ""}
    </section>`;
  }
  function renderPitfallLedgerSection() {
    const ledger = state.pitfallLedger;
    if (!ledger) return "";
    const warnings = list(ledger.active_warnings);
    const entries = list(ledger.entries);
    return `<section class="panel benchmark-pitfall-panel" id="pitfall-ledger-panel">
      <div class="benchmark-section-head">
        <div>
          <span class="section-kicker">NEGATIVE-RESULT & PITFALL LEDGER · 跨项目避坑知识资产库</span>
          <h2>科研「负结果与失败路径」数字资产库（共沉淀 ${Number(ledger.total_entries) || 0} 条 · 工作区自动挖掘 ${Number(ledger.workspace_mined_count) || 0} 条）</h2>
          <p>将工作区中被门禁拦截的幻觉输出、协议漏乘陷阱、未通过的 Lean 形式化尝试与研究者手动否决路线沉淀为可复用资产，在新课题立项时自动触发前瞻避坑预警。</p>
        </div>
      </div>
      ${warnings.length ? `<div class="pitfall-alert-box"><strong>当前活跃项目避坑预警（命中 ${warnings.length} 条历史负结果经验）：</strong><ul>${warnings.map(w => `<li><strong>${escape(w.title)}</strong>（关联词：${escape(list(w.matched_keywords).join("、"))}）→ <em>规避方案：${escape(w.prevention)}</em></li>`).join("")}</ul></div>` : ""}
      <div class="repro-items-grid">${entries.slice(0, 8).map(item => `<article class="repro-item-card">
        <div class="repro-item-head">
          <div><span class="repro-item-code">${escape(item.category_label)} · ${escape(item.witness_ref || "")}</span><strong>${escape(item.title)}</strong></div>
          <span class="stage-pill">${item.origin === "workspace_project" ? "本机项目沉淀" : "经典基准陷阱"}</span>
        </div>
        <p class="repro-item-evidence"><strong>典型症状：</strong>${escape(item.symptom)}<br><strong>根因剖析：</strong>${escape(item.root_cause)}</p>
        <div class="repro-item-fix"><span>避坑指南：${escape(item.prevention)}</span></div>
      </article>`).join("")}</div>
    </section>`;
  }
  function renderReproducibilityAuditCard(repro, projectId) {
    if (!repro) return `<p class="benchmark-empty-note">选择上方研究项目并点击「运行项目检查」，即可生成对齐 NeurIPS / ICML Paper Checklist 的 10 项合规核查表与 LaTeX 复现声明。</p>`;
    const counts = repro.counts || {};
    const statusMap = {
      yes: ["[YES] 已就绪", "passed"],
      partial: ["[PARTIAL] 待补强", "review"],
      no: ["[ACTION] 待补齐", "failed"],
      na: ["[N/A] 不适用", "unknown"],
    };
    const jumpLabels = {
      "experiments-theory": "前往理论与命题卡 ↗",
      "lean-verify": "前往 Lean 4 形式核验 ↗",
      "experiments-numeric": "前往数值对照实验 ↗",
      "literature": "前往文献与原文锚定 ↗",
      "explore": "前往方向与协议比较 ↗",
      "records": "查看调用与研究记录 ↗",
    };
    return `
      <div class="repro-summary-banner">
        <div>
          <span class="section-kicker">NEURIPS / ICML REPRODUCIBILITY CHECKLIST · 10 ITEMS</span>
          <h3>${escape(repro.readiness_label || "可复现性清单审计")}</h3>
          <p>按项目内置清单核查：完全就绪 <strong>${Number(counts.yes) || 0}</strong> 项 · 部分就绪 <strong>${Number(counts.partial) || 0}</strong> 项 · 待补齐 <strong>${Number(counts.no) || 0}</strong> 项</p>
        </div>
        <div class="repro-export-actions">
          <a class="button button-primary button-small" href="/api/projects/${encodeURIComponent(projectId)}/reproducibility-export?format=tex" download>${icon("download")}下载 LaTeX 附录 (.tex)</a>
          <a class="button button-secondary button-small" href="/api/projects/${encodeURIComponent(projectId)}/reproducibility-export?format=md" download>${icon("download")}下载自检报告 (.md)</a>
          <button type="button" class="button button-secondary button-small" data-action="copy-repro-latex" data-project-id="${escape(projectId)}">复制 LaTeX 源码</button>
        </div>
      </div>
      <div class="repro-pillar-row">
        ${list(repro.pillars).map(p => {
          const pct = p.total_count ? Math.round(((p.yes_count + p.partial_count * 0.5) / p.total_count) * 100) : 0;
          return `<div class="repro-pillar-card">
            <div class="repro-pillar-top"><strong>${escape(p.label)}</strong><span>${Number(p.yes_count)}/${Number(p.total_count)} YES</span></div>
            <div class="repro-bar"><i style="width:${pct}%"></i></div>
          </div>`;
        }).join("")}
      </div>
      <div class="repro-items-grid">
        ${list(repro.items).map(item => {
          const [lbl, cls] = statusMap[item.status] || ["待核对", "unknown"];
          return `<article class="repro-item-card is-${escape(item.status)}">
            <div class="repro-item-head">
              <div><span class="repro-item-code">${escape(item.id)} · ${escape(item.neurips_ref)}</span><strong>${escape(item.title)}</strong></div>
              <span class="validation-status validation-status-${cls}">${escape(lbl)}</span>
            </div>
            <p class="repro-item-evidence">${escape(item.evidence)}</p>
            ${item.status !== "yes" ? `<div class="repro-item-fix"><span>补齐建议：${escape(item.remediation)}</span><button type="button" class="text-button" data-action="repro-jump" data-jump="${escape(item.jump_action || "explore")}" data-project-id="${escape(projectId)}">${escape(jumpLabels[item.jump_action] || "前往处理 ↗")}</button></div>` : ""}
          </article>`;
        }).join("")}
      </div>
      <details class="record-limitations repro-latex-preview">
        <summary>预览可直接粘贴至 Overleaf 论文附录的 LaTeX <code>\\section*{Reproducibility Statement}</code> 源码 ${icon("chevron")}</summary>
        <pre class="latex-code-block"><code>${escape(repro.latex_statement || "")}</code></pre>
      </details>
    `;
  }
  async function warmupLeanEngine(button) {
    if (state.leanWarming) return;
    state.leanWarming = true;
    const done = button ? busy(button, "正在预编译 Audit.olean 缓存") : () => {};
    try {
      const res = await api("/api/lean/warmup", { method: "POST", body: "{}" });
      state.leanWarmupResult = res.warmup || null;
      if (state.benchmark && state.leanWarmupResult?.available) {
        state.benchmark.lean_environment.available = true;
      }
      if (state.view === "benchmark") renderBenchmark();
      toast(state.leanWarmupResult?.available
        ? `Lean 4.33.1 预热完成（耗时 ${Math.round(state.leanWarmupResult.duration_ms || 0)} ms，缓存命中：${state.leanWarmupResult.cache_hit ? "是" : "首次编译落盘"}）。`
        : "当前环境暂无法完成 Lean 预热，请检查本机工具链。", !state.leanWarmupResult?.available);
    } catch (error) {
      toast(error.message, true);
    } finally {
      state.leanWarming = false;
      done();
    }
  }
  async function createBenchmarkTaskProject(taskId, button) {
    if (!taskId || state.mutating) return;
    state.mutating = true;
    syncMutationControls();
    const done = button ? busy(button, "正在载入科研基准项目") : () => {};
    try {
      const created = await api(`/api/evaluation/tasks/${encodeURIComponent(taskId)}/create`, { method: "POST", body: "{}" });
      state.project = created.project || created;
      state.benchmarkProjectId = state.project.id;
      remember(state.project.id);
      await refreshProjects(false);
      state.projectEvaluations[state.project.id] = await api(`/api/projects/${encodeURIComponent(state.project.id)}/evaluation`);
      state.reproducibilityAudits[state.project.id] = await api(`/api/projects/${encodeURIComponent(state.project.id)}/reproducibility`);
      renderProject();
      setView("explore");
      toast(`已载入「${state.project.title}」，可直接展开模型验证链或进入实验与 Lean 核验。`);
    } catch (error) {
      toast(error.message, true);
    } finally {
      state.mutating = false;
      done();
      syncMutationControls();
    }
  }
  function renderProjectDualAxisCard(evalReport) {
    if (!evalReport) return `<p class="benchmark-empty-note">选择一个已保存的研究项目并点击「运行双维评估」，即可逐项核查证据可靠性与依证判断合理性。</p>`;
    const ax1 = evalReport.evidence_reliability || {}, ax2 = evalReport.judgment_soundness || {};
    const statusBadge = st => {
      const map = { passed: ["通过", "passed"], failed: ["发现风险", "failed"], needs_review: ["待人工复核", "review"], needs_data: ["待补充材料", "unknown"], not_run: ["尚未执行", "unknown"] };
      const [lbl, cls] = map[st] || ["待核对", "unknown"];
      return `<span class="validation-status validation-status-${cls}">${lbl}</span>`;
    };
    return `<div class="dual-axis-grid">
      <article class="dual-axis-card">
        <div class="dual-axis-head"><div><span class="section-kicker">AXIS I · EVIDENCE RELIABILITY</span><h3>${escape(ax1.title || "维度一：证据是否可靠")}</h3></div><span class="axis-counter">${Number(ax1.passed_count) || 0} / ${Number(ax1.total_count) || 0} 项就绪</span></div>
        <ul class="axis-check-list">${list(ax1.checks).map(c => `<li><div class="axis-check-top"><strong>${escape(c.label)}</strong>${statusBadge(c.status)}</div><p>${escape(c.detail)}</p></li>`).join("")}</ul>
      </article>
      <article class="dual-axis-card">
        <div class="dual-axis-head"><div><span class="section-kicker">AXIS II · JUDGMENT SOUNDNESS</span><h3>${escape(ax2.title || "维度二：判断是否合理")}</h3></div><span class="axis-counter">${Number(ax2.passed_count) || 0} / ${Number(ax2.total_count) || 0} 项合规</span></div>
        <ul class="axis-check-list">${list(ax2.checks).map(c => `<li><div class="axis-check-top"><strong>${escape(c.label)}</strong>${statusBadge(c.status)}</div><p>${escape(c.detail)}</p></li>`).join("")}</ul>
        ${list(ax2.protocol_findings).length ? `<div class="axis-findings"><strong>捕获的数理/协议风险：</strong><ul>${list(ax2.protocol_findings).map(f => `<li><code>${escape(f.rule_id)}</code>：${escape(f.summary)}</li>`).join("")}</ul></div>` : ""}
      </article>
    </div><p class="benchmark-footnote">${escape(evalReport.boundary_note || "")}</p>`;
  }
  function renderEntailmentAndPrivacySection(projectId) {
    const entail = projectId ? state.entailmentAudits[projectId] : null;
    const priv = projectId ? state.privacyAudits[projectId] : null;
    if (!entail && !priv) return "";
    const entItems = list(entail?.items);
    const vault = priv?.vault_summary || {};
    return `<section class="panel benchmark-entailment-panel" id="entailment-privacy-panel">
      <div class="dual-axis-grid">
        <div class="dual-axis-subcard">
          <span class="section-kicker">EDGE CLAIM-QUOTE ENTAILMENT · 端侧零上传语义蕴含审查</span>
          <h4>摘录—论断语义蕴含与过度外推核查（共核查 ${Number(entail?.total_checked) || 0} 条 · 预警 ${Number(entail?.counts?.warnings) || 0} 条）</h4>
          <p class="repro-item-evidence">在本机 CPU 离线检验原文摘录与候选论断的词元/符号重合、量词升级（局部→全局）、数值漂移与极性反转，零手稿外发。</p>
          ${entItems.length ? `<ul class="axis-check-list" style="margin-top:10px">${entItems.slice(0, 5).map(it => `<li>
            <div class="axis-check-top"><strong>${escape(it.target_title)} · ${escape(it.source_id)} (${escape(it.relation)})</strong><span class="validation-status ${it.verdict === "aligned" ? "validation-status-passed" : it.risk_level === "high" ? "validation-status-failed" : "validation-status-review"}">${escape(it.verdict_label)}</span></div>
            <p class="repro-item-evidence"><strong>论断：</strong>${escape(it.claim)}</p>
            ${it.quote_preview ? `<p class="repro-item-evidence"><strong>原文摘录（${escape(it.locator)}）：</strong>“${escape(it.quote_preview)}”</p>` : ""}
            <p class="repro-item-evidence">${escape(list(it.reasons).join("；"))}</p>
          </li>`).join("")}</ul>` : '<p class="benchmark-empty-note">当前项目尚无 supports / limits 引用论断需要蕴含审查。</p>'}
        </div>
        <div class="dual-axis-subcard">
          <span class="section-kicker">HYBRID PRIVACY VAULT · 隐私手稿本地锁仓与出境脱敏</span>
          <h4>端云混合架构隐私锁仓留存率：${Number(vault.local_retention_ratio_pct ?? 0).toFixed(1)}% 数据严格留存本机</h4>
          <p class="repro-item-evidence">本机锁仓资产 ${Number(vault.local_vault_bytes) || 0} B · 最小化上云规划上下文 ${Number(vault.outbound_context_bytes) || 0} B · 敏感特征命中 ${Number(vault.sensitive_pattern_hits) || 0} 处</p>
          <ul style="margin-top:8px">${list(priv?.local_locked_assets).map(a => `<li>${escape(a)}</li>`).join("")}</ul>
          ${list(priv?.sensitive_hits).length ? `<div class="pitfall-alert-box" style="margin-top:10px"><strong>脱敏拦截提示：</strong>检测到 ${list(priv.sensitive_hits).map(h => `${escape(h.label)}(${h.count}) → ${escape(h.replacement)}`).join("，")}</div>` : ""}
          ${priv?.sanitized_excerpt_preview ? `<details class="record-limitations" style="margin-top:10px"><summary>查看脱敏后最小出境符号上下文预览 ${icon("chevron")}</summary><pre class="latex-code-block">${escape(priv.sanitized_excerpt_preview)}</pre></details>` : ""}
        </div>
      </div>
    </section>`;
  }
  function renderBenchmark() {
    const target = $("#benchmark-content");
    if (!target || !state.benchmark) return;
    const data = state.benchmark;
    const metrics = data.metrics || {};
    const historical = metrics.historical;
    const measured = metrics.lean;
    const leanEnv = data.lean_environment || {};
    const witnesses = data.analytical_witnesses || {};
    const pcaW = witnesses.pca_plateau_counterexample || {};
    const rsvdW = witnesses.rsvd_protocol_invariants || {};
    const selectedProjId = state.projects.some(p => p.id === state.benchmarkProjectId) ? state.benchmarkProjectId : state.project?.id || state.projects[0]?.id || "";
    const activeEval = selectedProjId ? state.projectEvaluations[selectedProjId] : null;
    const validLemmas = list(data.lean_cases).filter(c => c.fixture_kind === "valid_proof");

    target.innerHTML = `
      <section class="panel benchmark-hero-panel">
        <div class="benchmark-section-head">
          <div>
            <span class="section-kicker">ARCHITECTURE · MODEL OUTPUT TO VERIFICATION PIPELINE</span>
            <h2>模型输出如何进入五阶受控验证闭环</h2>
            <p>研证拒绝将大模型 JSON 直接展示为“研究结论”，也禁止执行未审计的模型任意代码。先核对提议和原文。数值实验与 Lean 核验按研究问题选用，分别保存运行结果。</p>
          </div>
          <button type="button" class="button button-secondary button-small" data-action="reload-benchmark">刷新基准数据</button>
        </div>
        <ol class="pipeline-arch-grid">
          <li><span class="arch-step">STAGE 01</span><strong>已知题录消歧与契约门禁</strong><p>核对 JSON 字段、项目来源与阅读笔记，登记结构拒绝和提供方截断；通过的输出进入待审预览。</p></li>
          <li><span class="arch-step">STAGE 02</span><strong>原文 SHA-256 与字符区间核验</strong><p>核对上传论文二进制哈希、页文本哈希与 Unicode 精确偏移 <code>[start, end)</code>，并区分“短句指针”与“完整算法/定理支撑覆盖度”。</p></li>
          <li><span class="arch-step">STAGE 03</span><strong>数理与实验协议静态审查</strong><p>在接受前自动核查参数笛卡尔积计数（如 2×3×3×5=90≠45）、幂迭代 2q+2 矩阵访问预算、非零截断 SVD 残差下界与式 (3) 瑞利商方差公式。</p></li>
          <li><span class="arch-step">STAGE 04</span><strong>参数化数值与解析反例检验</strong><p>连接独立隔离进程的随机 SVD 数值执行器（校验正交性偏差与基线单调性）及精确对角谱平台反例核算，分别记录实测条件。</p></li>
          <li><span class="arch-step">STAGE 05</span><strong>受控 Lean 4 核验与人工裁决</strong><p>将证明义务路由至 SHA-256 锁定的 Lean 4.33.1 形式引理库，经内核与公理闭包（零 <code>sorry</code>、零未批公理）审计后，交由研究者作最终采纳裁决。</p></li>
        </ol>
      </section>

      <section class="panel benchmark-lean-panel">
        <div class="benchmark-section-head">
          <div>
            <span class="section-kicker">LEAN 4.33.1 TIMEOUT RESOLUTION & PRECOMPILED AUDITOR</span>
            <h2>Lean 核验记录</h2><p>预热读取固定审计模块。案例限时从导入完成起算，超时位置和证明结果分别记录。</p>
          </div>
          ${!state.status?.cloud_demo ? `<button type="button" class="button button-primary button-small" data-action="lean-warmup" ${state.leanWarming ? "disabled" : ""}>${icon("cpu")}一键预热 Lean 编译缓存</button>` : ""}
        </div>
        <div class="benchmark-kpi-row">
          <div class="benchmark-kpi"><span>本机工具链状态</span><strong>${leanEnv.available ? "Lean 4.33.1 就绪" : "待检测 / 云端禁用"}</strong><small>${escape(leanEnv.toolchain || "leanprover/lean4:v4.33.1")}</small></div>
          <div class="benchmark-kpi"><span>同批提议按当前规则回放</span><strong>${metrics.replay ? `${Number(metrics.replay.passed)} / ${Number(metrics.replay.total)}` : "未记录"}</strong><small><a href="/api/showcase/gate-replay" download>逐次结构校验记录 ↓</a></small></div>
          <div class="benchmark-kpi"><span>历史提议通过结构检查</span><strong>${historical ? `${Number(historical.contract_passed)} / ${Number(historical.total)}` : "未记录"}</strong><small>10 月 23 日的真实模型请求，含截断</small></div>
          <div class="benchmark-kpi"><span>固定正例通过核验</span><strong>${measured ? `${Number(measured.passed)} / ${Number(measured.total)}` : "未记录"}</strong><small>12 月 1 日留档的同机预热测试</small></div>
          <div class="benchmark-kpi"><span>通过正例的墙钟时间中位数</span><strong>${Number.isFinite(measured?.median_ms) ? (measured.median_ms / 1000).toFixed(2) + " s" : "未记录"}</strong><small>完整请求，含准备与核验</small></div>
        </div>
        <div class="benchmark-lemma-list">
          <h3>可选择的固定引理</h3>
          <div class="lemma-cards-grid">
            ${validLemmas.map(item => `<div class="lemma-mini-card"><div class="lemma-mini-top"><code>${escape(item.case_id)}</code><span class="validation-status validation-status-passed">已登记</span></div><strong>${escape(item.label)}</strong><p class="lemma-stmt">${escape(item.statement)}</p>${state.project && !state.status?.cloud_demo ? `<button type="button" class="text-button" data-action="jump-lean-case" data-case-id="${escape(item.case_id)}">在当前项目中运行此引理核验 ↗</button>` : ""}</div>`).join("")}
          </div>
        </div>
      </section>

      <section class="panel benchmark-tasks-panel">
        <div class="benchmark-section-head">
          <div>
            <span class="section-kicker">REAL SCIENTIFIC TASKS · TWO-AXIS BENCHMARK</span>
            <h2>真实科研任务双维评估：证据可靠性 × 依证判断合理性</h2>
            <p>${escape(data.methodology_note || "")}</p>
          </div>
        </div>
        <div class="benchmark-task-cards">
          ${list(data.tasks).map(task => `<article class="benchmark-task-card">
            <div class="benchmark-task-top">
              <div><span class="stage-pill">${escape(task.code)} · ${escape(task.domain)}</span><h3>${escape(task.title)}</h3></div>
              <button type="button" class="button button-primary button-small" data-action="load-benchmark-task" data-task-id="${escape(task.task_id)}">载入此任务到工作台 ${icon("arrow-right")}</button>
            </div>
            <p class="benchmark-paper-ref"><strong>真实文献来源：</strong><a href="${safeUrl(task.paper?.url) || "#"}" target="_blank" rel="noopener noreferrer">${escape(task.paper?.title)} ↗</a> · <code>${escape(task.paper?.version)}</code> · 核对范围：${escape(task.paper?.reviewed_pages)}</p>
            <p class="benchmark-question"><strong>核心科研问题：</strong>${escape(task.research_question)}</p>
            <div class="dual-axis-grid compact">
              <div class="dual-axis-subcard">
                <h4>维度一：系统提供的证据是否可靠</h4>
                <ul>${list(task.evidence_reliability?.highlights).map(h => `<li>${escape(h)}</li>`).join("")}</ul>
              </div>
              <div class="dual-axis-subcard">
                <h4>维度二：基于证据作出的判断是否合理（正反对照）</h4>
                <p class="axis-sub-label">已识别的判断风险</p>
                <ul class="issue-list">${list(task.judgment_soundness?.historical_unrevised_issues).map(h => `<li>${escape(h)}</li>`).join("")}</ul>
                <p class="axis-verdict"><strong>修订方案 </strong>${escape(task.judgment_soundness?.corrected_protocol_verdict)}</p>
                <p class="axis-lean-links">关联 Lean 4 引理：${list(task.judgment_soundness?.linked_lean_cases).map(cid => `<code>${escape(cid)}</code>`).join(" ")}${task.judgment_soundness?.supports_live_numerical_experiment ? ' · <span class="provider-badge">支持一键数值 SVD 实验</span>' : ""}</p>
              </div>
            </div>
          </article>`).join("")}
        </div>
        <details class="record-limitations witness-details">
          <summary>查看独立解析反例与协议不变量精确核算结果（零模型依赖） ${icon("chevron")}</summary>
          <div class="dual-axis-grid compact">
            <div class="dual-axis-subcard">
              <h4>Task A · 随机 SVD 非零残差下界与网格不变量</h4>
              <p>测试矩阵 <code>${escape(rsvdW.matrix)}</code> 最优秩-1 谱残差 = <strong>${escape(rsvdW.best_rank1_spectral_residual)}</strong>（绝对零残差不可达）；完整配置数 = <strong>${escape(rsvdW.exact_grid_count)}</strong> 组；各幂次块乘次数：<code>${escape(JSON.stringify(rsvdW.block_multiplies_by_q || {}))}</code>。</p>
            </div>
            <div class="dual-axis-subcard">
              <h4>Task B · 奇异值平台对角反例 AAᵀ = diag(10, 10, 1)</h4>
              <p>取候选主成分 <code>${escape(pcaW.chosen_basis_vector)}</code>：谱残差平方 = <strong>${escape(pcaW.spectral_residual_squared)}</strong>（恰好等于最优秩-1 谱残差平方 <strong>${escape(pcaW.optimal_spectral_residual_squared)}</strong>），但捕获方差仅为 <strong>${escape(pcaW.captured_variance)}</strong>（最优为 <strong>${escape(pcaW.optimal_captured_variance)}</strong>，逐分量方差误差 = <strong>${escape(pcaW.per_vector_variance_error)}</strong>），严格证伪“单一谱残差近优即可保证 PCA 主成分质量”。</p>
            </div>
          </div>
        </details>
      </section>

      <section class="panel benchmark-live-audit" id="live-project-audit-panel">
        <div class="benchmark-section-head">
          <div>
            <span class="section-kicker">LIVE WORKSPACE AUDIT & NEURIPS / ICML REPRODUCIBILITY CHECKLIST</span>
            <h2>项目实时双维体检 & 可复现性自检</h2>
            <p>对工作台中任意研究项目同步执行「证据可靠性 × 判断合理性」双维审查，并生成 10 项项目自检记录，可导出 LaTeX 复现声明。</p>
          </div>
          <div class="live-audit-controls">
            <select id="benchmark-project-picker" aria-label="选择要评估的研究项目">
              ${state.projects.length ? state.projects.map(p => `<option value="${escape(p.id)}" ${p.id === selectedProjId ? "selected" : ""}>${escape(p.title || p.initial_idea)}</option>`).join("") : '<option value="">当前暂无已保存项目（可从上方载入基准任务）</option>'}
            </select>
            <button type="button" class="button button-primary button-small" data-action="run-project-evaluation" ${state.projects.length ? "" : "disabled"}>运行项目检查</button>
          </div>
        </div>
        ${selectedProjId ? `<p><a class="button button-secondary button-small" href="/static/proposal-review.html?project=${encodeURIComponent(selectedProjId)}">交给 Codex 审阅 ↗</a></p>` : ""}
        <div id="live-project-audit-body">${renderProjectDualAxisCard(activeEval)}</div>
        <div class="repro-audit-section" id="reproducibility-audit-section">
          ${renderReproducibilityAuditCard(selectedProjId ? state.reproducibilityAudits[selectedProjId] : null, selectedProjId)}
        </div>
      </section>
      ${renderFalsificationSection(selectedProjId)}
      ${renderEntailmentAndPrivacySection(selectedProjId)}
      ${renderPitfallLedgerSection()}
    `;
  }
  async function loadLibrary(force = false) {
    if (state.library && !force) { renderLibrary(); return; }
    if (state.libraryLoading) return;
    state.libraryLoading = true;
    $("#library-content").innerHTML = '<div class="loading-state"><span class="spinner" aria-hidden="true"></span>正在读取已有案例与证据……</div>';
    try { state.library = await api("/api/library"); renderLibrary(); }
    catch (error) { $("#library-content").innerHTML = `<div class="message is-error">${escape(error.message)}</div><button class="button button-secondary" type="button" data-action="reload-library">重试读取</button>`; }
    finally { state.libraryLoading = false; }
  }
  function artifactLink(id, label = "下载原始 JSON") { return `<a class="button button-secondary button-small" href="/api/library/artifacts/${encodeURIComponent(id)}" download>${icon("download")}${escape(label)}</a>`; }
  function renderLibrary() {
    const library = state.library;
    if (!library) return;
    const experiment = library.experiment, sources = list(library.literature), cases = list(library.cases);
    const category = { award: "获奖案例", research: "科研系统", product: "产品案例" };
    $("#library-content").innerHTML = `<div class="workflow-link"><div><strong>从已有证据学习，把问题带回研究。</strong><p>此页只读取此前保存的档案，不重新检索或执行实验。</p></div><button class="button button-primary" type="button" data-action="new">从一个问题开始 ${icon("arrow-right")}</button></div>${list(library.limitations).length ? `<div class="archive-notice">${stringList(library.limitations)}</div>` : ""}${experiment ? `<section class="panel archived-experiment"><div class="search-run-head"><div><span class="section-kicker">ARCHIVED EXPERIMENT · ${escape(date(experiment.created_at, true))}</span><h2>${escape(experiment.title)}</h2></div><span class="stage-pill">已保存实验</span></div><div class="archive-stats">${[[experiment.matrix_count, "固定矩阵"], [experiment.configuration_count, "配置组合"], [experiment.randomized_run_count, "随机运行"], [experiment.baseline_run_count, "基线运行"]].map(([count, label]) => `<div><strong>${Number(count) || 0}</strong><span>${label}</span></div>`).join("")}</div><p>矩阵尺寸 ${escape(list(experiment.shape).join(" × "))} · 目标秩 ${escape(experiment.target_rank)} · 本轮没有新执行实验。</p><details class="record-limitations"><summary>矩阵与可追溯信息 ${icon("chevron")}</summary>${list(experiment.matrices).map(matrix => `<div class="matrix-record"><strong>${escape(matrix.name || matrix.id)}</strong><p>ID：${escape(matrix.id)}</p><code>SHA-256：${escape(matrix.matrix_sha256)}</code></div>`).join("")}</details><div class="archive-limitations"><h3>这些数据能说明什么</h3>${stringList(experiment.limitations)}</div>${experiment.artifact_id ? artifactLink(experiment.artifact_id, "下载实验原始数据") : ""}</section>` : '<div class="archive-notice">实验档案暂不可用，未显示推测的运行数据。</div>'}<section class="panel archived-reading"><span class="section-kicker">PREVIOUS CONTENT REVIEW</span><h2>已有阅读记录</h2><p>阅读等级和位置沿用此前记录，不代表本项目刚刚读取或验证了论文。</p>${sources.length ? sources.map(source => `<details class="archived-source"><summary><span>${escape(source.title)}<small>${sourceVerification(source.verification)}</small></span>${icon("chevron")}</summary>${renderSource(source)}<div class="archive-evidence"><h3>此前记录的内容关联</h3>${renderEvidence({ evidence: source.evidence || [] }, { sources: [source] })}</div>${source.artifact_id ? artifactLink(source.artifact_id, "下载阅读与检索记录") : ""}</details>`).join("") : '<p>当前没有可展示的已读资料。</p>'}</section><div class="direction-head library-cases-head"><h3>真实案例与架构启发</h3><span>核查日期：${escape(library.case_reviewed_on || "未记录")}</span></div><p class="literature-record-note">分别标明获奖、研究与产品案例。来源的实际阅读范围决定本页的说明边界。</p><div class="case-grid">${cases.map(item => `<article class="panel case-card"><div class="case-card-top"><span class="stage-pill">${category[item.category] || "案例"}</span><span>${escape(item.status_label)}</span></div><h2>${escape(item.name)}</h2><p>${escape(item.problem)}</p><h3>工作流程</h3>${stringList(item.pipeline, true)}<h3>可以带回研证的做法</h3><p>${escape(item.takeaway)}</p><details class="record-limitations"><summary>边界与来源 ${icon("chevron")}</summary>${stringList(item.limits)}${list(item.sources).map(source => { const url = safeUrl(source.url); return `<div class="case-source">${url ? `<a href="${url}" target="_blank" rel="noopener noreferrer">${escape(source.title)} ↗</a>` : `<span>${escape(source.title)}</span>`}<p>实际阅读范围：${escape(source.read_scope || "未记录")}</p></div>`; }).join("")}</details></article>`).join("")}</div><section class="panel archive-downloads"><span class="section-kicker">ORIGINAL ARTIFACTS</span><h2>完整档案</h2><p>下载原始记录，查看字段、来源与此前执行事实。</p><div>${list(library.artifacts).map(artifact => artifactLink(artifact.id, artifact.title)).join("")}</div></section>`;
  }
  function renderCapabilities() {
    const status = state.status;
    if (!status) return;
    const capabilities = status.capabilities || {}, model = status.model || {};
    const providerLabel = activeProviderName();
    const serviceLabel = activeServiceName();
    const available = [status.storage === "sqlite" ? "真实本地保存：简报、回答、选择、题录、阅读笔记与实验可恢复导出" : null, capabilities.literature_search === "available" ? "公开题录检索：Crossref / arXiv，记录成功、无结果与失败" : null, capabilities.reading_notes ? "用户确认阅读：分开保存摘要或相关正文的笔记、位置和日期" : null, capabilities.theory_workspace ? "理论论证：命题版本、阅读依据、待确认修订、引理依赖与证明缺口" : null, capabilities.experiments === "randomized_svd" ? "本地首轮实验：已选的随机低秩方向可运行固定 SVD 对照，记录误差、耗时与检查" : "浏览已有阅读、实验与案例档案"].filter(Boolean);
    const configBtn = !status.cloud_demo ? `<button type="button" class="button button-primary button-small" data-action="open-model-config">配置 DeepSeek / API Key</button>` : "";
    $("#capability-content").innerHTML = `<span class="section-kicker">CURRENT VERSION · ${escape(status.version)}</span><h2>能力与实际完成程度</h2><h3>已经可用</h3><ul>${available.map(item => `<li>${icon("check")}${escape(item)}</li>`).join("")}</ul><h3>Skill 驱动多模型协同流程（DeepSeek / 千问）</h3><p class="about-model-state">${escape(modelStateLabel())}${model.configured ? ` · ${escape(model.model || providerLabel)}` : ""}</p><p class="about-disclosure">${model.configured ? `${escape(providerLabel)} 按 Skill 规则判断：信息不足时提出少量澄清问题，信息足够时生成候选，并依据补充资料、题录、用户阅读笔记或实验摘要修订。返回结果经后端校验，推荐不会自动成为已选课题。` : "可在网页「模型配置」中直接填写 DeepSeek API Key 或百炼密钥（仅写入本机 webapp/.env，不向网页回显）。未配置时可体验本地规则流程。"}</p><p class="about-disclosure">新建时可选择模型辅助（DeepSeek / 千问）或本地演示。每次模型调用会把简报、回答及本项目相关资料发送至${escape(serviceLabel)}并消耗额度；查询、保存笔记和本地实验各有独立日志。</p><div class="mode-popover-actions">${configBtn}<button type="button" class="button button-secondary button-small" data-action="refresh-model-status">刷新配置状态</button></div><h3>当前边界</h3><ul class="planned">${["模型不自动读取论文全文，阅读范围由用户确认", "数值实验支持固定随机低秩逼近；理论工作台另提供固定 Lean 案例入口，可用性由其环境状态确认", "数值检查不等于独立科学复核，新算法与一般性结论仍需验证", "理论路线仍待形式核验；固定 Lean 案例单独运行，通过只针对记录中的形式陈述", "魔搭创空间在线发布仍待完成"].map(item => `<li>${icon("circle")}${item}</li>`).join("")}</ul><p class="about-disclosure">题录返回、内容阅读、科学论断支持和实验验证是不同状态。历史档案与本项目新执行结果分别保存。</p>`;
    $("#mode-label").textContent = modelStateLabel();
    $("#mode-title").textContent = model.configured ? `Skill 驱动 · ${providerLabel} (${model.model})` : "Skill 驱动 · 多模型与本地协同";
    $("#mode-description").textContent = model.configured
      ? `当前启用 ${providerLabel}（${model.model}）判断需要澄清还是形成候选；之后连接真实题录、阅读笔记与固定本地实验。选择研究方向始终由你完成。`
      : "支持直接配置 DeepSeek（deepseek-chat / deepseek-reasoner）或通义千问；未配置时可用本地规则整理问题。";
    $(".version").textContent = `v${status.version}`;
    renderIntakeMode();
  }
  function renderIntakeMode() {
    const field = $("#planning-mode"), configured = !!state.status?.model?.configured;
    if (!field) return;
    const providerLabel = activeProviderName();
    const modelId = state.status?.model?.model;
    const skillOption = $("option[value=skill]", field);
    if (skillOption) {
      skillOption.disabled = !configured;
      skillOption.textContent = configured ? `模型辅助 · ${providerLabel}${modelId ? ` (${modelId})` : ""}` : "模型辅助 · DeepSeek / 千问（需先配置）";
    }
    if (!field.dataset.chosen) field.value = configured ? "skill" : "demo";
    if (!configured && field.value === "skill") field.value = "demo";
    $("#intake-model-notice").textContent = field.value === "skill"
      ? `创建研究会把简报发送至${activeServiceName()}，调用一次 ${providerLabel} 并消耗 API 额度。输入先保存，结果经你审阅后应用。`
      : "本地体验用固定规则整理问题，不调用外部模型；点击右上角「配置模型与 API Key」即可接入 DeepSeek。";
  }
  function filteredProjects() {
    const query = projectFilters.query.trim().toLocaleLowerCase("zh-CN");
    return state.projects.filter(project => (projectFilters.stage === "all" || project.stage === projectFilters.stage) && (!query || [project.title, project.initial_idea, project.selected_topic_title].filter(Boolean).join(" ").toLocaleLowerCase("zh-CN").includes(query)));
  }
  function renderProjectCards(projects) {
    if (!projects.length) return `<div class="empty-state small-empty"><h2>没有找到匹配的研究</h2><p>换一个关键词，或清除筛选查看全部项目。</p><button type="button" class="button button-secondary" data-action="clear-project-filters">清除筛选</button></div>`;
    const nextSteps = { clarifying: "补充条件，明确研究问题", directions_ready: "核对依据，比较候选方向", topic_selected: "继续验证，完善首轮计划" };
    return `<div class="projects-grid">${projects.map(project => `<article class="panel project-card ${project.id === state.project?.id ? "is-active-project" : ""}"><div class="project-card-top">${stagePill(project.stage)}<time datetime="${escape(project.updated_at)}">${escape(date(project.updated_at))}</time></div><h2>${escape(project.title)}</h2><p>${escape(project.initial_idea)}</p>${project.selected_topic_title ? `<div class="project-selected">已选：${escape(project.selected_topic_title)}</div>` : ""}<p class="project-card-next"><span>下次继续</span>${escape(nextSteps[project.stage] || "回看记录，确认下一步")}</p><div class="project-card-bottom"><span>${project.id === state.project?.id ? "当前打开" : `${Number(project.topic_count) || 0} 个候选方向`}</span><button class="text-button" type="button" data-action="open" data-project-id="${escape(project.id)}" aria-label="继续研究：${escape(project.title)}">继续研究 ${icon("arrow-right")}</button></div></article>`).join("")}</div>`;
  }
  function renderBackupControls() {
    return `<details class="project-data-tools"><summary>备份与恢复 ${icon("chevron")}</summary><p>备份研究记录，便于换机或留存。恢复只新增缺失研究，同 ID 的现有记录保留。备份包含研究内容，请妥善保管；不含应用配置中的模型密钥、原件文件或机器配置。</p><div class="project-data-buttons"><a class="button button-secondary button-small" href="/api/backups/export" download>${icon("download")}下载工作空间备份</a><button type="button" class="button button-secondary button-small" data-action="restore-backup">选择 JSON 备份并恢复</button><input id="backup-file" type="file" accept=".json,application/json" hidden aria-label="选择研证工作空间备份"></div><p id="backup-feedback" class="backup-feedback ${backupFeedback.isError ? "is-error" : ""}" role="status" ${backupFeedback.message ? "" : "hidden"}>${escape(backupFeedback.message)}</p></details>`;
  }
  function renderProjectResults() {
    const target = $("#project-results"), count = $("#project-filter-count");
    const projects = filteredProjects();
    if (target) target.innerHTML = renderProjectCards(projects);
    if (count) count.textContent = `显示 ${projects.length} / ${state.projects.length} 个研究`;
  }
  function renderProjects() {
    $("#project-list").innerHTML = `${renderBackupControls()}${state.projects.length ? `<div class="project-list-tools"><label for="project-search"><span class="sr-only">搜索研究标题、想法或已选方向</span><input id="project-search" type="search" placeholder="搜索标题、想法或已选方向" value="${escape(projectFilters.query)}" autocomplete="off"></label><label for="project-stage-filter"><span class="sr-only">按研究阶段筛选</span><select id="project-stage-filter"><option value="all" ${projectFilters.stage === "all" ? "selected" : ""}>全部阶段</option>${["clarifying", "directions_ready", "topic_selected"].map(stage => `<option value="${stage}" ${projectFilters.stage === stage ? "selected" : ""}>${stageInfo(stage)[0]}</option>`).join("")}</select></label><span id="project-filter-count" role="status">显示 ${filteredProjects().length} / ${state.projects.length} 个研究</span></div><div id="project-results">${renderProjectCards(filteredProjects())}</div>` : empty("folder", "给你的第一个问题建个家", "创建研究后，问题、论文、选择与计划会自动保存在这里，也可以从上方恢复已有备份。")}`;
    syncMutationControls();
  }
  async function restoreBackup(file, input) {
    if (!file || state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    const showFeedback = (content, isError = false) => {
      backupFeedback.message = content; backupFeedback.isError = isError;
      const target = $("#backup-feedback");
      if (target) message(target, content, isError);
    };
    if (file.size > 20 * 1024 * 1024) { showFeedback("备份超过 20 MiB，请选择未修改的研证 JSON 备份。", true); if (input) input.value = ""; return; }
    state.mutating = true; syncMutationControls();
    showFeedback("正在检查并恢复备份；现有研究会保留。");
    try {
      const raw = await file.text();
      let payload;
      try { payload = JSON.parse(raw); } catch { throw new Error("这不是可读取的 JSON 备份，请重新下载或选择原备份文件。"); }
      if (!payload || typeof payload !== "object" || Array.isArray(payload)) throw new Error("请选择研证导出的完整 JSON 备份。");
      // Preserve the original JSON so the server can reject duplicate fields.
      const result = await api("/api/backups/restore", { method: "POST", body: raw });
      const summary = `已恢复 ${Number(result.imported_count) || 0} 个研究，跳过 ${Number(result.skipped_count) || 0} 个已有研究。`;
      showFeedback(summary + (list(result.warnings).length ? ` ${list(result.warnings).join(" ")}` : " 历史记录作为备份快照保留，请重新核对关键依据。"));
      try { await refreshProjects(false); }
      catch { showFeedback(summary + " 列表暂未刷新，请重新打开研究项目查看；不要重复恢复。", true); }
    } catch (error) { showFeedback(error.message, true); }
    finally {
      state.mutating = false; if (input) input.value = ""; syncMutationControls();
      if (state.view === "projects") { const feedback = $("#backup-feedback"); if (feedback) feedback.closest("details").open = true; }
    }
  }
  function renderRecords() {
    if (!state.projects.length) { $("#records-content").innerHTML = empty("history", "还没有研究记录。", "创建一个研究，记录会随你的每一步自动保存。"); return; }
    const project = state.project;
    if (!project) {
      $("#records-content").innerHTML = `<div class="records-toolbar"><label>选择一个研究项目<select id="record-project"><option value="">请选择项目</option>${state.projects.map(item => `<option value="${escape(item.id)}">${escape(item.title)}</option>`).join("")}</select></label></div>${empty("history", "先选择一个研究项目。", "查看问答、候选方向和选题的完整来路。", false)}`;
      return;
    }
    const selected = project.stage === "topic_selected";
    const actions = { theory_card_saved: "保存数学命题卡", theory_proposal_created: "生成待确认的命题修订", theory_proposal_accepted: "接受命题修订与证明规划", theory_proposal_rejected: "拒绝本次命题建议", theory_proposal_failed: "命题修订本次未完成", theory_example_created: "创建独立公开论证案例", created: "开始研究", project_created: "开始研究", answered: "补充澄清回答", answers_submitted: "补充澄清回答", clarified: "澄清完成", directions_generated: "整理候选方向", topic_selected: "选择研究方向", selected: "选择研究方向", reopened: "重新比较方向", directions_reopened: "重新比较方向", literature_searched: "保存独立文献查询", model_generated: "千问生成候选方向", model_call_failed: "千问调用未成功", qwen_generated: "千问生成候选方向", qwen_generation_failed: "千问生成未完成", qwen_directions_generated: "千问生成候选方向", skill_workflow_applied: "保存校验后的研究进展", skill_workflow_failed: "Skill 流程本次未完成", workflow_advanced: "更新 Skill 研究流程", workflow_failed: "Skill 流程未完成", workflow_input_saved: "保存研究补充输入", skill_input_saved: "保存当前科研输入", reading_note_added: "保存用户确认的阅读笔记", experiment_completed: "完成本地实验", experiment_failed: "本地实验未完成", qwen_generation_not_applied: "千问结果未应用" };
    const historyItems = list(project.history);
    $("#records-content").innerHTML = `<div class="records-toolbar"><label for="record-project">当前研究<select id="record-project">${state.projects.map(item => `<option value="${escape(item.id)}" ${item.id === project.id ? "selected" : ""}>${escape(item.title)}</option>`).join("")}</select></label><div class="record-actions"><button type="button" class="button button-secondary button-small" data-action="open-reproducibility-audit">${icon("shield")}顶会可复现性审计</button><button type="button" class="button button-secondary button-small" data-action="download-decision-package-tex" ${selected ? "" : 'disabled aria-describedby="record-note"'}>${icon("download")}LaTeX 立项包 (.tex)</button><button type="button" class="button button-secondary button-small" data-action="download-reproducibility-md">${icon("download")}可复现性报告 (.md)</button><button type="button" class="button button-secondary button-small" data-action="download-reproducibility-tex">${icon("download")}LaTeX 附录 (.tex)</button><button type="button" class="button button-secondary button-small" data-action="download-json">${icon("download")}导出 JSON</button><button type="button" class="button button-secondary button-small" data-action="download-plan" ${selected ? "" : 'disabled aria-describedby="record-note"'}>导出计划</button></div></div><section class="panel history-panel"><h2>${escape(project.title)}</h2><ol class="history-list">${historyItems.map(item => `<li><time datetime="${escape(item.created_at)}">${escape(date(item.created_at, true))}</time><strong>${escape(actions[item.action] || "研究记录更新")}</strong><p>${escape(item.summary)}</p></li>`).join("")}</ol>${historyItems.length ? "" : '<p class="panel-subtitle">暂时没有事件记录。</p>'}</section>${renderModelCalls(project)}<p class="record-note" id="record-note">${selected ? "完整记录包含原始想法、澄清问答、候选方向与选择依据。" : "选择方向后，就可以导出首轮计划。"}</p>`;
  }
  function renderModelCalls(project) {
    const calls = list(project.model_calls);
    const tokenCount = value => Number.isInteger(value) && value >= 0 ? String(value) : "未返回";
    return `<section class="panel model-call-panel"><span class="section-kicker">MODEL CALL HISTORY</span><h2>模型调用记录</h2>${calls.length ? [...calls].reverse().map(call => `<article class="model-call-record"><div><strong>${escape(call.model || "千问")}</strong><span class="search-status ${call.status === "success" ? "success" : "failed"}">${call.status === "success" ? "调用成功" : "调用未成功"}</span><time>${escape(date(call.finished_at || call.started_at, true) || "时间未记录")}</time></div>${call.summary ? `<p>${escape(call.summary)}</p>` : ""}${call.application_status === "discarded_conflict" ? '<p>调用期间项目发生变化，本次结果未应用到候选。</p>' : call.application_status === "rejected" ? '<p>返回内容未通过校验，已有候选保留。</p>' : ""}<p>输入 Token：${tokenCount(call.usage?.prompt_tokens)} · 输出 Token：${tokenCount(call.usage?.completion_tokens)} · 合计：${tokenCount(call.usage?.total_tokens)}</p></article>`).join("") : '<p class="about-disclosure">本项目尚无模型调用记录。模板生成和刷新配置状态不产生模型请求。</p>'}</section>`;
  }
  async function openProject(id, view = "explore") {
    if (state.mutating || state.experimentBusy || state.literatureBusy || leanBusy()) { toast("当前操作仍在进行，保存完成后再切换研究项目。"); return; }
    const token = ++state.opening;
    const target = view === "records" ? $("#records-content") : view === "literature" ? $("#literature-content") : view === "experiments" ? $("#experiments-content") : $("#project-content");
    setView(view);
    if (view === "explore") { $("#intake-panel").hidden = true; target.hidden = false; }
    target.innerHTML = '<div class="loading-state"><span class="spinner" aria-hidden="true"></span>正在打开研究记录……</div>';
    try {
      const project = await api(`/api/projects/${encodeURIComponent(id)}`);
      if (token !== state.opening) return;
      state.project = project.project || project;
      remember(state.project.id);
      renderProject();
      if (view === "records") renderRecords();
      if (view === "literature") renderLiterature();
      if (view === "experiments") await loadExperiments(true);
      message($("#global-message"), "");
    } catch (error) {
      if (token !== state.opening) return;
      message($("#global-message"), error.message);
      renderProject();
      if (view === "records") renderRecords();
      if (view === "literature") renderLiterature();
      if (view === "experiments") await loadExperiments(true);
      target.insertAdjacentHTML("afterbegin", `<section class="project-open-error" role="alert"><p>${escape(error.message)}</p><button type="button" class="button button-secondary button-small" data-action="retry-project-open" data-project-id="${escape(id)}" data-open-view="${escape(view)}">重新读取研究</button></section>`);
    }
  }
  function newProject() {
    if (state.mutating || state.experimentBusy || state.literatureBusy || leanBusy()) { toast("当前操作仍在进行，保存完成后再新建研究。"); return; }
    ++state.opening;
    state.project = null;
    remember(null);
    renderProject();
    setView("explore");
    $("#idea-form").reset();
    delete $("#planning-mode").dataset.chosen; renderIntakeMode(); persistIntakeDraft();
    $("#idea-counter").textContent = "0 / 3000";
    message($("#form-message"), "");
    message($("#global-message"), "");
    $("#initial-idea").focus();
    $("#intake-panel").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "start" });
  }
  async function createPublicSample(button) {
    if (state.mutating || state.literatureBusy || state.experimentBusy || leanBusy()) return;
    const payload = {
      initial_idea: "我想研究随机低秩逼近：在个人电脑上比较过采样和幂迭代，看看怎样用较少的计算让近似误差更稳定。",
      goal: "experimental",
      resources: "laptop",
      time_horizon: "week",
      context: "我有线性代数基础，会用 Python 和 NumPy。希望首轮先在可复现的合成矩阵上验证。",
      planning_mode: "demo"
    };
    const token = ++state.opening;
    state.mutating = true;
    const done = busy(button, "正在载入公开样例");
    syncMutationControls();
    message($("#form-message"), "");
    try {
      const result = await api("/api/projects", { method: "POST", body: JSON.stringify(payload) });
      if (token !== state.opening) { await refreshProjects(false); return; }
      state.project = result.project || result;
      remember(state.project.id);
      renderProject();
      await refreshProjects();
      try { localStorage.removeItem(draftKey); } catch { /* Saved on the server. */ }
      toast("公开样例已载入：可继续比较方向、记录阅读摘录并导出决策包。");
      $("#project-content").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "start" });
    } catch (error) {
      if (token === state.opening) message($("#form-message"), error.message);
    } finally {
      state.mutating = false;
      done();
      syncMutationControls();
    }
  }
  async function mutateProject(action, body, button, loadingText) {
    if (state.literatureBusy || state.experimentBusy || leanBusy()) { toast("查询或实验仍在进行，保存完成后再修改研究方向。"); return; }
    if (!state.project || state.mutating) return;
    state.mutating = true;
    state.generating = action === "generate" || action === "advance" || (action === "answers" && state.project?.workflow?.mode === "skill");
    const token = state.opening;
    const done = busy(button, loadingText);
    syncMutationControls();
    const previous = state.project;
    try {
      const result = await api(`/api/projects/${encodeURIComponent(previous.id)}/${action}`, { method: "POST", ...(body ? { body: JSON.stringify(body) } : {}) });
      if (token !== state.opening || state.project?.id !== previous.id) { await refreshProjects(false); return; }
      state.project = result.project || result;
      if (state.project.workflow?.pending_proposal || state.project.research_plan || list(state.project.paper_documents).length) {
        try {
          const latest = await api(`/api/projects/${encodeURIComponent(previous.id)}`);
          if (token === state.opening && state.project?.id === previous.id) state.project = latest.project || latest;
        } catch { /* Keep the saved project if the read-only staleness/original availability refresh fails. */ }
      }
      if (["reopen", "generate", "advance"].includes(action)) delete state.reasonDrafts[previous.id];
      delete state.experimentWorkspaces[previous.id];
      if (state.project.workflow?.state !== "failed") { delete state.answerDrafts[previous.id]; if (body?.material) delete state.materialDrafts[previous.id]; if (action === "reading-notes") delete state.readingDrafts[`${previous.id}:${body.run_id}:${body.source_id}`]; }
      renderProject();
      await refreshProjects();
      message($("#global-message"), "");
      if (state.project.workflow?.state === "failed") toast("输入已保存，这一步尚未完成，可重试。", true);
      else if (["generate", "advance"].includes(action) && state.project.workflow?.pending_proposal) toast("模型结果已保存为待确认修订，尚未应用；请在预览中接受或放弃。");
      else toast(action === "reading-notes" ? "你的阅读范围、位置与笔记已保存。" : ["generate", "advance"].includes(action) ? (state.project.stage === "clarifying" ? "需要再确认少量问题，已保存当前进展。" : "候选已保存，推荐供比较，请由你选择方向。") : action === "select" ? "已保存你的选择与理由，首轮计划草案准备好了。" : action === "reopen" ? "已回到方向比较，先前选择保留在研究记录中。" : "回答与当前进展已保存。");
    } catch (error) {
      if (token !== state.opening || state.project?.id !== previous.id) return;
      if (["generate", "advance", "answers"].includes(action)) {
        try {
          const latest = await api(`/api/projects/${encodeURIComponent(previous.id)}`);
          if (token === state.opening && state.project?.id === previous.id) {
            state.project = latest.project || latest;
            renderProject();
            if (state.view === "records") renderRecords();
            if (state.view === "literature") renderLiterature();
          }
        } catch { /* Preserve the current project if even the read-only refresh is unavailable. */ }
      }
      const errorBox = action === "answers" ? $("#answers-message") : $("#global-message");
      message(errorBox || $("#global-message"), error.message);
      if (action !== "answers") toast(error.message, true);
    } finally {
      state.mutating = false;
      state.generating = false;
      done();
      syncMutationControls();
      if (["generate", "advance", "answers"].includes(action)) await refreshModelStatus();
      if (state.view === "literature") renderLiterature();
    }
  }
  function validAttachmentName(value) {
    const name = String(value || "").trim().replace(/^["']|["']$/g, "");
    if (!name || name.length > 180 || /[\/:*?"<>|\0-]/.test(name) || name === "." || name === "..") return null;
    return name;
  }
  async function download(kind, button) {
    if (!state.project) return;
    const project = state.project;
    const routes = {
      plan: "plan",
      json: "export",
      "decision-package": "decision-package",
      "decision-package-tex": "decision-package?format=tex",
      "reproducibility-md": "reproducibility-export?format=md",
      "reproducibility-tex": "reproducibility-export?format=tex",
    };
    if (!routes[kind]) return;
    const done = busy(button, "准备导出");
    try {
      const response = await fetch(`/api/projects/${encodeURIComponent(project.id)}/${routes[kind]}`);
      if (!response.ok) { let body; try { body = await response.json(); } catch { body = {}; } throw new Error(typeof body.detail === "string" ? body.detail : "暂时无法导出，请稍后重试。"); }
      const disposition = response.headers?.get("content-disposition") || "";
      const match = disposition.match(/filename\s*=\s*(?:"([^"]+)"|([^;]+))/i);
      const serverName = validAttachmentName(match?.[1] || match?.[2]);
      const extension = kind === "json" ? "json" : (kind === "reproducibility-tex" || kind === "decision-package-tex") ? "tex" : "md";
      const fallbackName = `yanzheng-${kind}-${project.id}.${extension}`;
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = serverName || validAttachmentName(fallbackName) || `yanzheng-export.${extension}`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast(kind === "plan" ? "首轮计划已导出。" : kind === "decision-package" ? "研究决策包已导出。" : kind.startsWith("reproducibility-") ? "顶会可复现性审计文件已导出。" : "完整研究记录已导出。");
    } catch (error) { message($("#global-message"), error.message || "连接失败，请稍后重试。"); toast(error.message || "连接失败，请稍后重试。", true); }
    finally { done(); }
  }
  function downloadLeanUnsaved(button) {
    const projectId = state.project?.id;
    if (!projectId || button.dataset.projectId !== projectId) return;
    const entry = leanUI?.exportUnsaved?.(projectId, button.dataset.runId);
    if (!entry || entry.context?.project_id !== projectId) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(entry, null, 2)], { type: "application/json;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `lean-${String(entry.id).replace(/[^a-zA-Z0-9_-]/g, "_")}-unsaved.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast("已下载未保存结果；此次下载不代表结果已存入项目历史。");
  }
  const samples = {
    svd: { idea: "我想研究随机低秩逼近：在个人电脑上比较过采样和幂迭代，看看怎样用较少的计算让近似误差更稳定。", goal: "experimental", context: "我有线性代数基础，会用 Python 和 NumPy。希望首轮先在可复现的合成矩阵上验证。" },
    reading: { idea: "我想研究 AI 辅助论文阅读：如何帮助学生准确找到论文关键结论的原文依据，并判断回答是否超出了资料支持范围？", goal: "comparison", context: "希望先用公开论文和人工标注的问题做小规模比较，关注引用准确性与可核查性。" },
    vague: { idea: "我对数学、AI 和科学计算都感兴趣，但还不知道该研究哪个问题。想找到适合自己开始的方向。", goal: "experimental", context: "" }
  };
  document.addEventListener("click", async event => {
    const nav = event.target.closest("[data-view]");
    if (nav) { setView(nav.dataset.view); return; }
    const sample = event.target.closest("[data-sample]");
    if (sample) {
      const value = samples[sample.dataset.sample];
      $("#initial-idea").value = value.idea;
      $("#goal").value = value.goal;
      $("#context").value = value.context;
      $("#idea-counter").textContent = `${value.idea.length} / 3000`;
      $("#initial-idea").focus();
      persistIntakeDraft();
      return;
    }
    const literatureSample = event.target.closest("[data-literature-sample]");
    if (literatureSample) { $("#literature-query").value = literatureSample.dataset.literatureSample; captureLiteratureDraft(); $("#literature-query").focus(); return; }
    const button = event.target.closest("[data-action]");
    if (!button || button.disabled) return;
    const action = button.dataset.action;
    if (action === "validation-refresh") { await refreshValidationReport(button); return; }
    if (action === "document-anchor-open") { openDocumentAnchor(button); return; }
    if (action === "document-refresh") { if (state.project) await openProject(state.project.id, "literature"); return; }
    if (action === "document-open") {
      if (!state.project || button.dataset.projectId !== state.project.id) return;
      const key = documentKey(state.project.id, button.dataset.runId, button.dataset.sourceId);
      documentViews[key] = { documentId: button.dataset.documentId, page: 1, query: "", matchIndex: -1 };
      renderLiterature(); $(`.paper-document-reader[data-document-id="${button.dataset.documentId}"] .document-page-text`)?.focus({ preventScroll: true }); return;
    }
    if (action === "document-excerpt") { putDocumentExcerpt(button.closest(".paper-document-reader")); return; }
    if (action === "document-select-match") { selectDocumentHighlight(button.closest(".paper-document-reader")); return; }
    if (action === "document-prev" || action === "document-next") {
      const reader = button.closest(".paper-document-reader"), context = documentContext(state.project, reader.dataset.runId, reader.dataset.sourceId);
      const pages = list(context.document?.pages), index = pages.findIndex(page => page.number === Number(reader.dataset.page));
      const page = pages[index + (action === "document-prev" ? -1 : 1)];
      if (page) { updateDocumentView(reader, { page: page.number, highlight: null, searchMessage: `已切换到第 ${page.number} 页。` }); $(`.paper-document-reader[data-document-id="${reader.dataset.documentId}"] .document-page-text`)?.focus({ preventScroll: true }); }
      return;
    }
    if (action === "clear-document-anchor" || action === "restore-document-draft") {
      const key = button.dataset.draftKey, form = button.closest(".reading-note-form");
      if (!state.project || key !== documentKey(state.project.id, form?.dataset.runId, form?.dataset.sourceId) || state.mutating || state.literatureBusy) return;
      captureReadingDraft(form);
      const draft = state.readingDrafts[key] || {};
      if (action === "restore-document-draft" && documentDraftBackups[key]) { state.readingDrafts[key] = { ...documentDraftBackups[key], confirmed: false }; delete documentDraftBackups[key]; }
      else { if (draft.document_anchor) documentDraftBackups[key] = { ...draft }; delete draft.document_anchor; draft.locator = ""; draft.confirmed = false; }
      renderLiterature(); const next = $(`.reading-note-form[data-draft-key="${key}"]`); if (next) { next.closest("details").open = true; next.querySelector('[name="content"]').focus(); } return;
    }
    if (action === "reload-workspace") { location.reload(); return; }
    if (action === "restore-backup") { if (!state.mutating && !state.literatureBusy && !state.experimentBusy && !leanBusy()) $("#backup-file")?.click(); return; }
    if (action === "clear-project-filters") { projectFilters.query = ""; projectFilters.stage = "all"; renderProjects(); $("#project-search")?.focus(); return; }
    if (action === "retry-project-open") { await openProject(button.dataset.projectId, button.dataset.openView); return; }
    if (action === "research-plan-create") { await performResearchAction("create", button); return; }
    if (action === "research-plan-pause") { await performResearchAction("pause", button); return; }
    if (action === "research-action-run") { await performResearchAction("run", button); return; }
    if (action === "prepare-abstract-note") { prepareAbstractNote(button); return; }
    if (action === "journey-read" || action === "journey-result") {
      setView("literature");
      const focus = action === "journey-result" ? $(`.reading-note-form[data-run-id="${button.dataset.runId}"]`)?.closest("article") : $("#reference-input");
      (focus || $("#literature-content"))?.scrollIntoView({ behavior: "smooth", block: "start" });
      if (action === "journey-read") $("#reference-input")?.focus({ preventScroll: true });
      return;
    }
    if (action === "journey-compare" || action === "journey-review") {
      renderProject(); setView("explore");
      const focus = action === "journey-review" ? $("#direction-proposal-title") || $("#model-generation-panel") || $('[data-action="reopen"]') : $("#answers-form") || $("#selection-reason") || $('[data-action="reopen"]');
      for (let parent = focus?.closest("details"); parent; parent = parent.parentElement?.closest("details")) parent.open = true;
      (focus || $("#project-content"))?.scrollIntoView({ behavior: "smooth", block: "center" });
      const input = focus?.querySelector("textarea, input, button") || focus;
      if (input) { if (!input.matches("input, textarea, select, button, a")) input.setAttribute("tabindex", "-1"); input.focus({ preventScroll: true }); }
      return;
    }
    if (action === "open-model-config") { await openModelConfigModal(); return; }
    if (action === "close-model-config") { closeModelConfigModal(); return; }
    if (action === "select-config-provider") { selectConfigProviderTab(button.dataset.provider); return; }
    if (action === "toggle-key-visibility") {
      const target = document.getElementById(button.dataset.target || "");
      if (target) {
        const show = target.type === "password";
        target.type = show ? "text" : "password";
        button.textContent = show ? "隐藏" : "显示";
      }
      return;
    }
    if (action === "clear-provider-key") { await submitModelConfig(true); return; }
    if (action === "new") newProject();
    if (action === "create-public-sample") await createPublicSample(button);
    if (action === "about") { setView("about"); $$(".mode-info").forEach(element => { element.open = false; }); }
    if (action === "literature") setView("literature");
    if (action === "experiments") setView("experiments");
    if (action === "validation-numeric" || action === "validation-theory") {
      if (!state.mutating && !state.literatureBusy && !state.experimentBusy && !leanBusy()) { captureTheoryDraft(); captureExperimentDraft(); }
      chooseValidationMode(action === "validation-theory" ? "theory" : "numeric");
      await loadExperiments();
    }
    if (action === "lean-run" || action === "lean-refresh") await performLean(action, button);
    if (action === "lean-download-unsaved") downloadLeanUnsaved(button);
    if (action === "theory-preview") await inspectNextContext(button);
    if (["check-add-reference","check-remove-reference"].includes(action) && state.project && !state.mutating && !leanBusy()) {
      changeCheckReferences(button.closest(".checking-form"),action==="check-add-reference"?1:-1);
    }
    if (action === "artifact-describe" || action === "artifact-read") await inspectArtifact(button);
    if (action === "check-rebase") { try { await rebaseCheck(button.dataset.checkId); } catch (error) { toast(error.message, true); } }
    if (action === "failure-review") await saveFailureReview(button);
    if (action === "failure-rebase") await saveFailureReview(button, true);
    if (action === "theory-propose") await performTheory("propose", button);
    if (action === "theory-accept" || action === "theory-reject") await performTheory(action === "theory-accept" ? "accept" : "reject", button, button.dataset.proposalId);
    if (action === "direction-accept" || action === "direction-reject") { await performDirectionProposal(action === "direction-accept" ? "accept" : "reject", button); return; }
    if (action === "theory-example") await createTheoryExample(button);
    if (action === "theory-discard-draft" && state.project) { clearTheoryDraft(state.project.id); renderExperiments(); }
    if (action === "reload-experiments") await loadExperiments(true);
    if (action === "revise-from-experiments") await reviseFromExperiments(button);
    if (action === "search-idea") {
      const suggested = list(state.project?.workflow?.suggested_queries)[0];
      const query = $("#literature-query");
      if (!query.value.trim()) query.value = String(typeof suggested === "string" ? suggested : suggested?.query || state.project?.initial_idea || mapOf(state.project).initial_idea || "").slice(0, 300);
      captureLiteratureDraft();
      if ($("#literature-form").reportValidity()) await searchLiterature($("#literature-form"));
    }
    if (["advance", "revise-from-literature"].includes(action)) {
      if (!state.project || state.project.stage === "topic_selected" || !state.status?.model?.configured) return;
      if (action === "revise-from-literature") { renderProject(); setView("explore"); }
      await mutateProject("advance", {}, button, `${activeProviderName()}正在判断下一步`);
    }
    if (action === "return-research") { renderProject(); setView("explore"); }
    if (action === "reload-benchmark") { await loadBenchmark(true); return; }
    if (action === "lean-warmup") { await warmupLeanEngine(button); return; }
    if (action === "load-benchmark-task") { await createBenchmarkTaskProject(button.dataset.taskId, button); return; }
    if (action === "run-project-evaluation") {
      const pid = $("#benchmark-project-picker")?.value || state.project?.id;
      await runProjectEvaluation(pid, button);
      return;
    }
    if (action === "open-benchmark-audit") {
      const pid = button.dataset.projectId || state.project?.id;
      setView("benchmark");
      await loadBenchmark();
      if (pid) await runProjectEvaluation(pid);
      $("#live-project-audit-panel")?.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    if (action === "jump-lean-case") {
      const caseId = button.dataset.caseId;
      if (state.project) {
        chooseValidationMode("theory");
        setView("experiments");
        await loadExperiments();
        if (caseId) leanUI?.chooseCase(state.project.id, caseId);
        $("#lean-workspace")?.scrollIntoView({ behavior: "smooth", block: "center" });
      } else {
        setView("benchmark");
      }
      return;
    }
    if (action === "reload-library") await loadLibrary(true);
    if (action === "refresh-model-status") await refreshModelStatus(button);
    if (action === "generate") {
      if (state.project?.stage !== "directions_ready" || !state.status?.model?.configured) return;
      await mutateProject("generate", {}, button, `${activeProviderName()}正在生成`);
    }
    if (action === "open") await openProject(button.dataset.projectId);
    if (action === "select") await mutateProject("select", { topic_id: button.dataset.topicId, reason: $("#selection-reason")?.value.trim() || "" }, button, "保存选择");
    if (action === "reopen") await mutateProject("reopen", null, button, "返回比较");
    if (action === "open-reproducibility-audit") {
      const pid = button.dataset.projectId || state.project?.id;
      setView("benchmark");
      await loadBenchmark();
      if (pid) await runProjectEvaluation(pid);
      $("#reproducibility-audit-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    if (action === "copy-repro-latex") {
      const pid = button.dataset.projectId || $("#benchmark-project-picker")?.value || state.project?.id;
      const tex = state.reproducibilityAudits[pid]?.latex_statement || "";
      if (tex && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(tex);
        toast("已复制 LaTeX Reproducibility Statement，可直接粘贴至 Overleaf。");
      } else {
        toast("请使用右侧下载 .tex 按钮保存文件。");
      }
      return;
    }
    if (action === "repro-jump") {
      const pid = button.dataset.projectId;
      const targetJump = button.dataset.jump || "explore";
      if (pid && state.project?.id !== pid) await openProject(pid, "explore");
      if (targetJump === "experiments-theory" || targetJump === "lean-verify") {
        chooseValidationMode("theory");
        setView("experiments");
        await loadExperiments();
        if (targetJump === "lean-verify") $("#lean-workspace")?.scrollIntoView({ behavior: "smooth", block: "center" });
      } else if (targetJump === "experiments-numeric") {
        chooseValidationMode("numeric");
        setView("experiments");
        await loadExperiments();
      } else if (targetJump === "literature") {
        setView("literature");
      } else if (targetJump === "records") {
        setView("records");
      } else {
        setView("explore");
      }
      return;
    }
    if ((action === "doc-block-locate" || action === "doc-block-anchor") && state.project) {
      const reader = button.closest(".paper-document-reader");
      if (!reader || reader.dataset.projectId !== state.project.id) return;
      const context = documentContext(state.project, reader.dataset.runId, reader.dataset.sourceId);
      const doc = context.documents.find(item => item.id === reader.dataset.documentId);
      const blk = extractClientDocumentBlocks(doc)[Number(button.dataset.blockIdx)];
      if (!doc || !blk) return;
      if (action === "doc-block-locate") {
        updateDocumentView(reader, {
          page: blk.page,
          highlight: { page: blk.page, start: blk.start, end: blk.end, quote: blk.quote, kind: "search" },
          searchMessage: `已智能定位「${blk.label}」（第 ${blk.page} 页，字符 ${blk.start}..${blk.end}）。`,
        });
        return;
      }
      const anchor = {
        document_id: doc.id,
        page: blk.page,
        start: blk.start,
        end: blk.end,
        quote: blk.quote,
        file_sha256: doc.file_sha256,
        page_sha256: blk.page_sha256,
      };
      const checked = inspectDocumentAnchor(anchor, state.project, { run_id: reader.dataset.runId, source_id: reader.dataset.sourceId });
      if (!checked.available) { toast(checked.reason, true); return; }
      const key = documentKey(state.project.id, reader.dataset.runId, reader.dataset.sourceId);
      const form = $(`.reading-note-form[data-run-id="${reader.dataset.runId}"][data-source-id="${reader.dataset.sourceId}"]`);
      if (form) captureReadingDraft(form);
      const previous = state.readingDrafts[key] || {};
      if (previous.document_anchor && !sameDocumentAnchor(previous.document_anchor, anchor)) {
        documentDraftBackups[key] = { ...previous, document_anchor: { ...previous.document_anchor } };
      }
      state.readingDrafts[key] = {
        ...previous,
        level: "fulltext_checked",
        locator: `导入正文《${doc.filename}》 · 第 ${anchor.page} 页 · 字符 ${anchor.start}—${anchor.end}（从0计，右端不含）`,
        document_anchor: anchor,
        confirmed: false,
      };
      renderLiterature();
      const next = $(`.reading-note-form[data-run-id="${reader.dataset.runId}"][data-source-id="${reader.dataset.sourceId}"]`);
      if (next) { next.closest("details").open = true; next.querySelector('[name="content"]')?.focus(); next.scrollIntoView({ behavior: "smooth", block: "center" }); }
      toast(`已将「${blk.label}」精确字符锚点填入阅读草稿，请补充你的理解并勾选确认后保存。`);
      return;
    }
    if (action === "select-sketch-template" && state.project) {
      const skForm = $("#lean-sketch-form");
      if (skForm) {
        const curTid = skForm.dataset.templateId;
        state.sketchDrafts[state.project.id] = state.sketchDrafts[state.project.id] || {};
        state.sketchDrafts[state.project.id][curTid] = Object.fromEntries(new FormData(skForm));
      }
      state.selectedSketchTemplate[state.project.id] = button.dataset.templateId;
      renderExperiments();
      return;
    }
    if (action === "select-micro-template" && state.project) {
      captureExperimentDraft();
      state.selectedMicroTemplate[state.project.id] = button.dataset.templateId;
      renderExperiments();
      return;
    }
    if (action === "run-red-team-local") {
      await runRedTeamReview(button.dataset.projectId || state.project?.id, false, button);
      return;
    }
    if (action === "run-red-team-model") {
      await runRedTeamReview(button.dataset.projectId || state.project?.id, true, button);
      return;
    }
    if (action === "download-decision-package-tex") await download("decision-package-tex", button);
    if (action === "download-reproducibility-md") await download("reproducibility-md", button);
    if (action === "download-reproducibility-tex") await download("reproducibility-tex", button);
    if (action === "download-plan") await download("plan", button);
    if (action === "download-decision-package") await download("decision-package", button);
    if (action === "download-json") await download("json", button);
  });
  document.addEventListener("submit", async event => {
    if (event.target.id === "lean-sketch-form") { event.preventDefault(); if (event.target.reportValidity()) await runLeanSketch(event.target); return; }
    if (event.target.id === "micro-experiment-form") { event.preventDefault(); if (event.target.reportValidity()) await runMicroExperiment(event.target); return; }
    if (event.target.classList.contains("paper-document-upload")) { event.preventDefault(); if (event.target.reportValidity()) await uploadPaperDocument(event.target); return; }
    if (event.target.classList.contains("document-search-form")) { event.preventDefault(); if (event.target.reportValidity()) findDocumentText(event.target.closest(".paper-document-reader"), $('[name="query"]', event.target).value); return; }
    if (event.target.id === "reference-import-form") { event.preventDefault(); if (event.target.reportValidity()) await importReference(event.target); return; }
    if (event.target.classList.contains("checking-form")) { event.preventDefault(); if (event.target.reportValidity()) await saveCheck(event.target); return; }
    if (event.target.id === "theory-card-form") { event.preventDefault(); if (event.target.reportValidity()) await performTheory("save", $('button[type="submit"]', event.target)); return; }
    if (event.target.id === "literature-form") { event.preventDefault(); if (event.target.reportValidity()) await searchLiterature(event.target); return; }
    if (event.target.id === "experiment-form") { event.preventDefault(); if (event.target.reportValidity()) await runExperiment(event.target); return; }
    if (event.target.id === "model-config-form") {
      event.preventDefault();
      await submitModelConfig(false);
      return;
    }
    if (event.target.id === "material-form") {
      event.preventDefault();
      if (!event.target.reportValidity()) return;
      await mutateProject("advance", { material: $("#revision-material").value.trim() }, $("button[type=submit]", event.target), `${activeProviderName()}正在修订`); return;
    }
    if (event.target.classList.contains("reading-note-form")) {
      event.preventDefault();
      if (!event.target.reportValidity()) return;
      const fields = Object.fromEntries(new FormData(event.target));
      const declared = { source_version: String(fields.source_version || "").trim(), source_sha256: String(fields.source_sha256 || "").trim(), source_sha256_scope: fields.source_sha256_scope || "" };
      const declaredCount = [declared.source_version, declared.source_sha256, declared.source_sha256_scope].filter(Boolean).length;
      if (declaredCount !== 0 && declaredCount !== 3) { toast("原文版本、声明文件 SHA256 与哈希范围须同时填写或同时留空。", true); return; }
      const body = { run_id: event.target.dataset.runId, source_id: event.target.dataset.sourceId, level: fields.level, locator: fields.locator.trim(), content: fields.content.trim(), confirmed: fields.confirmed === "on" };
      const anchor = state.readingDrafts[event.target.dataset.draftKey]?.document_anchor;
      if (anchor) {
        const checked = inspectDocumentAnchor(anchor, state.project, { run_id: body.run_id, source_id: body.source_id });
        if (!checked.available) { toast(checked.reason, true); return; }
        body.document_anchor = { ...anchor }; body.level = "fulltext_checked";
      }
      if (declaredCount === 3) Object.assign(body, { source_version: declared.source_version, source_sha256: declared.source_sha256, source_sha256_scope: declared.source_sha256_scope });
      await mutateProject("reading-notes", body, $("button[type=submit]", event.target), "保存阅读记录"); return;
    }
    if (event.target.id === "idea-form") {
      event.preventDefault();
      const form = event.target;
      if (state.mutating || state.literatureBusy || state.experimentBusy || leanBusy() || !form.reportValidity()) return;
      const body = Object.fromEntries(new FormData(form));
      body.initial_idea = body.initial_idea.trim();
      if (body.initial_idea.length < 5) { message($("#form-message"), "再补充一点想法，至少写 5 个字。"); $("#initial-idea").focus(); return; }
      body.planning_mode = state.status?.model?.configured && $("#planning-mode").value === "skill" ? "skill" : "demo";
      persistIntakeDraft();
      const token = ++state.opening;
      state.mutating = true; syncMutationControls();
      const done = busy($("#create-button"), body.planning_mode === "skill" ? `${activeProviderName()}正在判断研究阶段` : "正在整理演示");
      message($("#form-message"), "");
      try {
        const result = await api("/api/projects", { method: "POST", body: JSON.stringify(body) });
        if (token !== state.opening) { await refreshProjects(false); return; }
        state.project = result.project || result;
        remember(state.project.id);
        renderProject();
        await refreshProjects();
        message($("#global-message"), "");
        try { localStorage.removeItem(draftKey); } catch { /* Saved on the server. */ }
        toast(state.project.workflow?.state === "failed" ? "研究和输入已保存，模型这一步未完成，可重试。" : state.project.workflow?.pending_proposal ? "研究已创建；模型结果已保存为待确认修订，尚未应用，请接受或放弃。" : "研究已创建，当前进展已保存。", state.project.workflow?.state === "failed");
        $("#project-content").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "start" });
      } catch (error) { if (token === state.opening) message($("#form-message"), error.message); }
      finally { state.mutating = false; done(); syncMutationControls(); await refreshModelStatus(); }
    }
    if (event.target.id === "answers-form") {
      event.preventDefault();
      if (!event.target.reportValidity()) return;
      const answers = Object.fromEntries(Array.from(new FormData(event.target), ([key, value]) => [key, String(value).trim()]));
      if (Object.values(answers).some(value => !value)) { message($("#answers-message"), "请回答每个问题；暂时不知道也可以说明。"); return; }
      state.answerDrafts[state.project.id] = answers;
      await mutateProject(state.project.workflow?.mode === "skill" ? "advance" : "answers", { answers }, $("button[type=submit]", event.target), "正在比较方向");
    }
  });
  document.addEventListener("change", event => {
    if (event.target.classList?.contains("document-page-select")) {
      const reader = event.target.closest(".paper-document-reader"), page = Number(event.target.value);
      if (Number.isInteger(page)) { updateDocumentView(reader, { page, highlight: null, searchMessage: `已切换到第 ${page} 页。` }); $(`.paper-document-reader[data-document-id="${reader.dataset.documentId}"] .document-page-text`)?.focus({ preventScroll: true }); } return;
    }
    if (event.target.id === "backup-file") { restoreBackup(event.target.files?.[0], event.target); return; }
    if (event.target.id === "benchmark-project-picker" && event.target.value) {
      state.benchmarkProjectId = event.target.value;
      renderBenchmark();
      runProjectEvaluation(event.target.value);
      return;
    }
    if (event.target.id === "project-stage-filter") { projectFilters.stage = event.target.value; renderProjectResults(); return; }
    const checkForm = event.target.closest(".checking-form");
    if (checkForm) {
      captureCheckDraft(checkForm);
      if (event.target.name === "target_key") {
        const target = list(checkingWorkspace().targets).find(t => t.target_key === event.target.value);
        const d = checkDraft(state.project.id,"new",checkingWorkspace());
        if (target?.target_scope === "case") { d.case_key = target.case_key; d.card_proposition = ""; }
        else if (!d.card_proposition) d.card_proposition = "OTHER";
        checkForm.querySelector('[name="case_key"]').value = d.case_key || "";
        checkForm.querySelector('[name="card_proposition"]').value = d.card_proposition;
        persistCheckDraft(state.project.id,"new",d);
        checkForm.querySelector(".checking-target").innerHTML = checkingTarget(target);
      }
    }
    if (["record-project", "literature-project", "experiment-project"].includes(event.target.id) && (state.mutating || state.literatureBusy || state.experimentBusy || leanBusy())) {
      event.target.value = state.project?.id || "";
      toast("当前操作仍在进行，保存完成后再切换研究项目。");
      return;
    }
    if (event.target.id === "lean-case-picker" && state.project && event.target.dataset.projectId === state.project.id && !leanBusy()) { leanUI?.chooseCase(state.project.id, event.target.value); return; }
    if (event.target.id === "planning-mode") { event.target.dataset.chosen = "true"; renderIntakeMode(); }
    if (event.target.closest("#idea-form")) persistIntakeDraft();
    if (event.target.closest("#experiment-form")) captureExperimentDraft();
    if (event.target.closest("#theory-card-form")) captureTheoryDraft();
    captureReadingDraft(event.target);
    if (["literature-provider", "literature-limit"].includes(event.target.id)) captureLiteratureDraft();
    if (event.target.id === "record-project" && event.target.value) openProject(event.target.value, "records");
    if (event.target.id === "experiment-project") {
      if (event.target.value) openProject(event.target.value, "experiments");
      else { ++state.opening; state.project = null; remember(null); renderProject(); renderExperiments(); }
    }
    if (event.target.id === "literature-project") {
      if (event.target.value) openProject(event.target.value, "literature");
      else { ++state.opening; state.project = null; remember(null); renderProject(); renderLiterature(); }
    }
  });
  function captureReadingDraft(element) {
    const form = element.closest(".reading-note-form");
    if (form) { const draft = Object.fromEntries(new FormData(form)); draft.confirmed = draft.confirmed === "on"; state.readingDrafts[form.dataset.draftKey] = { ...state.readingDrafts[form.dataset.draftKey], ...draft }; }
  }
  document.addEventListener("input", event => {
    const documentSearch = event.target.closest(".document-search-form");
    if (documentSearch && state.project) {
      const reader = documentSearch.closest(".paper-document-reader"), context = documentContext(state.project, reader.dataset.runId, reader.dataset.sourceId);
      documentViews[context.key] = { ...context.view, documentId: reader.dataset.documentId, queryInput: event.target.value };
    }
    if (event.target.id === "project-search") { projectFilters.query = event.target.value; renderProjectResults(); return; }
    if (event.target.id === "reference-input" && state.project) {
      referenceDrafts[state.project.id] = event.target.value;
      try { localStorage.setItem(`yanzheng.referenceDraft.${state.project.id}`, event.target.value); } catch { /* Optional draft. */ }
    }
    const checkForm = event.target.closest(".checking-form"); if (checkForm) captureCheckDraft(checkForm);
    if (event.target.dataset.failureReview && event.target.dataset.projectId === state.project?.id) {
      const projectId = state.project.id, id = event.target.dataset.failureReview;
      const item = list((state.theoryWorkspaces[projectId] || state.project.theory || {}).failure_records).find(r => r.id === id);
      if (item) {
        const key = `${projectId}:${id}`, draft = failureDraft(projectId, item);
        draft.reason = event.target.value;
        failureDrafts[key] = draft;
        try { localStorage.setItem(`yanzheng.failureDraft.${key}`, JSON.stringify(draft)); } catch {}
      }
    }
    if (event.target.id === "theory-review-reason" && event.target.dataset.projectId === state.project?.id) theoryReviewDrafts[`${event.target.dataset.projectId}:${event.target.dataset.proposalId}`] = event.target.value;
    if (event.target.closest("#idea-form")) persistIntakeDraft();
    if (event.target.closest("#experiment-form")) captureExperimentDraft();
    if (event.target.closest("#theory-card-form")) captureTheoryDraft();
    if (event.target.closest("#answers-form") && state.project) state.answerDrafts[state.project.id] = Object.fromEntries(new FormData($("#answers-form")));
    if (event.target.id === "revision-material" && state.project) state.materialDrafts[state.project.id] = event.target.value;
    captureReadingDraft(event.target);
    if (event.target.id === "selection-reason" && state.project) state.reasonDrafts[state.project.id] = event.target.value;
    if (event.target.id === "direction-review-reason" && state.project) directionReviewDrafts[`${state.project.id}:${event.target.dataset.proposalId}`] = event.target.value;
    if (event.target.id === "literature-query") captureLiteratureDraft();
  });
  $("#initial-idea").addEventListener("input", event => { $("#idea-counter").textContent = `${event.target.value.length} / 3000`; });
  $("#mobile-menu").addEventListener("click", () => { const open = !$(".sidebar").classList.contains("is-open"); $(".sidebar").classList.toggle("is-open", open); $("#mobile-menu").setAttribute("aria-expanded", String(open)); $("#mobile-menu").setAttribute("aria-label", open ? "收起导航" : "展开导航"); $("#mobile-menu").innerHTML = icon(open ? "x" : "menu"); });
  $("#model-config-modal")?.addEventListener("click", event => { if (event.target.id === "model-config-modal") closeModelConfigModal(); });
  document.addEventListener("keydown", event => { if (event.key === "Escape") { closeModelConfigModal(); $(".sidebar").classList.remove("is-open"); $("#mobile-menu").setAttribute("aria-expanded", "false"); $("#mobile-menu").setAttribute("aria-label", "展开导航"); $("#mobile-menu").innerHTML = icon("menu"); $$(".mode-info").forEach(element => { element.open = false; }); } });
  window.addEventListener("hashchange", () => setView(location.hash.slice(1), false));
  paintIcons();
  restoreIntakeDraft();
  if ($("#initial-idea").value) $("#planning-mode").dataset.chosen = "true";
  setView(location.hash.slice(1) || "explore");
  async function start() {
    const token = state.opening;
    const results = await Promise.allSettled([api("/api/status"), refreshProjects()]);
    if (results[0].status === "fulfilled") {
      state.status = results[0].value;
      renderCapabilities();
    }
    const failed = results.find(result => result.status === "rejected");
    if (failed) {
      message($("#global-message"), failed.reason.message);
      $("#workspace-recovery").hidden = false;
      if (results[0].status === "rejected") {
        $("#mode-label").textContent = "服务状态暂未确认";
        $("#intake-model-notice").textContent = "暂未读取到服务状态。可以先写下想法，服务恢复后重新读取工作空间。";
      }
      return;
    }
    $("#workspace-recovery").hidden = true;
    if (token !== state.opening) return;
    const active = remembered();
    if (active && state.projects.some(project => project.id === active)) {
      const initialView = state.view;
      await openProject(active, ["records", "literature", "experiments"].includes(initialView) ? initialView : "explore");
      if (!["explore", "records", "literature", "experiments"].includes(initialView)) setView(initialView);
    }
    else remember(null);
  }
  start();
})();
