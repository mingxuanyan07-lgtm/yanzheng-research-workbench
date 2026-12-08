"""Read-only validation trace and bounded pre-gate canonicalization.

Never executes a model, compiler or research tool during report().
Mechanical checks, mathematical protocol consistency, formal Lean lemma routing,
and human decisions remain explicitly distinct from general scientific truth.
"""
import copy
import hashlib
import json
import re


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def _known_project_reference_tokens(project):
    """Collect tokens belonging ONLY to sources already recorded in this project."""
    tokens = set()
    for run in project.get("literature_searches", []):
        if not isinstance(run, dict):
            continue
        for src in run.get("sources", []):
            if not isinstance(src, dict):
                continue
            sid = src.get("id")
            if isinstance(sid, str) and re.fullmatch(r"S\d+", sid.strip(), re.I):
                tokens.add(sid.strip())
            url = src.get("url")
            if isinstance(url, str) and url.strip():
                tokens.add(url.strip())
            ids = src.get("identifiers") or {}
            if isinstance(ids, dict):
                for key in ("doi", "arxiv_id"):
                    val = ids.get(key)
                    if isinstance(val, str) and val.strip():
                        tokens.add(val.strip())
            for ver in src.get("versions") or []:
                if isinstance(ver, str) and re.fullmatch(r"\d{4}\.\d{4,5}(?:v\d+)?", ver.strip()):
                    tokens.add(ver.strip())
                        # Also allow base arxiv id without vN if versioned id is in project
                    tokens.add(re.sub(r"v\d+$", "", ver.strip()))
    return sorted(tokens, key=lambda token: (-len(token), token))


def canonicalize_known_source_echoes(payload, project):
    """Strip inline prose echoes of ALREADY-IMPORTED project sources before strict validation.

    Unknown/invented URLs, DOIs, arXiv IDs, or unrecorded bracket citations are NOT
    touched so anti-hallucination validation continues to fail closed on invented refs.
    """
    if not isinstance(payload, dict):
        return payload, []
    tokens = _known_project_reference_tokens(project)
    if not tokens:
        return payload, []
    cleaned = copy.deepcopy(payload)
    actions = []
    import workflow
    aliases = {}
    for source in workflow.context_sources(project):
        raw_id = source["source_id"]
        if re.fullmatch(r"S\d+", raw_id):
            aliases.setdefault(raw_id, []).append(source)

    def scrub_text(text, field_path):
        if not isinstance(text, str) or not text:
            return text
        updated = text
        for tok in tokens:
            if re.fullmatch(r"S\d+", tok, re.I):
                pattern = re.compile(r"\[\s*" + re.escape(tok) + r"\s*\]", re.I)
                if pattern.search(updated):
                    updated = pattern.sub("（见已导入来源）", updated)
                    actions.append({"field": field_path, "kind": "known_source_tag_canonicalized"})
            else:
                pattern = re.compile(r"(?<![a-zA-Z0-9_./:#?=&%+~-])(?:arxiv:\s*|doi:\s*)?"
                                     + re.escape(tok) + r"(?![a-zA-Z0-9_/:#?=&%+~-]|\.[a-zA-Z0-9])", re.I)
                updated, count = pattern.subn("已导入题录", updated)
                if count:
                    actions.append({"field": field_path, "kind": "known_identifier_canonicalized"})
        return updated

    if isinstance(cleaned.get("revision_note"), str):
        cleaned["revision_note"] = scrub_text(cleaned["revision_note"], "revision_note")
    if isinstance(cleaned.get("assumptions"), list):
        cleaned["assumptions"] = [scrub_text(x, f"assumptions[{i}]") for i, x in enumerate(cleaned["assumptions"])]
    if isinstance(cleaned.get("recommendation"), dict):
        rec = cleaned["recommendation"]
        if isinstance(rec.get("reason"), str):
            rec["reason"] = scrub_text(rec["reason"], "recommendation.reason")
        if isinstance(rec.get("would_change_if"), list):
            rec["would_change_if"] = [scrub_text(x, f"recommendation.would_change_if[{i}]")
                                      for i, x in enumerate(rec["would_change_if"])]
    if isinstance(cleaned.get("topics"), list):
        for idx, topic in enumerate(cleaned["topics"]):
            if not isinstance(topic, dict):
                continue
            entries = topic.get("evidence")
            for pos, ev in enumerate(entries if isinstance(entries, list) else []):
                if not isinstance(ev, dict) or not isinstance(ev.get("source_id"), str):
                    continue
                candidates = aliases.get(ev["source_id"], [])
                if len(candidates) != 1:
                    continue
                source = candidates[0]
                if ev.get("relation") in ("supports", "limits"):
                    notes = workflow._confirmed_notes(project, source["run_id"], source["source_id"])
                    if not any(n["id"] == ev.get("note_id") for n in notes):
                        continue
                actions.append({"field": f"topics[{idx}].evidence[{pos}].source_id", "kind": "unique_project_source_id",
                                "from": ev["source_id"], "to": source["id"]})
                ev["source_id"] = source["id"]
            for key in ("title", "question", "known_work", "potential_difference"):
                if isinstance(topic.get(key), str):
                    topic[key] = scrub_text(topic[key], f"topics[{idx}].{key}")
            fv = topic.get("first_validation")
            if isinstance(fv, dict):
                for key in ("baseline", "success_signal"):
                    if isinstance(fv.get(key), str):
                        fv[key] = scrub_text(fv[key], f"topics[{idx}].first_validation.{key}")
                for key in ("steps", "metrics"):
                    if isinstance(fv.get(key), list):
                        fv[key] = [scrub_text(x, f"topics[{idx}].first_validation.{key}[{j}]")
                                   for j, x in enumerate(fv[key])]
            for key in ("resources", "stop_conditions", "risks", "open_questions"):
                if isinstance(topic.get(key), list):
                    topic[key] = [scrub_text(x, f"topics[{idx}].{key}[{j}]")
                                  for j, x in enumerate(topic[key])]
            if isinstance(topic.get("evidence"), list):
                for j, ev in enumerate(topic["evidence"]):
                    if isinstance(ev, dict) and isinstance(ev.get("claim"), str):
                        ev["claim"] = scrub_text(ev["claim"], f"topics[{idx}].evidence[{j}].claim")
    return cleaned, actions


