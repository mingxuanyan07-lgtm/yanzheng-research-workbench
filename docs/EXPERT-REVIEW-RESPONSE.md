# 初赛专家评审意见：系统性技术方案升级与实证评估报告

> 12 月 1 日重新用保留的九份请求逐条回放，并在本机执行了新的 Lean 对照。此页保留设计沿革，决赛统计与测量范围以[验收记录](COMPETITION-ACCEPTANCE-20261201.md)为准。

更新时间：2026-11-28（面向决赛产品化完善版）。
针对初赛专家评审提出的三大核心建议——**（1）细化模型输出进入验证流程的技术方案、（2）重点解决 Lean 验证超时并提高有效输出比例、（3）选取真实科研任务分别评估“证据是否可靠”与“判断是否合理”**——团队完成了从底层执行器、五阶验证契约、多模型（DeepSeek / 通义千问）接入到交互式「实证评估中心」的全链路重构。

---

## 一、细化技术方案：模型输出如何进入五阶受控验证闭环

研证（Yanzheng）将大模型定位为**受约束的假设与规划提议器**，绝不直接采信模型自然语言或执行模型任意代码。所有外部模型（`DeepSeek-V3 / R1` 或 `Qwen-Plus / Max`）返回的 JSON 必须依次穿过 **五阶受控验证流水线**（详见 [MODEL-VALIDATION-PIPELINE.md](MODEL-VALIDATION-PIPELINE.md) 及网页端「模型结果验证链」与「实证评估」工作台）：

1. **Stage 01 · 已知题录回显消歧与严格契约门禁（Contract & Anti-Hallucination Gate）**
   - 在进入严格 Schema 校验前，新增上下文感知的 `canonicalize_known_source_echoes` 预门禁规范器：仅将模型在自由文本中自然回显的**本项目已导入来源标识**（如 `[S001]`、项目已登记的 `arXiv` / `DOI`）转写规范化，消除格式误杀；而对任何未在本项目登记的外部链接、虚构 DOI/arXiv 或越权状态字段（如 `selected_topic_id`）继续 **100% 失败闭合拦截**。
2. **Stage 02 · 原文二进制指纹与精确字符锚点核验（Document Anchor & Coverage Gate）**
   - 核对上传论文文件的 `file_sha256`、逐页提取文本 `page_sha256`、Unicode 精确字符区间 `[start, end)` 与笔记快照一致性；同时区分“仅指向章节号的短句指针”与“覆盖算法步骤/定理假设的充分正文摘录”。
3. **Stage 03 · 数理与实验协议一致性静态审查（Protocol & Mathematical Consistency Gate）**
   - 在研究者点击“接受”前，由 `protocol_consistency_checks` 自动扫描候选方案中的数理与实验设计陷阱：多因子参数笛卡尔积计数（如 `2×3×3×5 = 90 ≠ 45`）、随机 SVD 幂迭代块乘预算单调性（`2q+2` 次访问不可称同预算）、精确截断 SVD 非零残差下界（拒绝 `1e-10` 绝对零残差通用阈值）、PCA 式 (3) 瑞利商方差差值公式及降序奇异值比 $\sigma_k/\sigma_{k+1} \ge 1$ 合法域。
4. **Stage 04 · 参数化数值与解析反例检验（Parameterized Numerical & Counterexample Verifier）**
   - 模型候选经研究者选定后，自动路由至进程隔离、环境变量脱敏（剥离 `DEEPSEEK_*` / `DASHSCOPE_*` / `QWEN_*` 密钥）的固定随机 SVD 数值执行器与确定性解析反例核算器（核验列正交偏差 $\|Q^\top Q - I\|_F$、谱衰减曲线及反例边界）。
5. **Stage 05 · 受控 Lean 4.33.1 形式引理路由与人工最终裁决（Formal Kernel Audit & Human Gate）**
   - `route_verifications` 自动将模型生成的课题与理论问题卡中的开放证明义务（`obligations`）映射至 SHA-256 锁定的本机 Lean 4.33.1 形式引理库，通过内核类型检查与完整公理闭包审计（仅允许 `Classical.choice`、`propext`、`Quot.sound`，零 `sorryAx`、零 `native_decide` 额外编译器信任）后，交由研究者作显式采纳或退回决定。

---

## 二、重点解决 Lean 验证超时问题，显著提高有效输出比例

### 2.1 Lean 4 的超时与实测

早期固定短引理曾在导入阶段达到截止时间。当前执行器分别计时构建审计器、导入库和运行证明。缓存缺失时构建预算 45 秒。当前进程实际导入有独立的 60 秒预算。证明执行默认 10 秒，上限 30 秒。每次运行核查准确的目标、退出状态和公理依赖。

12 月 1 日，在新建的审计缓存目录内运行同一条固定短引理，首次用时 3.17 秒，第二次用时 1.26 秒。六个固定正例均通过，七个错误、不完整、额外公理或超时对照都按预期处理，八个参数化正反命题均得到预期结果。超时记录只给出阶段与截止时间。操作系统重启后的冷启动尚未单独测量。[正反对照](../webapp/competition_data/lean-controls.json) · [首次构建与复用](../webapp/competition_data/lean-fresh-cache.json)

