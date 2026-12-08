"use strict";
// Headless Chrome against an isolated, offline workspace. The review input is a test fixture.
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { spawn } = require("node:child_process");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const root = path.resolve(__dirname, "..");
const folder = path.join(root, "output", "competition-browser-acceptance");
fs.mkdirSync(folder, {recursive:true});
const out = fs.mkdtempSync(path.join(folder, "run-"));
const server = spawn(path.join(root, "webapp/.venv/Scripts/python.exe"),
  ["-X", "utf8", "-B", path.join(__dirname, "research_journey_acceptance_server.py"), "--output", out],
  { cwd: root, windowsHide: true, stdio: ["ignore", "ignore", "pipe"] });
let logs = "", browser;
server.stderr.on("data", chunk => { logs += chunk; });
const checks = [];
const hash = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
async function main() {
  const identity = path.join(out, "SERVER.json");
  for (let i = 0; i < 160 && !fs.existsSync(identity); i++) {
    if (server.exitCode !== null) throw Error(logs);
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  const { base } = JSON.parse(fs.readFileSync(identity, "utf8"));
  browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 990 }, acceptDownloads: true });
  page.setDefaultTimeout(13000);
  const errors = [], remote = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => { if (/^https?:/.test(request.url()) && !request.url().startsWith(base + "/")) remote.push(request.url()); });
  await page.goto(base);
  await page.getByRole("link", {name: /打开决赛公开案例/}).click();
  await page.locator("#exhibit:visible").waitFor();
  assert.match(await page.locator("#pca-result").innerText(), /1\/9/);
  await page.locator("#angle").focus();
  await page.keyboard.press("Home");
  assert.equal(await page.locator("#energy").innerText(), "18 / 18");
  await page.locator('[data-angle="45"]').click();
  assert.equal(await page.locator("#energy").innerText(), "10 / 18");
  assert.equal(await page.locator("#residual").innerText(), "18 / 18");
  await page.locator('[data-angle="90"]').click();
  await page.screenshot({ path: path.join(out, "PCA-desktop.png"), fullPage: true });
  checks.push("首页入口、PCA 三个角度、键盘操作、残差与能量");
  const paperLink = page.getByRole("link", {name: /打开 PDF 第 3 页/});
  const href = await paperLink.getAttribute("href");
  assert.match(href, /\/b\/paper#page=3$/);
  const pdf = await page.request.get(base + href);
  await page.getByText("核对固定版本与文件指纹").click();
  assert.equal(hash(await pdf.body()), await page.locator("#paper-sha").innerText());
  await page.locator("#passages details summary").first().click();
  assert.ok((await page.locator("#passages .quote").first().innerText()).length > 100);
  checks.push("论文页码深链接、PDF 字节指纹、摘录展开");
  await page.locator('[data-case="a"]').click();
  await page.locator("#qr:visible").waitFor();
  await page.locator("#family").selectOption("slow_decay");
  await page.locator("#rank").selectOption("20");
  assert.equal(await page.locator("#qr-rows tr").count(), 3);
  assert.deepEqual(await page.locator("#qr-rows tr td:nth-child(2)").allTextContents(), ["2", "4", "6"]);
  const download = page.waitForEvent("download");
  await page.locator("#csv-link").click();
  const downloaded = await download;
  assert.equal(downloaded.suggestedFilename(), "paired-qr.csv");
  const manifest = await (await page.request.get(base + "/api/showcase/cases/a/run")).json();
  assert.equal(hash(fs.readFileSync(await downloaded.path())), manifest.results_sha256);
  await page.screenshot({ path: path.join(out, "SVD-desktop.png"), fullPage: true });
  await page.reload();
  await page.locator("#qr:visible").waitFor();
  await page.goBack();
  await page.locator("#pca:visible").waitFor();
  checks.push("随机 SVD 筛选、模型与实验材料、下载校验、刷新与浏览器后退");
  await page.route("**/api/showcase/cases/a", route => route.fulfill({status:503, body:"{}"}), {times:1});
  await page.locator('[data-case="a"]').click();
  await page.locator("#retry:visible").waitFor();
  assert.equal(await page.locator("#exhibit").isVisible(), false);
  await page.locator("#retry").click();
  await page.locator("#qr:visible").waitFor();
  await page.setViewportSize({ width:390, height:844 });
  for (const name of ["a", "b"]) {
    await page.locator('[data-case="' + name + '"]').click();
    await page.locator("#exhibit:visible").waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
  }
  await page.screenshot({ path: path.join(out, "PCA-mobile.png"), fullPage: true });
  checks.push("读取失败后重试、390px 双案例布局");
  const empty = await (await page.request.get(base + "/api/projects")).json();
  assert.equal((empty.projects || empty).length, 0);
  const facts = await (await page.request.get(base + "/__research_qa__")).json();
  assert.equal(facts.model_network_calls, 0);
  assert.deepEqual(remote, []);
  checks.push("公开展示零项目写入、零外部请求");
  await page.setViewportSize({ width:1440, height:990 });
  await page.getByRole("link", {name:/返回实证评估/}).click();
  await page.locator('[data-action="load-benchmark-task"][data-task-id="task_b_pca"]').click();
  await page.locator(".research-journey").waitFor();
  await page.locator('button[data-view="benchmark"]').click();
  await page.getByRole("link", {name:/交给 Codex 审阅/}).click();
  await page.locator("#exchange:visible").waitFor();
  const packet = await (await page.request.get(new URL(await page.locator("#packet").getAttribute("href"), base).href)).json();
  assert.equal(packet.context.target.kind,"selected_topic");
  const fixture = {packet_sha256:packet.packet_sha256, evidence:"traceable", evidence_reason:"测试夹具可定位到论文页。",
    note_ids:[packet.context.notes[0].id], judgment:"narrow", judgment_reason:"测试夹具要求补充逐分量指标。",next_step:"核对方差。"};
  async function upload(value) {
    await page.locator("#review-file").setInputFiles({name:"review.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify(value))});
  }
  await upload({...fixture,packet_sha256:"0".repeat(64)});
  await page.getByText(/对应其他版本或项目/).waitFor();
  await upload(fixture);
  await page.getByText("已保存本次审阅。").waitFor();
  await page.reload();
  await page.getByText("收窄 · 对应当前材料").waitFor();
  await page.locator("#records summary").click();
  assert.ok((await page.locator("#records blockquote").innerText()).length > 50);
  checks.push("载入可编辑项目、审阅材料导出、旧版拒收、导入与重开、引用回查");
  assert.deepEqual(errors, []);
  assert.deepEqual(remote, []);
  console.log(JSON.stringify({ok:true, checks, chrome:browser.version(), screenshots:out},null,2));
}
main().catch(error => { console.error(error); process.exitCode = 1; }).finally(async () => {
  try { if (browser) await browser.close(); } finally { server.kill(); }
});