def validate_pending_integrity(project, proposal, kind):
    """Re-run the actual contract and compare every normalized field at accept.

    This detects inconsistent saved previews, not authenticated provider origin.
    Existing callers separately enforce their version/context freshness gates.
    """
    submitted = proposal.get("submitted_payload")
    if not isinstance(submitted, dict):
        raise ValueError("提议缺少原始输出，无法重新校验；请重新生成并审阅。")
    if kind == "direction":
        import workflow
        if "provider_payload" in proposal:
            replayed, actions = canonicalize_known_source_echoes(proposal["provider_payload"], project)
            if (replayed != submitted or actions != proposal.get("source_normalizations")
                    or _hash(proposal["provider_payload"]) != proposal.get("provider_payload_sha256")):
                raise ValueError("原模型提议与来源规范化记录不一致，请重新审阅。")
        checked = workflow.validate_payload(submitted, project)
        stored = proposal.get("payload")
    elif kind == "theory":
        import theory
        checked = theory.validate_payload(submitted, project)
        stored = {key: proposal.get(key) for key in checked}
    else:
        raise ValueError("Unknown proposal kind")
    if _hash(checked) != _hash(stored):
        raise ValueError("提议原始输出与待审内容不一致，未应用；请重新生成并审阅。")
    if any(item["anchor_status"] in {"missing_note", "anchor_mismatch", "snapshot_mismatch"}
           for item in _evidence(project, proposal, kind)):
        raise ValueError("提议关联的笔记、原文位置或快照已不一致，未应用；请重新核对证据。")
    return checked


def _check(identifier, label, status, detail):
    return {"id": identifier, "label": label, "status": status, "detail": detail}


