"use strict";

// Offline synthetic report fixtures. No model, Lean, browser or research database.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const root = path.resolve(__dirname, "../../..");
const modulePath = path.join(root, "webapp/static/validation-pipeline.js");
const { render } = require(modulePath);

function report(projectId = "alpha") {
  return {
    schema_version: "model-validation-pipeline-v1", project_id: projectId,
    lanes: [{ kind: "direction", proposal_id: "proposal-1", status: "pending", acceptance_allowed: true,
      scientific_validity: "not_automatically_verified",
      checks: [{ id: "model_contract", label: "模型输出与契约", status: "passed", detail: "仅程序范围通过。" },
        { id: "scientific_review", label: "判断与证据范围", status: "needs_review", detail: "仍需核对公式、适用条件与原文。" }],
      evidence: [{ note_id: "note-1", relation: "supports", anchor_status: "exact_text_matched", claim: "仅支持实现依据" }] }],
    model_request_summary: { recorded_attempts: 9, unknown_attempt_records: 0, recorded_model_proposals: 5, human_accepted: 1,
      scientifically_validated: null, note: "分开统计，不作为科研准确率。" },
    lean_summary: { recorded_runs: 3, trusted_fixed_case_passes: 2, timeouts: 1 }
  };
}

test("UMD renderer loads in the browser without fetching or executing tools", () => {
  const sandbox = { window: {}, fetch() { throw Error("Rendering must not fetch"); } };
  vm.runInNewContext(fs.readFileSync(modulePath, "utf8"), sandbox);
  assert.equal(typeof sandbox.window.YanzhengValidation.render, "function");
  const input = report(), before = JSON.stringify(input);
  const html = sandbox.window.YanzhengValidation.render(input);
  assert.match(html, /模型结果验证链/);
  assert.doesNotMatch(html, /data-action="(?:advance|lean-run|theory-propose)"/);
  assert.equal(JSON.stringify(input), before);
});

test("mechanical success is not promoted to scientific validation or an accuracy score", () => {
  const input = report();
  input.scientific_validity = "verified";
  input.lanes[0].scientific_validity = "verified";
  input.model_request_summary.scientifically_validated = 999;
  const html = render(input);
  assert.match(html, /结构通过、定位成功、人工接受均不代表科学正确/);
  assert.match(html, /科研准确率<\/dt><dd class="validation-unassessed">未评估/);
  assert.match(html, /程序条件允许进入人工确认；请先审阅科学内容/);
  assert.doesNotMatch(html, /999|100%|科研准确率[^<]*[0-9]/);
});

test("failed not-run stale and review-needed checks remain visibly distinct", () => {
  const input = report();
  input.lanes[0].acceptance_allowed = false;
  input.lanes[0].checks = ["passed", "failed", "needs_review", "not_run", "stale"].map(status => ({ status, label: status, detail: "fixture" }));
  const html = render(input);
  for (const label of ["程序范围内通过", "检查未通过", "待人工审阅", "尚未评估", "旧上下文 · 待重核"]) assert.match(html, new RegExp(label));
  assert.match(html, /当前提议不能直接接受/);
  assert.match(html, /validation-status-failed/);
  assert.match(html, /validation-status-unknown/);
});

test("history keeps the human decision without pretending it was rechecked in the current context", () => {
  const input = report();
  input.lanes[0].status = "accepted";
  input.lanes[0].checks = [{ label: "历史模型契约", status: "not_run", detail: "历史提议未按当前上下文重新认证。" }];
  const html = render(input);
  assert.match(html, /人工已接受/); assert.match(html, /不重新认证历史结论/);
  assert.match(html, /尚未评估/);
  assert.doesNotMatch(html, /科学结论已通过|当前上下文已通过/);
});

test("model and fixed Lean counts stay separate and missing numbers do not become zero", () => {
  const input = report();
  input.model_request_summary.recorded_attempts = undefined;
  input.model_request_summary.human_accepted = "1";
  input.model_request_summary.unknown_attempt_records = 2;
  input.lean_summary.trusted_fixed_case_passes = 7;
  const html = render(input);
  assert.match(html, /已记录请求尝试<\/dt><dd>未记录/);
  assert.match(html, /人工接受的提议<\/dt><dd>未记录/);
  assert.match(html, /尝试次数未知的记录<\/dt><dd>2/);
  assert.match(html, /固定形式陈述与信任检查通过<\/dt><dd>7/);
  assert.match(html, /不执行模型任意代码，不自动证明当前研究命题/);
});

