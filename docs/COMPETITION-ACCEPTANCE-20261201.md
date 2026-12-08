# 研证决赛验收 · 2026 年 12 月 1 日

Windows 上双击仓库根目录的「启动决赛演示」。它会打开本机公开案例，使用单独的演示数据库。如果机器尚未安装环境，先运行 `webapp/Setup-Workbench.ps1`。本次演示的论文、模型原答、实验表格和运行记录都已随项目保存。[启动器](../启动决赛演示.cmd) · [本机案例页](http://127.0.0.1:8108/showcase) · [三分钟中文解说视频](assets/研证-决赛演示.mp4)

## 三分钟验收

| 视频时间 | 操作 | 可以核对的结果 |
| --- | --- | --- |
| 0:00–0:57 | 打开案例 B，在第一轴、中间和第三轴之间切换。展开论文摘录并打开 PDF | 残差平方始终为 18，捕获能量分别为 18、10、2。跳转位置为 Musco 与 Musco 固定版本第 3、4 页。论文图 1 使用真实图数据，界面矩阵是独立构造的反例。 |
| 0:57–1:40 | 打开案例 A，切换谱型和目标秩，下载实验明细 | 同一矩阵及采样起点下比较两种 QR 策略。表中给出五个采样种子的中位数，CSV 有 180 行，运行清单可核对指纹。 |
| 1:40–2:24 | 展开 Lean 记录，再从实验工作台查看任务 C 的数值结果与固定引理 | 可以分别核对首次构建耗时、预期失败的夹具、18 个数值实例，以及整数上界合成引理的准确陈述。 |
| 2:24–3:00 | 从实证评估进入「交给 Codex 审阅」，查看材料与保存的意见 | 本次审阅对 C 采用有限数值复核，收窄形式化结论。研究问题、提议、证据与执行摘要的指纹对应后，系统才接收意见。 |

## 模型输出怎样进入验证

系统保存模型提议，逐字段核对结构、来源与笔记。短编号只在能唯一指向当前项目来源时转换。对于支撑或限制论断，还需匹配该来源的有效笔记。新提议同时保存模型提交的结构化内容、转换记录和待审版本。应用前会重新核对三者及论文锚点。随后可以分别开展数理条件检查、数值实验和对应命题的 Lean 核验。

用初赛归档的 9 份真实 Qwen 请求逐条回放，每条都限制到当时请求实际包含的论文与笔记。直接严格校验有 5 份进入待审，使用原有的正文标号规范化有 6 份，通过本次可消歧的结构化来源编号修复后有 8 份。余下 1 份在提供方截断。通过比例衡量这两项任务的输入契约，科学合理性按案例独立判断。[逐次结果与指纹](../webapp/competition_data/gate-replay.json) · [离线回放脚本](../scripts/replay_competition_calls.py)

## 证据与研究判断

| 任务 | 证据 | 审阅和实际验证 |
| --- | --- | --- |
| A · 随机 SVD | Halko、Martinsson、Tropp 的固定版本 PDF 第 26 页 Remark 4.3 与第 27 页 Algorithm 4.4 | 模型的 0.01 门槛在平台谱上不可达。采用同一矩阵的最优秩 k 残差作基线。3 类谱 × 2 个秩 × 3 个幂次数 × 5 个种子构成 90 对，每对两种策略各重复 3 次，共 540 次执行。配对谱残差比的最大绝对差约为 2.44 × 10⁻¹⁵。该结论限于本次双精度合成矩阵。 |
| B · PCA | Musco 与 Musco 的固定版本 PDF 第 3 页 §2.2、式 (3)，第 4 页图 1 图注 | 模型要求降序正奇异值比小于 0.3。Codex 退回该条件。中心化矩阵的解析反例表明，最优谱残差可以与仅 1/9 的方向捕获能量同时出现，因此验收增加逐分量方差。 |
| C · 投影与截断误差 | Halko 等固定版本 PDF 第 54–55 页 Theorem 9.3、式 (9.12) 与 (9.13) | 120 × 80 矩阵、目标秩 8、过采样 8、幂次数 0 或 1。三类矩阵各取三个采样种子，18 次均满足谱范数上界，实测左侧与上界之比最大为 0.77979。Lean 核验给定前提下的整数上界合成。矩阵谱范数、投影收缩和最佳截断仍有单独的形式化义务。 |

A、B 的千问原答及 Codex 意见均为存档重放。C 的数值实验、固定引理和 Codex 文件审阅在本轮实际完成。原项目中已有的个人决定保留原归属。[A 实验 CSV](../webapp/competition_data/results.csv) · [A 运行环境与清单](../webapp/competition_data/run.json) · [A、B 的原审阅](../webapp/competition_data/codex-case-review.md) · [C 的审阅包、意见及实测数据](competition-case-c-20261201.json)

## Lean 与审阅的运行边界

- 缓存缺失时先构建审计器，预算 45 秒。每次实际导入最多 60 秒，证明执行默认 10 秒。参数模板需要在核验原命题或其否定后才给出相应结论。超时、未完成与环境故障分别保存。
- 本次实机测试包含 6 个固定正例、7 个应当报错、拒绝、不完整或超时的对照，以及四类模板各一正一反。21/21 符合预期，其中 4 个否定命题通过内核与公理审计。在全新审计缓存目录内，同一条短引理首次用时 3.17 秒，再次用时 1.26 秒。操作系统重启后的冷启动和多人并发负载仍待测量。[对照明细](../webapp/competition_data/lean-controls.json) · [两次独立进程记录](../webapp/competition_data/lean-fresh-cache.json)
- 任一已有候选的本机研究，可以从「实证评估 → 交给 Codex 审阅」下载材料，把 Codex 返回的 JSON 导入。已保存的意见按项目和材料指纹关联，材料变化后保留为历史版本。文件导入保存来源类型。普通工作台配置 `OPENAI_API_KEY` 和 `YANZHENG_REVIEW_MODEL` 后，也提供显式发送到 OpenAI Responses 的按钮，成功时记录实际模型与请求 ID。此在线分支使用模拟响应验证了成功、结构不合格和失败路径，本次实际演示使用文件回传。

## 复核

本机运行 457 项后端与 Skill 测试，453 项通过，4 项创建真实符号链接的测试因 Windows 权限跳过。另有 148 项前端、36 项云端边界及 22 项科研案例评测通过。Chrome 验收覆盖桌面与 390 像素宽度、PDF 和 CSV 指纹、失败重试、审阅导入与过期拒收。视频为实际界面操作，180 秒、1080p，含中文合成旁白与字幕。[验收数据与文件指纹](competition-validation-20261201.json)

下列 PowerShell 命令从仓库根目录执行。数值实验输出请使用新目录，Lean 与回放记录请使用新文件。浏览器脚本使用 Chrome 和 Playwright，必要时以 `PLAYWRIGHT_MODULE` 指定已安装的模块路径。

```powershell
$python = '.\webapp\.venv\Scripts\python.exe'
& $python -X utf8 -B scripts/check_workbench.py --json
& $python -X utf8 -B scripts/run_tests.py --suite all
& $python -X utf8 -B scripts/public_case_experiment.py --suite full --paired-qr --output tmp/my-paired-qr
& $python -X utf8 -B scripts/competition_lean_check.py --output tmp/my-lean-controls.json
& $python -X utf8 -B scripts/replay_competition_calls.py --output tmp/my-gate-replay.json
node --test webapp/tests/frontend/*.cjs deploy/modelscope/test_cloud_demo.cjs
node scripts/competition_browser_acceptance.cjs
```