def _evidence(project, proposal, kind):
    payload = proposal.get("payload", {}) if kind == "direction" else proposal
    payload = payload if isinstance(payload, dict) else {}
    containers = payload.get("topics" if kind == "direction" else "proof_routes", [])
    containers = containers if isinstance(containers, list) else []
    notes = {note.get("id"): note for note in project.get("reading_notes", []) if isinstance(note, dict)}
    entries = []
    for container in containers:
        if not isinstance(container, dict):
            continue
        for item in container.get("evidence", []):
            if not isinstance(item, dict) or item.get("relation") not in {"supports", "limits"}:
                continue
            note = notes.get(item.get("note_id"))
            status = "missing_note"
            if note:
                status = "user_attested_only"
                anchor = note.get("document_anchor")
                if anchor:
                    from literature_service import validate_document_anchor
                    try:
                        validate_document_anchor(project, note.get("run_id"), note.get("source_id"), anchor)
                        snapshot = item.get("note_snapshot", item.get("snapshot", {}))
                        if not isinstance(snapshot, dict):
                            raise ValueError("Invalid evidence snapshot")
                        saved_anchor = snapshot.get("document_anchor")
                        if saved_anchor and saved_anchor != anchor:
                            status = "snapshot_mismatch"
                        elif snapshot.get("content_sha256") and snapshot["content_sha256"] != hashlib.sha256(note.get("content", "").encode("utf-8")).hexdigest():
                            status = "snapshot_mismatch"
                        else:
                            status = "exact_text_matched"
                    except (ValueError, TypeError, KeyError, AttributeError):
                        status = "anchor_mismatch"
            entries.append({"note_id": item.get("note_id"), "relation": item["relation"],
                            "anchor_status": status, "claim": item.get("claim", ""),
                            "source_authenticity": "not_automatically_verified",
                            "claim_entailment": "requires_scientific_review"})
    return entries


def protocol_consistency_checks(project):
    """Static mathematical & experimental protocol lint over active or pending candidates."""
    findings = []
    flow = project.get("workflow") or {}
    pending = flow.get("pending_proposal")
    topics = (pending.get("payload", {}).get("topics") if isinstance(pending, dict)
              else (project.get("direction_map") or {}).get("topics")) or []
    for idx, topic in enumerate(topics):
        if not isinstance(topic, dict):
            continue
        first = topic.get("first_validation") or {}
        steps = first.get("steps") or []
        success = str(first.get("success_signal") or "")
        stops = topic.get("stop_conditions") or []
        resources = topic.get("resources") or []
        known_work = str(topic.get("known_work") or "")

        for field_name, txt in [("success_signal", success)] + [("stop_conditions", str(s)) for s in stops]:
            if re.search(r"1e[−-]10[（(]残差|残差\s*[>＞<＜≤]\s*1e[−-](?:8|10|12)", txt):
                findings.append({
                    "rule_id": "nonzero_rank_k_residual",
                    "severity": "warning",
                    "target": f"topics[{idx}].{field_name}",
                    "summary": "低秩逼近最优残差受第 k+1 奇异值下界约束（如 diag(3,2,1) 的最优 rank-1 残差为 2），不宜用接近 0 的绝对残差作为通用验收阈值。",
                    "linked_lean_case": "error_triangle_split",
                })
        for step in steps:
            s_txt = str(step)
            if "严格按相同矩阵访问次数" in s_txt or ("相同预算" in s_txt and re.search(r"q\s*=\s*0.*1.*2", s_txt)):
                findings.append({
                    "rule_id": "rsvd_pass_budget_monotonicity",
                    "severity": "warning",
                    "target": f"topics[{idx}].first_validation.steps",
                    "summary": "随机 SVD 幂迭代块乘次数为 2q+2（q=0,1,2 对应 2,4,6 次访问），不同 q 不能声称相同矩阵访问预算。",
                    "linked_lean_case": "rsvd_pass_budget",
                })
            if "Z^T u_i" in s_txt and "范数" in s_txt:
                findings.append({
                    "rule_id": "pca_per_vector_variance_formula",
                    "severity": "warning",
                    "target": f"topics[{idx}].first_validation.steps",
                    "summary": "逐分量方差误差应比较 |uᵢᵀAAᵀuᵢ − zᵢᵀAAᵀzᵢ|，而非投影范数 ‖Zᵀuᵢ‖。",
                    "linked_lean_case": "pca_variance_gap_witness",
                })
        joined_steps = " ".join(str(s) for s in steps)
        if "k=10/20" in joined_steps:
            for res_txt in resources:
                if re.search(r"\b45\s*组", str(res_txt)):
                    findings.append({
                        "rule_id": "combinatorial_grid_count",
                        "severity": "warning",
                        "target": f"topics[{idx}].resources",
                        "summary": "配置网格包含 2 个目标秩 k × 3 个幂次数 q × 3 类谱 × 5 个种子 = 90 组，写 45 组漏计了秩维度。",
                        "linked_lean_case": "experiment_grid_count",
                    })
        if any(phrase in known_work for phrase in ("现有文献均未", "尚无任何文献", "首次提出")):
            findings.append({
                "rule_id": "unread_scope_overclaim",
                "severity": "info",
                "target": f"topics[{idx}].known_work",
                "summary": "局部阅读笔记不能单独支撑全领域空白或“首次”论断，建议标为待检索核实。",
                "linked_lean_case": None,
            })
    return {
        "checked_topic_count": len(topics),
        "finding_count": len(findings),
        "status": "needs_revision_review" if findings else ("clean_within_static_rules" if topics else "not_applicable"),
        "findings": findings,
        "note": "静态协议检查覆盖已知数理与实验设计陷阱（网格计数、访问预算、残差下界、指标公式），零告警不等于全文科学正确。",
    }


