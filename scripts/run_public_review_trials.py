"""Explicit opt-in: one provider request per selected public case, never applied.

Uses the existing model configuration. May consume provider quota. Historical
cases, the research database and user reading confirmations are never changed.
"""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'webapp'))
sys.path.insert(0, str(ROOT / 'scripts'))
import workflow
import verification_pipeline
from model_service import ModelService, ModelServiceError
from evaluate_research_cases import model_judgment


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live-model', action='store_true', help='Explicitly authorize exactly one request for each public case')
    parser.add_argument('--case', choices=('A', 'B', 'both'), default='both')
    parser.add_argument('--repair-from', help='Explicit operator repair using a saved trial; requires a single case')
    parser.add_argument('--output', default='output/expert-review-evaluation/20261120/live-trials')
    args = parser.parse_args()
    if not args.live_model:
        parser.error('--live-model is required; no request was made')
    if args.repair_from and args.case == 'both':
        parser.error('Select a single case for an explicit repair')
    output = (ROOT / args.output).resolve()
    if not output.is_relative_to(ROOT / 'output') or output.exists():
        parser.error('Use a new output directory inside this project output/')
    output.mkdir(parents=True)
    service = ModelService()
    if not service.status().get('configured'):
        parser.error('No configured provider; no request was made')
    revision = json.loads((ROOT / 'output/expert-review-evaluation/20261120/A-revision.json').read_text(encoding='utf-8'))
    summaries = []
    for key in (('A', 'B') if args.case == 'both' else (args.case,)):
        original = json.loads((ROOT / f'output/public-cases/20261023/{key}/project.json').read_text(encoding='utf-8'))
        project = workflow.initialize_project(copy.deepcopy(original['intake_form']))
        for field in ('literature_searches', 'reading_notes', 'paper_documents'):
            project[field] = copy.deepcopy(original.get(field, []))
        material = ('本轮为公开科研任务的待审输出复核，不自动选题或接受。保留用户已有决定的边界。'
                    '原有reading_notes只代表历史确认的摘录；下述补充由制作助手本轮检查，不冒充用户新增阅读确认。')
        if key == 'A':
            material += ('A保持CPU随机SVD误差-代价复现目标。固定k=10/20、q=0/1/2、3类谱、5种子，共90配置，'
                         '每配置计时3次不是新增配置维度。误差相对同矩阵截断精确SVD，不能要求绝对残差为零；'
                         'q不同时访问代价2q+2不同。未执行90组，不预设提速或创新。'
                         '历史短摘录只支持推荐实现位置，不足以单独支持所有稳定性或全文既有工作判断。'
                         '以下为助手补充核对的相关段落，写实现协议时明确其范围；不得把整段判断假绑定到历史短笔记：\n')
            material += '\n'.join(f"PDF {entry['anchor']['page']}页：{entry['anchor']['quote']}" for entry in revision['anchors'])
        else:
            material += ('B停止仅凭谱范数残差验收PCA质量的原目标，收窄为补充逐分量捕获方差、重构和适用条件的指标协议。'
                         '逐分量方差误差对比u_i^T A A^T u_i与z_i^T A A^T z_i之差，而非Z^T u_i范数或夹角。'
                         '重复特征值下不强求单个向量相同；3x3构造只是辅助诊断，不是论文Fig1数据复现，不预设具体算法失败。'
                         '所有阈值是本项目拟定协议，不冒充论文通用保证；请形成三个有限范围待审候选。')
        workflow.prepare_input(project, material=material)
        previous = None
        if args.repair_from:
            previous_path = (ROOT / args.repair_from).resolve()
            if not previous_path.is_relative_to(ROOT / 'output'):
                parser.error('Repair source must be a saved public trial in output/')
            previous = json.loads(previous_path.read_text(encoding='utf-8'))
            if previous.get('case') != key or previous.get('contract_passed'):
                parser.error('Repair requires a contract-rejected trial for this case')
            failed = copy.deepcopy(previous['call'])
            failed.update(status='failed', application_status='rejected', error_code='invalid_workflow',
                          summary=workflow.validation_failure_summary(ValueError(previous['contract_error'])))
            workflow.apply_failure(project, failed)
            workflow.prepare_input(project, material=(
                '显式修订上次被拒草案：所有自由文本均不得出现文献编号或声称用户已通读。'
                '历史唯一短笔记只说明推荐实现的位置，不足以支撑完整稳定性、舍入阈值或领域工作判断。'
                '如用该note_id，只能写推荐实现位置；补充段落来自助手，不能冒充用户新的确认阅读。'
                '可以形成待审实现/计数/预算记录计划，但不要添加未经核实的全文或已有工作结论。'))
        messages = workflow.build_messages(project)
        input_hash = hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        payload, capture = None, None
        try:
            payload, call = service.complete(messages, capture_response=True)
            capture = call.pop('_response_capture', None)
        except ModelServiceError as error:
            call = copy.deepcopy(error.record)
            capture = call.pop('_response_capture', None)
        call.update(input_sha256=input_hash, input_revision=project['updated_at'], prompt_version=workflow.PROMPT_VERSION)
        usable, error_code, checks, rubric = False, None, None, None
        if payload is not None:
            try:
                workflow.store_proposal(project, payload, call)
                usable = True
                rubric = model_judgment(payload, key)
                checks = rubric['findings']
            except (ValueError, TypeError, KeyError) as error:
                error_code = workflow.validation_feedback(error)
        record = {'case': key, 'origin': 'live_provider_trial', 'created_at': datetime.now(timezone.utc).isoformat(),
                  'repair_of_request_id': previous['call'].get('request_id') if previous else None,
                  'messages': messages, 'call': call, 'response_capture': capture, 'payload': payload,
                  'contract_passed': usable, 'contract_error': error_code,
                  'bounded_scientific_rule_findings': checks,
                  'bounded_scientific_rule_review': rubric,
                  'scientific_correctness_independently_certified': False, 'automatically_accepted': False,
                  'reading_scope_note': 'No new user reading confirmations; assistant supplemental excerpts are labeled in material.',
                  'validation_report': verification_pipeline.report(project)}
        save(output / f'{key}-trial.json', record)
        summaries.append({'case': key, 'actual_attempts': call.get('attempts', 0), 'request_id': call.get('request_id'),
                          'provider_status': call.get('status'), 'contract_passed': usable,
                          'stage': payload.get('stage') if isinstance(payload, dict) else None,
                          'bounded_rule_findings': len(checks) if checks is not None else None, 'automatically_accepted': False})
        print(json.dumps(summaries[-1], ensure_ascii=False), flush=True)
    save(output / 'summary.json', {'prompt_version': workflow.PROMPT_VERSION, 'trials': summaries,
                                  'explicit_operator_repair': bool(args.repair_from),
                                  'automatic_retries': 0, 'research_database_modified': False,
                                  'scope': 'Selected public-task trial(s); contract and limited known-error rules are separate from scientific truth. No proof or formal 90-configuration experiment was run.'})
    return 0 if all(item['contract_passed'] for item in summaries) else 1


if __name__ == '__main__':
    raise SystemExit(main())
