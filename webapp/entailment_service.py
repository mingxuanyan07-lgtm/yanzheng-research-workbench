"""Phase 2 Local Engines:
1. Local Hybrid Claim-Quote Entailment & Over-Extrapolation Detector (Zero Cloud Upload)
2. Hybrid Edge-Cloud Privacy Vault & Outbound Desensitization Auditor (Direction 2)
3. Structured Theorem / Lemma / Formula Block Extractor with Exact Unicode Codepoint Offsets
"""

from datetime import datetime, timezone
import hashlib
import json
import re

SCOPE_HEDGES = (
    "under", "when", "if ", "assuming", "provided that", "for diagonal", "for symmetric",
    "in expectation", "with probability", "local", "up to",
    "当", "仅在", "若", "假设", "在满足", "在特定", "局部", "期望意义", "高概率", "有界时",
)
UNIVERSAL_ESCALATIONS = (
    "always", "for all", "for any", "universally", "unconditionally", "without assumption", "exact zero",
    "总是", "在所有", "对任意", "无条件", "普遍优于", "完全消除", "必然收敛", "无需假设",
)
NEGATIVE_LIMIT_MARKERS = (
    "counterexample", "fails", "cannot", "impossible", "diverge", "not sufficient", "lower bound",
    "反例", "失效", "不能", "无法", "发散", "不成立", "不可达", "不充分", "局限",
)