def route_verifications(project):
    """Map current project topics and theory obligations to concrete numerical & Lean 4 verifiers."""
    blob_parts = [str((project.get("direction_map") or {}).get("initial_idea") or "")]
    for topic in (project.get("direction_map") or {}).get("topics", []):
        if isinstance(topic, dict):
            blob_parts.extend([str(topic.get("title") or ""), str(topic.get("question") or "")])
    theory_state = project.get("theory") or {}
    if isinstance(theory_state.get("card"), dict):
        blob_parts.extend([str(theory_state["card"].get("title") or ""), str(theory_state["card"].get("statement") or "")])
    for route in theory_state.get("proof_routes", []):
        if isinstance(route, dict):
            for ob in route.get("obligations", []):
                if isinstance(ob, dict):
                    blob_parts.append(str(ob.get("statement") or ""))
    text = " ".join(blob_parts).lower()

    lean_targets = []
    if any(k in text for k in ("svd", "低秩", "low-rank", "low rank", "幂迭代", "正交化", "2q+2")):
        lean_targets.append({
            "case_id": "rsvd_pass_budget",
            "label": "随机 SVD 幂迭代矩阵访问预算单调性（2q₁+2 < 2q₂+2）",
            "role": "核验不同幂迭代轮数 q 的算子调用成本严格递增，防止同预算误判",
        })
        lean_targets.append({
            "case_id": "experiment_grid_count",
            "label": "多因子实验配置网格计数恒等式（2×3×3×5 = 90 ≠ 45）",
            "role": "核验实验协议的多维参数笛卡尔积计数完备性",
        })
    if any(k in text for k in ("pca", "主成分", "捕获方差", "krylov", "谱残差", "奇异值平台")):
        lean_targets.append({
            "case_id": "pca_variance_gap_witness",
            "label": "PCA 谱平台对角反例形式化见证（最优谱残差下捕获方差仍差 9）",
            "role": "形式化核验单一谱残差指标不足以保证主成分方向与捕获方差准确",
        })
    if any(k in text for k in ("三角不等式", "误差分解", "上界", "收敛", "ε/3", "triangle", "投影", "截断")):
        lean_targets.append({
            "case_id": "error_triangle_split",
            "label": "两阶段误差分解与三角不等式上界合成引理",
            "role": "形式化核验投影误差与截断误差（或一致逼近项）的线性上界传递",
        })
    if not lean_targets:
        lean_targets.append({
            "case_id": "implication_identity",
            "label": "基础命题逻辑恒等基线（∀ P : Prop, P → P）",
            "role": "验证本机固定 Lean 4.33.1 内核与公理闭包审计器运行正常",
        })

    import experiments
    import micro_experiments
    exp_support = experiments.supported(project)
    return {
        "numerical": {
            "supported": bool(exp_support.get("supported")),
            "executor": "randomized_svd" if exp_support.get("supported") else None,
            "reason": exp_support.get("reason", ""),
            "recommended_micro_template": micro_experiments.recommend_template(project),
        },
        "lean_cases": lean_targets,
    }


