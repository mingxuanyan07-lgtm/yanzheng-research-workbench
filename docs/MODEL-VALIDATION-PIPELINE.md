# 模型结果验证链

研证将模型输出的程序检查、阅读证据定位、科学审阅和人工决定分别留档。该验证链帮助研究者看清“哪一步检查过、哪一步未完成”，不把结构正确、原文逐字匹配或人工接受合并为科研准确率。

研究页和理论工作台均提供默认折叠的“模型结果验证链”。旧项目缺少报告时仍可查看和编辑，并可手动读取验证记录。展开面板或加载渲染模块不会调用模型、执行 Lean 或重跑实验。

## 数据与页面路径

模型输出与执行的关系如下，工具运行必须由用户另行明确发起：

```mermaid
flowchart TD
    M[千问返回JSON] --> C[严格输出契约与来源编号检查]
    C -->|不合格| F[保存失败原因与本轮输入]
    C -->|合格| P[保存原始输出和归一待审预览]
    P --> R[接受前核对当前上下文并重新校验]
    R -->|过期或内容不一致| F
    R --> H[研究者核对证据范围后接受或拒绝]
    H -->|采用规划| V[保存版本与决定]
    V -->|用户明确运行登记案例| T[固定NumPy或受限Lean执行器]
    T --> E[保存实际结果、失败与超时]
    E --> S[与原文一起供下一轮科学审阅]
```

`workflow.store_proposal`和`theory.store_proposal`保留`submitted_payload`；接受入口调用`validate_pending_integrity`重新生成可允许的归一内容并比对待审预览。模型不能写入来源原件、用户选题或“已验证”的执行事实。定位核查使用文档归属、文件和页文本指纹、字符范围、原句；任务中的公式、可达阈值、预算及支持范围仍需独立科学检查。具体真实任务评估见[双维评估](RESEARCH-CASE-EVALUATION.md)。

```mermaid
flowchart LR
    A[项目已保存记录] --> B[只读报告计算]
    B --> C[项目 GET 的 validation_report]
    B --> D[GET /api/projects/id/validation]
    C --> E[验证链面板]
    D --> E
    F[显式刷新按钮] --> D
```

后端由 `webapp/verification_pipeline.py` 计算 `model-validation-pipeline-v1` 报告，不持久化一份新的“已验证”结论。报告按 `direction` 和 `theory` 列出当前待审或最近历史提议，每条路径包含提议 ID、处理状态、分步检查、证据关联和程序是否允许进入接受流程。

待审提议在接受前重新校验保存的原始输出，并比对归一后的内容与待审预览；上下文、证据或内容不一致时，不能应用。此比对发现保存内容不一致，不构成模型提供商来源认证。历史已处理提议不会按新上下文补写为通过，缺少评估的旧路径保留“尚未评估”。兼容旧流程的直接模型调用与本地模板另行区分；没有待审提议记录不等于从未调用过模型。

## 各层检查的含义

| 层次 | 可检查的内容 | 不能据此推出 |
| --- | --- | --- |
| 模型输出契约 | 原始输出结构、来源与笔记绑定、待审内容一致性 | 公式、研究方向或科学论断正确 |
| 上下文与版本 | 待审输入、卡版本和当前保存背景是否一致 | 历史提议在当前背景下仍然有效 |
| 原文定位 | 笔记、快照、文件及页文本指纹、字符范围和原句匹配 | 文件来自真实出版物、原句足以支持推论 |
| 科学审阅 | 列出需逐项核对的假设、适用条件、指标、公式和停止标准 | 程序已经完成独立科研审稿 |
| 人工决定 | 是否保存接受或拒绝、采用了哪份研究规划 | 接受即证明结论成立 |
| 固定 Lean 案例 | 登记案例的准确形式陈述与信任检查 | 模型任意代码被执行、当前自然语言研究命题已获证明 |

`acceptance_allowed=true` 只表示当前程序条件允许人工确认，不会自动接受提议。科学有效性始终是 `not_automatically_verified`，界面持续显示“科学正确性未自动验证”。