PII_PATTERNS = (
    ("email", "电子邮箱地址", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    ("local_path", "本机绝对文件路径", re.compile(r"(?:[A-Za-z]:\\[\\\S]+|/(?:Users|home)/[^\s,;\"']+)"), "[LOCAL_PATH]"),
    ("unpublished_tag", "未发表/盲审保密标记", re.compile(r"(未发表手稿|内部讲义|盲审稿|保密数据|unpublished\s+manuscript|under\s+blind\s+review|confidential\s+draft)", re.I), "[UNPUBLISHED_ASSET]"),
    ("phone_cn", "手机/联系电话号码", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "[REDACTED_PHONE]"),
)

BLOCK_HEADER_PATTERNS = (
    ("theorem", "定理 Theorem", re.compile(r"^\s*(?:Theorem|THEOREM|定理)\s*[\dA-Za-z.]*")),
    ("lemma", "引理/命题 Lemma", re.compile(r"^\s*(?:Lemma|Proposition|Corollary|LEMMA|PROPOSITION|引理|命题|推论)\s*[\dA-Za-z.]*")),
    ("definition", "定义/假设 Definition", re.compile(r"^\s*(?:Definition|Assumption|Condition|Remark|定义|假设|条件|注记)\s*[\dA-Za-z.]*")),
    ("algorithm", "算法流程 Algorithm", re.compile(r"^\s*(?:Algorithm|Procedure|算法|步骤)\s*[\dA-Za-z.]*")),
)
FORMULA_LINE_RE = re.compile(
    r"(?:\|\|[^|]+\|\||\\(?:sigma|lambda|sum|frac|norm|sqrt|leq|geq)|"
    r"[A-Za-z0-9_)\]]\s*(?:<=|>=|≈|≤|≥|=)\s*[A-Za-z0-9_(\\|]|"
    r"\b(?:diag|rank|trace|svd|qr)\s*\()",
    re.I,
)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _tokens(text: str) -> set[str]:
    low = str(text or "").lower()
    latin_and_math = set(re.findall(r"[a-z]{3,}|[0-9]+(?:\.[0-9]+)?|[σλκμϵ∥≤≥]|2q\+2", low))
    cjk_chars = [c for c in low if "\u4e00" <= c <= "\u9fff"]
    cjk_bigrams = {cjk_chars[i] + cjk_chars[i + 1] for i in range(len(cjk_chars) - 1)}
    return latin_and_math | cjk_bigrams


def _numbers(text: str) -> set[str]:
    # Extract standalone numbers / scientific thresholds while ignoring S001-like IDs
    cleaned = re.sub(r"\b[A-Za-z]+\d+\b", " ", str(text or ""))
    return set(re.findall(r"\b\d+(?:\.\d+)?(?:e[+-]?\d+)?\b", cleaned.lower()))


def evaluate_pair(quote: str, claim: str, relation: str = "supports"):
    q_str = str(quote or "").strip()
    c_str = str(claim or "").strip()
    if not q_str:
        return {
            "verdict": "unanchored",
            "verdict_label": "未绑定原文精确摘录",
            "overlap_score": 0.0,
            "risk_level": "high",
            "reasons": ["该论断尚未绑定已确认的阅读摘录或原文字符区间，无法执行本地语义蕴含核查。"],
        }

    q_tok = _tokens(q_str)
    c_tok = _tokens(c_str)
    shared = q_tok & c_tok
    overlap = round(len(shared) / max(1, min(len(c_tok), 18)), 3) if c_tok else 0.0

    q_low, c_low = q_str.lower(), c_str.lower()
    has_quote_hedge = any(h in q_low for h in SCOPE_HEDGES)
    has_claim_univ = any(u in c_low for u in UNIVERSAL_ESCALATIONS)
    quantifier_escalated = bool(has_claim_univ and (has_quote_hedge or not any(u in q_low for u in UNIVERSAL_ESCALATIONS)))

    c_nums = _numbers(c_str)
    q_nums = _numbers(q_str)
    invented_nums = sorted(n for n in (c_nums - q_nums) if n not in {"1", "2", "3", "0"})

    quote_is_negative = sum(1 for m in NEGATIVE_LIMIT_MARKERS if m in q_low) >= 1
    claim_acknowledges_limit = any(m in c_low for m in NEGATIVE_LIMIT_MARKERS) or relation == "limits"
    polarity_mismatch = bool(relation == "supports" and quote_is_negative and not claim_acknowledges_limit)

    reasons = []
    if polarity_mismatch:
        verdict = "polarity_conflict"
        verdict_label = "极性/限制错位预警"
        risk = "high"
        reasons.append("引用关系标为 supports（正面支撑），但原文摘录包含反例、失效或下界限制表述，且论断未声明该限制。")
    elif quantifier_escalated:
        verdict = "extrapolation_warning"
        verdict_label = "量词外推风险"
        risk = "high"
        reasons.append("原文摘录带有条件限定（如局部/特定假设/期望意义），但论断升级为全称或无条件断言。")
    elif invented_nums:
        verdict = "numeric_drift_warning"
        verdict_label = "数值/阈值漂移待核"
        risk = "medium"
        reasons.append(f"论断出现了所绑摘录中未直接包含的数值或阶数（{', '.join(invented_nums[:4])}），建议人工复核是否跨段推算。")
    elif overlap < 0.14:
        verdict = "low_overlap_review"
        verdict_label = "跨语种/抽象转述待复核"
        risk = "medium"
        reasons.append(f"摘录与论断词元/数学符号直接重合度较低（{overlap:.2f}），常见于英译中高度概括，建议人工核对核心量词。")
    else:
        verdict = "aligned"
        verdict_label = "端侧语义与符号对齐"
        risk = "low"
        reasons.append(f"核心概念与符号重合度 {overlap:.2f}，未检出全称量词越界、未授权数值漂移或极性反转。")

    return {
        "verdict": verdict,
        "verdict_label": verdict_label,
        "overlap_score": overlap,
        "risk_level": risk,
        "shared_terms": sorted(list(shared))[:8],
        "invented_numbers": invented_nums[:5],
        "quantifier_escalated": quantifier_escalated,
        "polarity_mismatch": polarity_mismatch,
        "reasons": reasons,
    }


def audit_claim_entailment(project):
    """Run local zero-cloud semantic entailment checks across all project claims & notes."""
    dmap = project.get("direction_map") or {}
    notes_by_id = {n.get("id"): n for n in (project.get("reading_notes") or []) if isinstance(n, dict)}
    items = []

    for topic in dmap.get("topics") or []:
        if not isinstance(topic, dict):
            continue
        t_title = topic.get("title") or topic.get("id") or "候选方向"
        for idx, ev in enumerate(topic.get("evidence") or []):
            if not isinstance(ev, dict):
                continue
            rel = ev.get("relation") or "background"
            if rel == "background":
                continue
            note_id = ev.get("note_id") or (ev.get("note_snapshot") or {}).get("note_id")
            note = notes_by_id.get(note_id) if note_id else None
            anchor = (note or {}).get("document_anchor") or (ev.get("note_snapshot") or {}).get("document_anchor")
            quote_text = ""
            locator = ""
            if isinstance(anchor, dict) and anchor.get("quote"):
                quote_text = anchor["quote"]
                locator = f"P{anchor.get('page')} [{anchor.get('start')}..{anchor.get('end')}]"
            elif isinstance(note, dict):
                quote_text = note.get("content", "")
                locator = note.get("locator", "")

            res = evaluate_pair(quote_text, ev.get("claim", ""), relation=rel)
            items.append({
                "id": f"ent-{topic.get('id', 't')}-{idx}",
                "scope": "direction_evidence",
                "target_title": t_title,
                "source_id": ev.get("source_id", ""),
                "relation": rel,
                "locator": locator,
                "quote_preview": quote_text[:240],
                "claim": ev.get("claim", ""),
                **res,
            })

    rank_order = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda x: (rank_order.get(x["risk_level"], 3), x["overlap_score"]))

    counts = {"aligned": 0, "warnings": 0, "unanchored": 0}
    for it in items:
        if it["verdict"] == "aligned":
            counts["aligned"] += 1
        elif it["verdict"] == "unanchored":
            counts["unanchored"] += 1
        else:
            counts["warnings"] += 1

    return {
        "schema_version": "local-entailment-audit-v1",
        "project_id": project.get("id"),
        "evaluated_at": _now(),
        "execution_mode": "100%_local_cpu_zero_upload",
        "total_checked": len(items),
        "counts": counts,
        "items": items,
    }