def _lane(project, kind):
    state = project.get("workflow" if kind == "direction" else "theory") or {}
    proposal = state.get("pending_proposal")
    pending = isinstance(proposal, dict)
    if not pending:
        proposal = next((entry for entry in reversed(state.get("proposals", [])) if isinstance(entry, dict)), None)
    checks = []
    if not proposal:
        return {"kind": kind, "proposal_id": None, "status": "not_run", "evidence": [],
                "scientific_validity": "not_automatically_verified", "checks": [
                    _check("model_contract", "模型输出与契约", "not_run", "尚无此路径的待审提议；兼容流程调用另计，本地模板不计为模型输出。"),
                    _check("scientific_review", "判断与证据范围", "needs_review", "科学合理性需逐项对照原文、适用条件和验证结果。")],
                "acceptance_allowed": False}
    stale = False
    valid = None
    if pending:
        if kind == "direction":
            import workflow
            stale = workflow.pending_proposal_is_stale(project)
        else:
            import theory
            stale = (proposal.get("base_card_version") != state.get("card_version")
                     or proposal.get("context_fingerprint") != theory.context_fingerprint(project))
        if not stale:
            try:
                validate_pending_integrity(project, proposal, kind)
                valid = True
            except (ValueError, TypeError, KeyError, AttributeError):
                valid = False
    checks.append(_check("model_contract", "模型输出与契约",
                         "passed" if valid else "failed" if valid is False else "not_run",
                         "已重新校验原始输出、来源绑定及待审内容一致性。" if valid else
                         "原始输出、证据绑定或待审内容未通过当前校验，不能应用。" if valid is False else
                         "历史记录保留当时状态；未将其按当前上下文重新认证。" if not pending else
                         "上下文已变化；旧提议不重新应用。"))
    checks.append(_check("context", "上下文与版本", "stale" if stale else "passed" if pending else "not_run",
                         "输入、选题或证据已改变，请重新请求并审阅。" if stale else
                         "与本次待审输入一致；接受前仍会再次检查。" if pending else "这是已处理的历史提议。"))
    evidence = _evidence(project, proposal, kind)
    failed_anchor = any(item["anchor_status"] in {"missing_note", "anchor_mismatch", "snapshot_mismatch"} for item in evidence)
    matched = bool(evidence) and all(item["anchor_status"] == "exact_text_matched" for item in evidence)
    checks.append(_check("evidence_locator", "证据与原文定位", "failed" if failed_anchor else "passed" if matched else "needs_review",
                         "笔记、快照或原文位置不一致，需要重新核对。" if failed_anchor else
                         "引用逐字匹配保存的原文；不自动认证论文来源或推论。" if matched else
                         "尚无逐字匹配的正文支撑，或只有人工自述位置；须补充原文与阅读范围。"))
    checks.append(_check("scientific_review", "判断与证据范围", "needs_review",
                         "逐项检查摘录能否支持判断、假设是否满足、指标/公式和停止标准是否合理；结构与定位通过不替代此步。"))
    decision = proposal.get("status", "pending")
    checks.append(_check("human_decision", "人工决定留档", "passed" if decision in {"accepted", "rejected"} else "needs_review",
                         "已保存接受或拒绝决定；接受表示采用规划，不等于科学结论成立。" if decision in {"accepted", "rejected"} else
                         "提议等待明确接受或拒绝；不会自动改变选题。"))
    return {"kind": kind, "proposal_id": proposal.get("id"), "status": decision,
            "checks": checks, "evidence": evidence,
            "scientific_validity": "not_automatically_verified",
            "acceptance_allowed": pending and not stale and valid is True and not failed_anchor}


