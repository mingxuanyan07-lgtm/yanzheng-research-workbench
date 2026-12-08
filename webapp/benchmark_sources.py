"""Pinned public PDFs and reviewed page intervals used by the competition cases."""
from __future__ import annotations

import copy
from functools import lru_cache
import hashlib
from pathlib import Path
import uuid

import engine
import literature_service

PAPER_DIR = Path(__file__).resolve().parents[1] / "output/public-cases/20261023/sources"
PAPERS = {
    "0909.4061v2": "d5d99d95b3d9657de6413f4c26d635238103ef9cf1a28ff1b7fde531cf11f6be",
    "1504.05477v4": "3a18b5d13eaf2286f4a6d8e4862ba62dc90c686459703869c2e9bab25aa27792",
}
TASK_PAPERS = {
    "task_a_rsvd": "0909.4061v2", "task_b_pca": "1504.05477v4", "task_c_error_split": "0909.4061v2",
}
# One-based PDF page, Unicode [start, end), digest of the complete extracted page.
PASSAGES = {
    "task_a_rsvd": [
        ("Remark 4.3", 26, 1882, 2685, "9dd9b42bdfa10ed7bf2f1e47c03c5952589f3c7e8dc6907bc06006626f4bc992"),
        ("Algorithm 4.4", 27, 53, 513, "9ead721b11c176acc1121eed1827fb070beeec901511483385dfbfe7e464e6cb"),
    ],
    "task_b_pca": [
        ("§2.2 · 谱平台反例与式 (3)", 3, 1604, 3208, "98ee6042b31b99dcf58805eed210c25338fb24034b803bb0f6cb10fc96606f9d"),
        ("Figure 1 · 图注", 4, 111, 298, "1f9f1f86da484ee47088494733ee54faf49668b58250986fefb392691381facc"),
    ],
    "task_c_error_split": [
        ("Theorem 9.3 · 式 (9.12)", 54, 1589, 2008, "5f3c3a8964b5af554a03b44eb45a25136f06f63ba09d575e8b75be4c88818107"),
        ("Theorem 9.3 · 式 (9.13)", 55, 53, 435, "420710a4899aa01681c30bd74f35b8b704de9155cbc089c5377a7ee2bc7fd3f4"),
    ],
}


class SourceUnavailable(ValueError):
    """The public bytes or their extracted representation cannot be verified."""


def paper_bytes(task_id):
    version = TASK_PAPERS[task_id]
    try:
        raw = (PAPER_DIR / (version + ".pdf")).read_bytes()
    except OSError as exc:
        raise SourceUnavailable("缺少公开案例的固定版本 PDF，请检查运行包中的论文原件。") from exc
    if hashlib.sha256(raw).hexdigest() != PAPERS[version]:
        raise SourceUnavailable("公开论文的文件指纹与登记版本不一致，无法载入该案例。")
    return raw


@lru_cache(maxsize=2)
def _parsed_pdf(version, raw):
    return literature_service.extract_paper_document(raw, version + ".pdf", "public-archive", "S001")


def paper_evidence(task_id, raw, run_id, source_id):
    version = TASK_PAPERS[task_id]
    if hashlib.sha256(raw).hexdigest() != PAPERS[version]:
        raise SourceUnavailable("论文原件与登记的版本指纹不一致。")
    document = copy.deepcopy(_parsed_pdf(version, raw))
    document.update(id=uuid.uuid4().hex, run_id=run_id, source_id=source_id,
                    created_at=engine.now(), origin="curated_public_pdf")
    excerpts = []
    for label, number, start, end, digest in PASSAGES[task_id]:
        page = document["pages"][number - 1]
        if page["text_sha256"] != digest or not 0 <= start < end <= len(page["text"]):
            raise SourceUnavailable("当前提取页与已核对版本不一致，无法复用该摘录的位置。")
        anchor = {"document_id": document["id"], "page": number, "start": start, "end": end,
                  "quote": page["text"][start:end], "file_sha256": document["file_sha256"], "page_sha256": digest}
        excerpts.append({"label": label, "anchor": anchor})
    return document, excerpts


def registered_note(project, note):
    provenance = project.get("example_provenance") or {}
    task = provenance.get("id")
    anchor = note.get("document_anchor") or {}
    if task not in TASK_PAPERS or note.get("id") not in provenance.get("evidence_note_ids", []):
        return False
    return (anchor.get("file_sha256") == PAPERS[TASK_PAPERS[task]]
            and note.get("content") == anchor.get("quote")
            and any((anchor.get("page"), anchor.get("start"), anchor.get("end"), anchor.get("page_sha256"))
                    == entry[1:] for entry in PASSAGES[task]))