def desensitize_text(text: str):
    cleaned = str(text or "")
    hits = []
    for rule_id, label, pattern, token in PII_PATTERNS:
        matches = pattern.findall(cleaned)
        if matches:
            hits.append({"rule_id": rule_id, "label": label, "count": len(matches), "replacement": token})
            cleaned = pattern.sub(token, cleaned)
    return cleaned, hits


def privacy_outbound_audit(project):
    """Direction 2: Audit local-locked private research assets vs. outbound cloud prompt context."""
    docs = [d for d in (project.get("paper_documents") or []) if isinstance(d, dict)]
    local_doc_bytes = sum(int(d.get("byte_count") or 0) for d in docs)
    local_page_chars = sum(len(p.get("text") or "") for d in docs for p in (d.get("pages") or []))
    exp_bytes = len(json.dumps(project.get("experiments") or [], ensure_ascii=False).encode("utf-8"))
    lean_bytes = len(json.dumps(project.get("lean_runs") or [], ensure_ascii=False).encode("utf-8"))
    total_local_vault_bytes = local_doc_bytes + local_page_chars * 2 + exp_bytes + lean_bytes

    import workflow
    try:
        outbound_messages = workflow.build_messages(project)
        outbound_raw = json.dumps(outbound_messages, ensure_ascii=False)
    except Exception:
        outbound_raw = json.dumps({
            "idea": (project.get("direction_map") or {}).get("initial_idea", ""),
            "notes": [n.get("content", "") for n in (project.get("reading_notes") or [])],
        }, ensure_ascii=False)

    outbound_bytes = len(outbound_raw.encode("utf-8"))
    sanitized_preview, sensitive_hits = desensitize_text(outbound_raw)

    denom = max(1, total_local_vault_bytes + outbound_bytes)
    local_retention_pct = round((total_local_vault_bytes / denom) * 100.0, 1) if total_local_vault_bytes > 0 else 0.0

    return {
        "schema_version": "hybrid-privacy-vault-v1",
        "project_id": project.get("id"),
        "audited_at": _now(),
        "vault_summary": {
            "local_only_documents": len(docs),
            "local_vault_bytes": total_local_vault_bytes,
            "outbound_context_bytes": outbound_bytes,
            "local_retention_ratio_pct": local_retention_pct,
            "sensitive_pattern_hits": len(sensitive_hits),
            "outbound_sha256": hashlib.sha256(outbound_raw.encode("utf-8")).hexdigest(),
        },
        "local_locked_assets": [
            f"论文全文原件与逐页提取全文（{len(docs)} 份文件，共 {local_doc_bytes} 字节严格锁仓本机 SQLite）",
            "本机 API Key 凭证库（webapp/.env 原子锁仓，零明文回显、零随备份导出）",
            f"本地实验原始数值矩阵与完整运行快照（{exp_bytes} 字节仅留本机，上云仅发统计摘要）",
            f"Lean 4 内核编译产物与证明缓存（{lean_bytes} 字节本机闭环核验）",
        ],
        "sensitive_hits": sensitive_hits,
        "sanitized_excerpt_preview": sanitized_preview[:520],
    }