def report(project):
    """Compute a public view; never run tools, make requests or mutate a project."""
    project = copy.deepcopy(project)
    lanes = [_lane(project, "direction")]
    if project.get("theory"):
        lanes.append(_lane(project, "theory"))
    calls = [item for item in project.get("model_calls", []) if isinstance(item, dict)]
    actual_attempts = sum(item["attempts"] for item in calls if type(item.get("attempts")) is int and item["attempts"] > 0)
    proposals = [item for key in ("workflow", "theory") for item in (project.get(key) or {}).get("proposals", [])
                 if isinstance(item, dict) and item.get("source") == "model"]
    lean = [item.get("verification", {}) for item in project.get("lean_runs", []) if isinstance(item, dict)]
    # Count full recorded adapter results, never an arbitrary passed string.
    verified = [item for item in lean if item.get("record_type") == "research_lean_verification"
                and item.get("status") == "passed" and item.get("trust", {}).get("passed") is True
                and item.get("trust", {}).get("audit_completed") is True
                and item.get("execution", {}).get("compiler_started") is True
                and item.get("execution", {}).get("exit_code") == 0
                and item.get("execution", {}).get("timed_out") is False]
    protocol = protocol_consistency_checks(project)
    routing = route_verifications(project)
    exp_runs = [r for r in project.get("experiments", []) if isinstance(r, dict) and r.get("status") == "success"]
    contract_ok = any(l.get("checks") and l["checks"][0]["status"] == "passed" for l in lanes)
    anchor_ok = any(any(c["id"] == "evidence_locator" and c["status"] == "passed" for c in l.get("checks", [])) for l in lanes)
    stages = [
        {"step": "01", "id": "contract_gate", "title": "输出契约与防幻觉门禁",
         "status": "passed" if contract_ok else ("not_run" if not proposals and not calls else "needs_review"),
         "detail": "JSON Schema 校验、已知项目题录回显消歧、阻断未核实外部引用与越权状态字段"},
        {"step": "02", "id": "anchor_gate", "title": "原文指纹与精确锚点核验",
         "status": "passed" if anchor_ok else "needs_review",
         "detail": "核对上传正文 SHA-256、页哈希、Unicode 字符区间与阅读笔记快照一致性"},
        {"step": "03", "id": "protocol_gate", "title": "数理与实验协议一致性审查",
         "status": "failed" if protocol["finding_count"] > 0 else ("passed" if protocol["checked_topic_count"] > 0 else "not_run"),
         "detail": f"静态核查配置网格乘积、2q+2 矩阵访问预算、非零截断基线与指标公式（发现 {protocol['finding_count']} 项待修正风险）"},
        {"step": "04", "id": "numerical_gate", "title": "参数化数值与解析反例检验",
         "status": "passed" if exp_runs else "not_run",
         "detail": f"已记录 {len(exp_runs)} 轮独立数值对照实验" if exp_runs else "可进入实验工作台运行固定随机 SVD 数值对照或查看解析反例"},
        {"step": "05", "id": "lean_and_human_gate", "title": "受控 Lean 4 形式化核验与研究者裁决",
         "status": "passed" if verified else "needs_review",
         "detail": f"已通过 {len(verified)} 次固定引理内核与公理闭包审计；已映射 {len(routing['lean_cases'])} 项关联形式引理"},
    ]
    return {"schema_version": "model-validation-pipeline-v1", "project_id": project.get("id"),
            "lanes": lanes,
            "pipeline_stages": stages,
            "protocol_audit": protocol,
            "recommended_verifications": routing,
            "model_request_summary": {"recorded_attempts": actual_attempts,
                                      "unknown_attempt_records": sum(type(item.get("attempts")) is not int for item in calls),
                                      "recorded_model_proposals": len(proposals),
                                      "human_accepted": sum(item.get("status") == "accepted" for item in proposals),
                                      "scientifically_validated": None,
                                      "note": "结构可用率、人工采用率与科学正确性分开统计；没有独立判定时不报告科研准确率。"},
            "lean_summary": {"recorded_runs": len(lean), "trusted_fixed_case_passes": len(verified),
                             "timeouts": sum(item.get("status") == "timeout" for item in lean),
                             "scope": "只核验登记固定案例的准确形式陈述，不执行模型任意代码，不自动证明当前研究命题。"}}
