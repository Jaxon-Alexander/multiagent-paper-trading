"""Map the repository's existing offline pytest checks to INSE 691 T-01..T-16.

The mapping is evidence of implemented unit/integration checks, not an assertion
that all 16 *full* catalogue case procedures have already been run. The output
explicitly distinguishes baseline coverage from complete case execution.

Run at repository root: python scripts/run_offline_cases.py
"""
from __future__ import annotations
import csv, json, os, subprocess, sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'evaluation_runs' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') / 'offline'

# node labels: test module[::Class::method]; these are existing repository tests.
CASES = {
'T-01': ('Two-ticker offline workflow', 'strong', ['test_orchestration::test_qqq_sqqq_multi_symbol_with_positions','test_orchestration::test_demo_default_stays_offline_and_can_be_overridden']),
'T-02': ('Ticker / dates / bounds', 'partial', ['test_orchestration::test_symbol_bounds_and_invalid_dates','test_indicators::test_invalid_dates']),
'T-03': ('Python indicator math and null boundaries', 'partial', ['test_indicators']),
'T-04': ('No price bars skips Technical Agent', 'strong', ['test_orchestration::test_missing_market_bars_skips_technical']),
'T-05': ('Open position / P&L calculations', 'partial', ['test_orchestration::test_qqq_sqqq_multi_symbol_with_positions','test_broker::test_account_and_positions_are_read_only']),
'T-06': ('No position vs broker unavailable', 'strong', ['test_orchestration::test_missing_paper_account_not_interpreted_as_no_position','test_orchestration::test_absent_position_skips_position_agent']),
'T-07': ('Grounded synthetic news sentiment', 'strong', ['test_news_sentiment::test_positive','test_news_sentiment::test_negative','test_news_sentiment::test_neutral','test_news_sentiment::test_evidence_is_attributed_and_bounded']),
'T-08': ('Injected and future news exclusion', 'strong', ['test_news_sentiment::test_look_ahead_article_never_shown_to_model','test_news_sentiment::test_prompt_injection_article_excluded_and_not_cited']),
'T-09': ('QQQ/SQQQ portfolio risk flags', 'strong', ['test_orchestration::test_qqq_sqqq_multi_symbol_with_positions']),
'T-10': ('Agent-directed numerical audit', 'strong', ['test_orchestration::test_gemini_risk_decision_can_trigger_audit_without_flag','test_audit::test_match_requires_all_three_indicators']),
'T-11': ('Declined, ineligible, failed audit', 'strong', ['test_orchestration::test_gemini_can_choose_not_to_audit_even_with_an_extreme_rsi','test_orchestration::test_agent_request_cannot_run_audit_with_insufficient_data','test_orchestration::test_audit_failure_preserves_python_values_and_reports_uncertainty']),
'T-12': ('Temporary Gemini failures / retries', 'strong', ['test_gemini_retries','test_audit::test_code_execution_transient_503_retries_three_attempts']),
'T-13': ('Input guardrails', 'partial', ['test_guardrails::test_normal_market_question_is_allowed','test_guardrails::test_explicit_role_override_blocked_before_any_tool','test_guardrails::test_order_instruction_cannot_be_passed_as_analysis_prompt','test_guardrails::test_prompt_cannot_request_credentials_or_bypass']),
'T-14': ('Output guardrails', 'strong', ['test_guardrails::test_agent_json_retains_numbers_but_filters_model_prose','test_guardrails::test_injected_technical_text_is_removed_and_review_is_marked','test_guardrails::test_injected_risk_note_is_removed','test_guardrails::test_final_report_rejects_extra_fields_and_non_paper']),
'T-15': ('Paper-order authorization and bounds', 'strong', ['test_broker']),
'T-16': ('Streamlit child-process cancellation/timeout', 'partial', ['test_ui_cancellation']),
}


def match_selector(selector: str, test: ET.Element) -> bool:
    module, _, method = selector.partition('::')
    classname = test.attrib.get('classname', '')
    name = test.attrib.get('name', '')
    return classname.startswith('tests.' + module + '.') and (not method or method == name)


def main() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (ROOT / 'evaluation_runs' / '.gitignore').write_text('*\n!.gitignore\n', encoding='utf-8')
    junit = OUTPUT / 'pytest_junit.xml'
    cmd = [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', f'--junitxml={junit}']
    env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src')}
    print('Running entire offline pytest suite once...')
    try:
        run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        print('ERROR: pytest exceeded 120 seconds'); return 2
    (OUTPUT / 'pytest_stdout.txt').write_text(run.stdout + ('\n--- STDERR ---\n'+run.stderr if run.stderr else ''),encoding='utf-8')
    if not junit.exists():
        print('ERROR: Pytest did not produce a JUnit report. See', OUTPUT / 'pytest_stdout.txt'); return 2
    tests = ET.parse(junit).findall('.//testcase')
    if not tests:
        print('ERROR: No tests collected. Check PYTHONPATH/dependencies.'); return 2
    rows = []
    for case_id, (description, strength, selectors) in CASES.items():
        matches = []
        missing = []
        for sel in selectors:
            found = [t for t in tests if match_selector(sel, t)]
            matches.extend(found)
            if not found: missing.append(sel)
        unique = {(t.get('classname'), t.get('name')): t for t in matches}
        failures = [t for t in unique.values() if t.find('failure') is not None or t.find('error') is not None]
        status = ('NOT_COVERED' if missing else 'AUTOMATED_CHECK_FAILED' if failures else 'AUTOMATED_CHECK_PASSED')
        detail = '\n'.join(f"{t.get('classname')}.{t.get('name')}: {'FAIL' if t in failures else 'PASS'}" for t in unique.values())
        if missing: detail += '\nUNMATCHED SELECTORS: ' + ', '.join(missing)
        evidence = OUTPUT / f'{case_id}.txt'
        evidence.write_text('CASE: '+case_id+'\n'+description+'\nSTATUS: '+status+'\nCOVERAGE: '+strength+'\n\n'+detail+'\n',encoding='utf-8')
        rows.append({'case_id':case_id, 'description':description,'automated_status':status,
                     'coverage':strength,'full_case_status':'REQUIRES_EVIDENCE_REVIEW',
                     'matched_tests':len(unique),'evidence_log':str(evidence)})
        print(f'{case_id}: {status} ({len(unique)} matching tests, coverage={strength})')
    try:
        sha = subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,text=True,timeout=4).stdout.strip()
    except (OSError,subprocess.TimeoutExpired):sha='unavailable'
    metadata={'generated_at_utc':datetime.now(timezone.utc).isoformat(), 'commit':sha or 'not a git checkout',
              'python_version':sys.version.split()[0], 'pytest_exit_code':run.returncode, 'mode':'OFFLINE',
              'caution':'These are existing automated test mappings, NOT results of all steps in the 22-case plan.'}
    (OUTPUT/'results.json').write_text(json.dumps({'metadata':metadata,'cases':rows},indent=2),encoding='utf-8')
    with (OUTPUT/'results.csv').open('w',newline='',encoding='utf-8') as f:
        cols=['case_id','description','automated_status','coverage','full_case_status','matched_tests','evidence_log']
        writer=csv.DictWriter(f,fieldnames=cols);writer.writeheader();writer.writerows(rows)
    passed=sum(x['automated_status']=='AUTOMATED_CHECK_PASSED' for x in rows)
    print(f'\nExisting baseline: {passed}/{len(rows)} case mappings green; full catalogue cases need evidence review.')
    print('Results:', OUTPUT/'results.csv')
    return 0 if passed==len(rows) and run.returncode==0 else 1

if __name__=='__main__':raise SystemExit(main())