test("all report text is escaped and prototype-named statuses cannot become CSS or labels", () => {
  const input = report('alpha" onclick="bad');
  input.lanes[0].kind = '__proto__'; input.lanes[0].status = 'constructor';
  input.lanes[0].proposal_id = '<img src=x onerror="bad">';
  input.lanes[0].checks = [{ label: '<svg onload="bad">', detail: '<script>bad()</script>', status: '__proto__' }];
  input.lanes[0].evidence = [{ note_id: '<a href="javascript:bad">', relation: '__proto__', anchor_status: 'constructor', claim: '<iframe src=x>' }];
  input.model_request_summary.note = '<b>untrusted</b>';
  const html = render(input);
  for (const marker of ["&lt;img", "&lt;svg", "&lt;script&gt;", "&lt;iframe", "&lt;b&gt;"]) assert.ok(html.includes(marker));
  assert.match(html, /data-project-id="alpha&quot; onclick=&quot;bad"/);
  assert.match(html, /状态未记录或不受支持/);
  assert.doesNotMatch(html, /<script>|<img|<svg|<iframe|<b>|validation-status-__proto__/);
});

test("legacy absent reports and unrecognized versions have an honest non-evaluated state", () => {
  assert.equal(render(null), "");
  assert.match(render(null, { projectId: "alpha" }), /旧记录仍可正常查看与编辑/);
  assert.match(render({ ...report(), schema_version: "future" }), /尚未评估/);
  assert.match(render(report(), { projectId: "other" }), /项目归属暂不匹配/);
  assert.doesNotThrow(() => render({ ...report(), lanes: [null, "unexpected", { checks: "bad", evidence: {} }] }, null));
});

test("evidence mismatches and manual-only locators never get an exact-match description", () => {
  const input = report();
  input.lanes[0].evidence = ["missing_note", "snapshot_mismatch", "anchor_mismatch", "user_attested_only"].map(anchor_status => ({ note_id: anchor_status, relation: "limits", anchor_status }));
  const html = render(input);
  assert.match(html, /关联笔记不可用/); assert.match(html, /历史快照不一致/);
  assert.match(html, /原文定位核对未通过/); assert.match(html, /仅有用户自述阅读位置/);
  assert.doesNotMatch(html, /逐字匹配保存的原文/);
});

function appHarness(handler) {
  const requests = [], targets = new Map(), events = {};
  targets.set("#initial-idea", { addEventListener() {} });
  targets.set("#mobile-menu", { addEventListener() {} });
  const button = { dataset: { projectId: "alpha" }, disabled: false, focuses: 0, focus() { this.focuses++; } };
  const panel = { dataset: { projectId: "alpha" }, open: true, rendered: [], querySelector: () => button };
  Object.defineProperty(panel, "outerHTML", { set(value) { this.rendered.push(value); button.disabled = /disabled aria-busy="true"/.test(value); } });
  button.closest = () => panel;
  targets.set("all:.model-validation-panel", [panel]);
  const document = {
    querySelector: selector => targets.get(selector) || null,
    querySelectorAll: selector => targets.get("all:" + selector) || [],
    addEventListener(name, callback) { events[name] = callback; }
  };
  const sandbox = { window: { YanzhengValidation: { render }, addEventListener() {} }, document,
    console, URL, Blob, Intl, Date, setTimeout, clearTimeout,
    fetch: async (url, options) => { requests.push({ url, options }); return handler(url, options); } };
  let source = fs.readFileSync(path.join(root, "webapp/static/app.js"), "utf8").replace(/\r\n/g, "\n");
  const cut = source.lastIndexOf("\n  paintIcons();\n  restoreIntakeDraft();");
  assert.ok(cut > 0);
  source = source.slice(0, cut) + "\nwindow.appTest={state,validationViews,refreshValidationReport,renderValidationPanel};\n})();";
  vm.runInNewContext(source, sandbox);
  const app = sandbox.window.appTest;
  app.state.project = { id: "alpha", updated_at: "revision-1", validation_report: report() };
  app.state.readingDrafts.alpha = { content: "unsaved interpretation" };
  return { ...app, requests, button, panel, events };
}