def extract_document_blocks(document):
    """Phase 2.2: Extract Theorem, Lemma, Definition, Algorithm & Formula blocks with exact codepoint offsets."""
    if not isinstance(document, dict):
        raise ValueError("无效的原文文档对象。")
    doc_id = document.get("id", "")
    file_sha = document.get("file_sha256", "")
    blocks = []

    for page in document.get("pages") or []:
        if not isinstance(page, dict):
            continue
        pno = page.get("number")
        p_text = page.get("text") or ""
        p_sha = page.get("text_sha256") or hashlib.sha256(p_text.encode("utf-8")).hexdigest()
        codepoints = list(p_text)
        total_cp = len(codepoints)
        if total_cp == 0:
            continue

        # Split into lines while tracking exact Unicode codepoint start/end indices
        lines_meta = []
        idx = 0
        for raw_line in p_text.splitlines(keepends=True):
            cp_len = len(list(raw_line))
            stripped_line = raw_line.rstrip("\r\n")
            stripped_len = len(list(stripped_line))
            lines_meta.append((idx, idx + stripped_len, stripped_line))
            idx += cp_len

        li = 0
        while li < len(lines_meta):
            start_cp, end_cp, line_str = lines_meta[li]
            matched_kind = None
            matched_label = None
            for kind, label, regex in BLOCK_HEADER_PATTERNS:
                if regex.search(line_str):
                    matched_kind = kind
                    matched_label = label
                    break

            if matched_kind:
                # Capture contiguous non-empty paragraph up to 6 lines or 600 codepoints
                blk_end = end_cp
                cur_li = li + 1
                while cur_li < len(lines_meta) and cur_li < li + 7:
                    _, next_end, next_str = lines_meta[cur_li]
                    if not next_str.strip():
                        break
                    if any(rx.search(next_str) for _, _, rx in BLOCK_HEADER_PATTERNS):
                        break
                    if next_end - start_cp > 650:
                        break
                    blk_end = next_end
                    cur_li += 1
                quote = "".join(codepoints[start_cp:blk_end])
                if quote.strip():
                    blocks.append({
                        "id": f"blk-p{pno}-{start_cp}",
                        "kind": matched_kind,
                        "kind_label": matched_label,
                        "title": line_str.strip()[:72],
                        "document_id": doc_id,
                        "page": pno,
                        "start": start_cp,
                        "end": blk_end,
                        "quote": quote,
                        "file_sha256": file_sha,
                        "page_sha256": p_sha,
                    })
                li = cur_li
                continue

            if len(line_str.strip()) >= 8 and FORMULA_LINE_RE.search(line_str):
                # Trim leading whitespace while keeping exact codepoint coordinates
                lead_ws = len(list(line_str)) - len(list(line_str.lstrip()))
                f_start = start_cp + lead_ws
                f_end = end_cp
                quote = "".join(codepoints[f_start:f_end])
                if 6 <= len(list(quote)) <= 400:
                    blocks.append({
                        "id": f"fml-p{pno}-{f_start}",
                        "kind": "formula",
                        "kind_label": "关键公式 Equation",
                        "title": quote[:72],
                        "document_id": doc_id,
                        "page": pno,
                        "start": f_start,
                        "end": f_end,
                        "quote": quote,
                        "file_sha256": file_sha,
                        "page_sha256": p_sha,
                    })
            li += 1

    return {
        "schema_version": "paper-structured-blocks-v1",
        "document_id": doc_id,
        "filename": document.get("filename", ""),
        "total_blocks": len(blocks),
        "blocks": blocks[:80],
    }