### 2.2 提高模型进入验证链的有效输出比例

历史 9 次真实请求中，5 次通过当时的结构与来源检查。留档响应包括文本标号、结构化来源短编号和一次提供方截断。结构通过的草案中仍出现过不可能的谱隙条件。
- **双向提效措施**：
  1. **已知来源标识规范化**。在相同的九份历史请求中，严格入口接纳 5 份，当前入口接纳 8 份。新增接纳来自 1 份文本标号和 2 份能够唯一对应项目来源的短编号。第 9 份在提供方截断。每份请求都使用当时收到的笔记集合。[逐次回放](../webapp/competition_data/gate-replay.json)
  2. **提示词内嵌四项数理协议自检清单 + 第三阶静态协议审查**：在 `workflow.py` 输出契约中强制模型输出前核对配置笛卡尔积、`2q+2` 算子预算、非零截断 SVD 残差与 $\sigma_k/\sigma_{k+1} \ge 1$，并由前端验证链实时高亮任何残留协议告警。

---

## 三、三个真实科研任务的双维评估：证据可靠性 × 判断合理性

系统现已在后端（`webapp/benchmark_service.py`）与网页端导航栏新增 **「实证评估」工作台（`#benchmark`）**，选取三个递进的真实数理与 AI 科研任务，严格分轴评估 **Axis I（系统提供的证据是否可靠）** 与 **Axis II（基于证据作出的判断是否合理）**，支持评委在网页中**一键载入任一任务并亲自触发数值与 Lean 4 核验**：

| 真实任务 | 原始文献与核对证据范围 | 维度一：证据可靠性（Axis I） | 维度二：依证判断合理性与形式化闭环（Axis II） |
|---|---|---|---|
| **Task A**<br>子空间正交化随机 SVD 误差—代价协议 | Halko, Martinsson, Tropp (`arXiv:0909.4061v2`, p.26 Remark 4.3 & p.27 Alg. 4.4) | 8/8 技术检查通过；固定 PDF SHA-256、页哈希与两段核心机理/步骤字符区间精确闭合（覆盖度 2/2） | 拦截绝对零残差、同预算误称与 45/90 漏维三类判断缺陷；绑定 Lean 4 定理 `rsvd_pass_budget`（证明 $q_1<q_2 \Rightarrow 2q_1+2<2q_2+2$）与 `experiment_grid_count`（证明 $2\times 3\times 3\times 5 = 90 \ne 45$），并连接本机随机 SVD 实验器 |
| **Task B**<br>单一谱残差对 PCA 主成分充分性的反例证伪 | Musco & Musco (`arXiv:1504.05477v4`, p.3 §2.2 式 (3) & p.4 Fig. 1 SNAP/AMAZON0302) | 8/8 技术检查通过；精确锁定式 (3) 瑞利商方差公式与真实图数据源边界 | 解析对角反例 $AA^\top=\mathrm{diag}(10,10,1), z=e_3$ 与 Lean 4 定理 `pca_variance_gap_witness` 共同形式化证伪“近优谱残差保证主成分质量”（谱残差平方 10 达最优，但捕获方差 1 vs 10、误差为 9），收窄为双指标协议 |
| **Task C** 两阶段低秩误差 | HMT 固定版本 PDF 第 54–55 页 §9.4，Theorem 9.3、式 (9.12)–(9.13) | 摘录、页文本与文件指纹可回查 | 18 个有限数值实例满足上界。固定 Lean 引理核验了给定前提下的整数上界合成。完整矩阵定理的形式化仍有独立义务。[本次记录](competition-case-c-20261201.json) |

此外，在「实证评估」页面底部提供 **「工作台任意项目实时双维体检」**（`GET /api/projects/{id}/evaluation`），评委与研究者使用 DeepSeek 或千问新建任何课题后，均可实时运行相同的双维核查。

---

## 四、一键复现命令

```powershell
# 1. 启动工作台（浏览器访问 http://127.0.0.1:8097/#benchmark 体验实证评估中心与 DeepSeek 配置）
webapp\.venv\Scripts\python.exe -X utf8 -m uvicorn app:app --app-dir webapp --host 127.0.0.1 --port 8097

# 2. 运行 Lean 4 预编译缓存、4 项新增科研形式引理与全量 Lean 回归测试
webapp\.venv\Scripts\python.exe -X utf8 -B -m unittest webapp/tests/test_lean_service.py webapp/tests/test_lean_preparation.py webapp/tests/test_lean_integration.py -v

# 3. 运行五阶验证链、双维基准 API 与离线科研评估套件
webapp\.venv\Scripts\python.exe -X utf8 -B -m unittest webapp/tests/test_verification_pipeline.py webapp/tests/test_benchmark_and_pipeline_v2.py tests/test_research_case_evaluation.py -v

# 4. 运行全部前端、验证链 UMD 与云端隔离边界测试
node --test webapp/tests/frontend/*.cjs deploy/modelscope/test_cloud_demo.cjs
```
