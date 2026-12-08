/* Read-only validation trace renderer. No network requests or tool execution. */
"use strict";

(function (root, factory) {
  const exported = factory();
  if (typeof module === "object" && module.exports) module.exports = exported;
  else root.YanzhengValidation = exported;
})(typeof window !== "undefined" ? window : globalThis, function () {
  const escape = value => String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
  const object = value => value !== null && typeof value === "object" && !Array.isArray(value);
  const array = value => Array.isArray(value) ? value : [];
  const count = value => Number.isSafeInteger(value) && value >= 0 ? String(value) : "未记录";
  const text = (value, fallback = "未记录") => typeof value === "string" && value.trim() ? value : fallback;
  const lookup = (labels, value, fallback) => Object.prototype.hasOwnProperty.call(labels, value) ? labels[value] : fallback;
  const CHECKS = {
    passed: ["程序范围内通过", "passed"],
    failed: ["检查未通过", "failed"],
    needs_review: ["待人工审阅", "review"],
    not_run: ["尚未评估", "unknown"],
    stale: ["旧上下文 · 待重核", "stale"]
  };
  const PROPOSALS = {
    pending: "待人工决定", accepted: "人工已接受", rejected: "人工已拒绝",
    superseded: "已被后续提议替代", stale: "上下文已变化", not_run: "暂无可回看的提议记录"
  };
  const ANCHORS = {
    exact_text_matched: "逐字匹配保存的原文",
    user_attested_only: "仅有用户自述阅读位置",
    missing_note: "关联笔记不可用",
    snapshot_mismatch: "笔记与历史快照不一致",
    anchor_mismatch: "原文定位核对未通过"
  };
  const badge = (status, labels = CHECKS) => {
    const [label, style] = lookup(labels, status, ["状态未记录或不受支持", "unknown"]);
    return `<span class="validation-status validation-status-${style}">${escape(label)}</span>`;
  };
  const metric = (label, value) => `<div><dt>${escape(label)}</dt><dd>${count(value)}</dd></div>`;
  function renderStages(stages) {
    const items = array(stages).filter(object);
    if (!items.length) return "";
    return `<div class="validation-Flow-wrap"><div class="validation-flow-kicker">FIVE-STAGE CONTROLLED VERIFICATION PIPELINE · 模型输出如何进入验证</div><ol class="validation-stage-flow">${items.map(stage => `<li class="validation-stage-node"><div class="validation-stage-top"><span class="validation-stage-num">${escape(text(stage.step, "·"))}</span>${badge(stage.status)}</div><strong>${escape(text(stage.title, "验证节点"))}</strong><p>${escape(text(stage.detail, ""))}</p></li>`).join("")}</ol></div>`;
  }
  function renderProtocolAndRouting(protocol, routing) {
    let html = "";
    if (object(protocol) && Array.isArray(protocol.findings) && protocol.findings.length) {
      html += `<section class="validation-protocol-box is-warning"><h3>数理与实验协议一致性告警 · ${protocol.findings.length} 项</h3><ul>${protocol.findings.map(f => object(f) ? `<li><strong>${escape(text(f.rule_id, "规则"))}</strong>（<code>${escape(text(f.target, "字段"))}</code>）：${escape(text(f.summary, ""))}${f.linked_lean_case ? ` · 关联形式引理 <code>${escape(text(f.linked_lean_case))}</code>` : ""}</li>` : "").join("")}</ul></section>`;
    } else if (object(protocol) && protocol.status === "clean_within_static_rules") {
      html += `<section class="validation-protocol-box is-clean"><h3>数理与实验协议静态审查</h3><p>${escape(text(protocol.note, "未触发已知网格计数、访问预算、零残差基线或指标公式陷阱。"))}</p></section>`;
    }
    if (object(routing)) {
      const leanCases = array(routing.lean_cases).filter(object);
      const num = object(routing.numerical) ? routing.numerical : null;
      if (leanCases.length || num) {
        html += `<section class="validation-routing-box"><h3>推荐进入的执行与形式化核验目标</h3><div class="validation-routing-grid">${num ? `<div class="validation-route-item"><span>NUMERICAL EXECUTOR</span><strong>${num.supported ? "随机低秩 SVD 对照执行器可用" : "当前课题暂不适用内置 SVD 执行器"}</strong><p>${escape(text(num.reason, ""))}</p></div>` : ""}${leanCases.map(item => `<div class="validation-route-item"><span>LEAN 4.33.1 FORMAL LEMMA · ${escape(text(item.case_id))}</span><strong>${escape(text(item.label))}</strong><p>${escape(text(item.role, ""))}</p><button type="button" class="text-button" data-action="jump-lean-case" data-case-id="${escape(text(item.case_id, ""))}">前往理论工作台核验此引理 ↗</button></div>`).join("")}</div></section>`;
      }
    }
    return html;
  }
  function evidence(entries) {
    const items = array(entries).filter(object);
    if (!items.length) return '<p class="validation-empty">本提议未登记支持或限制的笔记关联；不能推断已有原文支撑。</p>';
    return `<details class="validation-evidence"><summary>逐项证据定位 · ${items.length} 条</summary><ul>${items.map(item => `<li><p><strong>${escape(lookup({ supports: "支持", limits: "限制" }, item.relation, "关系待核对"))}</strong> · 笔记 <code>${escape(text(item.note_id))}</code></p><p>${escape(lookup(ANCHORS, item.anchor_status, "定位状态未记录或不受支持"))}</p>${item.claim ? `<p class="validation-claim">${escape(text(item.claim))}</p>` : ""}</li>`).join("")}</ul><p>逐字匹配只确认保存文字的位置；来源真实性、原句是否支持此判断仍需核对。</p></details>`;
  }
  function lane(item, index) {
    const checks = array(item.checks).filter(object);
    const kind = lookup({ direction: "研究方向修订", theory: "理论命题与证明规划" }, item.kind, "未识别的验证路径");
    const decision = lookup(PROPOSALS, item.status, "提议状态待核对");
    const gate = item.status === "pending"
      ? item.acceptance_allowed === true ? "程序条件允许进入人工确认；请先审阅科学内容。" : "程序条件尚未满足，当前提议不能直接接受。"
      : item.status === "not_run" ? "尚无此路径的待审提议记录；兼容旧流程的模型调用另列于请求统计，本地模板不计为模型输出。" : "以下保留这份已处理提议的检查与决定，不重新认证历史结论。";
    return `<section class="validation-lane" data-validation-kind="${escape(item.kind)}" data-validation-lane="${index}"><div class="validation-lane-heading"><h3>${kind}</h3><span class="validation-decision">${escape(decision)}</span></div>${item.proposal_id ? `<p class="validation-proposal-id">提议 <code>${escape(item.proposal_id)}</code></p>` : ""}<p class="validation-gate">${gate}</p><ol class="validation-checks">${checks.map(check => `<li><div><h4>${escape(text(check.label, "未命名检查"))}</h4>${badge(check.status)}</div><p>${escape(text(check.detail, "尚无检查详情；不能推断已通过。"))}</p></li>`).join("") || '<li class="validation-empty">尚无分步检查记录，不能推断已通过。</li>'}</ol>${evidence(item.evidence)}</section>`;
  }
  function render(report, options = {}) {
    options = object(options) ? options : {};
    const projectId = text(options.projectId, object(report) ? text(report.project_id, "") : "");
    if (!projectId && !object(report)) return "";
    const known = object(report) && report.schema_version === "model-validation-pipeline-v1" && report.project_id === projectId;
    const lanes = known ? array(report.lanes).filter(object) : [];
    const model = known && object(report.model_request_summary) ? report.model_request_summary : {};
    const lean = known && object(report.lean_summary) ? report.lean_summary : {};
    const notice = options.stale ? "刷新未完成 · 显示上次记录" : "科学正确性未自动验证";
    const stageHtml = known ? renderStages(report.pipeline_stages) : "";
    const protocolHtml = known ? renderProtocolAndRouting(report.protocol_audit, report.recommended_verifications) : "";
    const body = known ? `<p class="validation-boundary">以下复核模型输出契约、保存的原文定位和人工决定。结构通过、定位成功、人工接受均不代表科学正确。</p>${stageHtml}${protocolHtml}<div class="validation-summary-grid"><section><h3>模型与人工决定 · 分开计数</h3><dl>${metric("已记录请求尝试", model.recorded_attempts)}${metric("尝试次数未知的记录", model.unknown_attempt_records)}${metric("已记录模型提议", model.recorded_model_proposals)}${metric("人工接受的提议", model.human_accepted)}<div><dt>科研准确率</dt><dd class="validation-unassessed">未评估</dd></div></dl><p>${escape(text(model.note, "请求、结构校验和人工采用记录不构成科研准确率。"))}</p></section><section><h3>固定 Lean 案例 · 独立记录</h3><dl>${metric("已记录固定案例运行", lean.recorded_runs)}${metric("固定形式陈述与信任检查通过", lean.trusted_fixed_case_passes)}${metric("已记录超时", lean.timeouts)}</dl><p>只针对登记固定案例的准确形式陈述；不执行模型任意代码，不自动证明当前研究命题。</p></section></div><div class="validation-lanes">${lanes.map(lane).join("") || '<p class="validation-empty">尚无模型路径检查记录；科学判断仍需人工审阅。</p>'}</div>`
      : `<p class="validation-empty">${report ? "验证报告格式或项目归属暂不匹配，尚未评估。" : "当前项目尚未加载验证报告。旧记录仍可正常查看与编辑。"}可手动读取已保存记录，不会执行模型或 Lean。</p>`;
    return `<details class="panel model-validation-panel" data-project-id="${escape(projectId)}"><summary><span><strong>模型结果验证链（五阶受控闭环）</strong><small>契约防幻觉 → 原文指纹定位 → 数理协议检查 → 数值/反例 → Lean 4 核验</small></span><span class="validation-summary-note${options.stale ? " is-stale" : ""}">${notice}</span></summary><div class="validation-panel-body">${body}<div class="validation-refresh"><button type="button" class="button button-secondary button-small" data-action="validation-refresh" data-project-id="${escape(projectId)}" ${options.refreshing ? 'disabled aria-busy="true"' : ""}>${options.refreshing ? "正在读取验证记录" : "刷新验证记录（只读）"}</button><button type="button" class="text-button" data-action="open-benchmark-audit" data-project-id="${escape(projectId)}">在实证评估中心查看双维体检 ↗</button><p class="validation-refresh-status" role="status" aria-live="polite" aria-atomic="true">${escape(text(options.message, "只计算已保存记录；不会发起模型请求或运行 Lean。"))}</p></div></div></details>`;
  }
  return { render };
});