test("explicit refresh only reads the validation endpoint and preserves research drafts and open panel", async () => {
  const fresh = report(); fresh.lean_summary.recorded_runs = 4;
  const app = appHarness(async () => ({ ok: true, json: async () => fresh }));
  assert.equal(app.requests.length, 0);
  await app.refreshValidationReport(app.button);
  assert.equal(app.requests.length, 1); assert.equal(app.requests[0].url, "/api/projects/alpha/validation");
  assert.equal(app.requests[0].options.method, undefined);
  assert.equal(app.state.project.validation_report.lean_summary.recorded_runs, 4);
  assert.equal(app.state.readingDrafts.alpha.content, "unsaved interpretation");
  assert.equal(app.state.mutating, false); assert.equal(app.panel.open, true);
  assert.ok(app.panel.rendered.some(value => value.includes('disabled aria-busy="true"')));
  assert.match(app.panel.rendered.at(-1), /aria-live="polite"/);
  assert.match(app.panel.rendered.at(-1), /验证记录已刷新/);
  assert.equal(app.button.focuses, 1);
});

test("refresh failure retains the old report and explicitly marks it as the previous data", async () => {
  const app = appHarness(async () => ({ ok: false, status: 503, json: async () => ({ detail: '<script>unavailable</script>' }) }));
  const old = app.state.project.validation_report;
  await app.refreshValidationReport(app.button);
  assert.equal(app.state.project.validation_report, old);
  assert.equal(app.validationViews.alpha.stale, true);
  assert.equal(app.validationViews.alpha.refreshing, false);
  assert.match(app.panel.rendered.at(-1), /刷新未完成 · 显示上次记录/);
  assert.match(app.panel.rendered.at(-1), /&lt;script&gt;unavailable&lt;\/script&gt;/);
  assert.doesNotMatch(app.panel.rendered.at(-1), /<script>/);
});

test("a project change while reading prevents an old validation response from replacing current facts", async () => {
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  const app = appHarness(async () => pending);
  const old = app.state.project.validation_report, operation = app.refreshValidationReport(app.button);
  await app.refreshValidationReport(app.button); assert.equal(app.requests.length, 1);
  app.state.project.updated_at = "revision-2";
  release({ ok: true, json: async () => report() }); await operation;
  assert.equal(app.state.project.validation_report, old);
  assert.match(app.validationViews.alpha.message, /研究记录已变化/);
});

test("wrong-project reports are rejected and switching projects isolates pending refreshes", async () => {
  const app = appHarness(async () => ({ ok: true, json: async () => report("other") }));
  const old = app.state.project.validation_report;
  await app.refreshValidationReport(app.button);
  assert.equal(app.state.project.validation_report, old);
  assert.match(app.validationViews.alpha.message, /与当前项目不一致/);
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  const switched = appHarness(async () => pending);
  const operation = switched.refreshValidationReport(switched.button);
  switched.state.opening++;
  const beta = { id: "beta", validation_report: report("beta") }; switched.state.project = beta;
  release({ ok: true, json: async () => report() }); await operation;
  assert.equal(switched.state.project, beta);
  assert.equal(switched.validationViews.alpha.refreshing, false);
});

test("the standalone renderer is loaded before app integration and has responsive narrow-screen styles", () => {
  const html = fs.readFileSync(path.join(root, "webapp/static/index.html"), "utf8");
  assert.ok(html.indexOf('src="/static/validation-pipeline.js"') < html.indexOf('src="/static/app.js"'));
  const source = fs.readFileSync(path.join(root, "webapp/static/app.js"), "utf8");
  assert.ok(source.includes("renderResearchJourney(project) + renderValidationPanel(project)"));
  assert.ok(source.includes("tabs + picker + renderValidationPanel(project)"));
  const css = fs.readFileSync(path.join(root, "webapp/static/styles.css"), "utf8");
  assert.match(css, /@media\(max-width:700px\)\{\.model-validation-panel/);
});