每项检查保留以下状态，状态名称之外还有对应的检查详情，避免仅靠颜色表达：

| 状态 | 界面表达 |
| --- | --- |
| `passed` | 程序范围内通过 |
| `failed` | 检查未通过 |
| `needs_review` | 待人工审阅 |
| `not_run` | 尚未评估 |
| `stale` | 旧上下文，待重核 |

证据逐项区分“逐字匹配保存的原文”“仅有用户自述阅读位置”“笔记不可用”“快照变化”和“原文定位失配”。这些是定位事实，不自动判定摘录与科研判断之间的支持关系。

## 统计口径

模型请求统计与 Lean 运行统计分开展示：

- `model_request_summary.recorded_attempts` 是显式记录的实际尝试次数合计；`unknown_attempt_records` 单列尝试次数缺失的记录，不把未知次数算作请求成功。
- `recorded_model_proposals` 与 `human_accepted` 分别记录模型提议及人工接受数，不用两者相除表示科研准确率。
- `scientifically_validated` 保留未评估值，界面显示“科研准确率：未评估”，不转换为零或百分比。
- `lean_summary` 独立展示固定案例运行数、准确形式陈述及信任检查通过数、超时数；不增加模型科研正确次数。

缺失、非数值或非法计数显示“未记录”；只有明确保存的零才显示 `0`。

## 前端模块与只读刷新

`webapp/static/validation-pipeline.js` 是独立 UMD 模块，浏览器通过 `window.YanzhengValidation.render(report, options)` 获得 HTML，Node 通过 `require()` 测试。模块不依赖 DOM、不读取存储、不发送请求。它转义全部报告文本，状态样式仅使用白名单；不把未知状态或原型属性名当作通过。

`app.js` 只负责接入报告与显式刷新。按钮请求 `GET /api/projects/{id}/validation`，处于读取中时显示 busy 状态并阻止重复请求。响应必须属于当前项目和已知报告版本；读取期间项目修改或切换时，不以旧响应覆盖当前事实。

刷新仅替换验证面板，保留研究表单、阅读解释等未保存草稿、面板展开状态和操作焦点。失败时保留上一份报告，明确标为“刷新未完成，显示上次记录”，并通过 `aria-live` 宣告结果。它不会自动轮询，也不以读取失败触发模型或 Lean 重试。

主要界面定位：`.model-validation-panel`、`.validation-lane[data-validation-kind]`、`.validation-checks`、`.validation-summary-grid`、`[data-action="validation-refresh"]` 和 `.validation-refresh-status[aria-live="polite"]`。布局在窄屏切为单列，长 ID 与检查详情可换行。

## Lean 执行详情的阶段区分

固定案例将导入准备与案例执行分别限时，界面展示已保存的 `case_started`、`preparation_duration_ms`、`case_duration_ms`、`timeout_phase`，以及准备、案例和总编译时限。旧记录缺失这些字段时显示“未记录”，不推断准备耗时或案例耗时为零。已经记录的准备阶段超时、案例阶段超时和环境不可用分别保留。

本轮说明限定在实测的固定短引理范围，未将 OS 热文件缓存下的新进程复测称为重启后的冷缓存验证，也不据此宣称普遍性能提升。固定案例通过仍不自动关闭理论问题卡中的科学审阅义务。

## 离线验证

```powershell
node --check webapp/static/validation-pipeline.js
node --check webapp/static/app.js
node --check webapp/static/lean-ui.js
node --test webapp/tests/frontend/test_validation_pipeline.cjs
node --test webapp/tests/frontend/*.cjs
```

验证链专项 13 项和当前统一前端 129 项通过。新增测试覆盖失败、未评估和旧上下文呈现，统计边界，原型属性与文本转义，显式只读刷新、失败保留旧数据、草稿保留、并发及项目隔离；Lean 界面另检查阶段耗时、独立限时、旧字段缺失和不可信阶段文本。以上为离线合成报告与请求替身测试，不执行真实 Lean 或模型，不代替真实浏览器布局及后端契约验收。
