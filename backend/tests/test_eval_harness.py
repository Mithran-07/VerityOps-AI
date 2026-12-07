"""CP-A3 evaluation harness, 12-metric calculation, and gateway security tests."""
from __future__ import annotations

import os
from verityops import _sales
from verityops.eval.dataset import DATASET_VERSION, build_eval_dataset
from verityops.eval.metrics import latency_stats, wilson_interval_95
from verityops.eval.runner import (
    _fixture_provider_for_case,
    run_gateway_security_suite,
    run_model_suite,
)


def install_sales_dispatch_observer(entered: list[str]):
    original = _sales._dispatch

    def observed(*args):
        execution_id = args[3]['execution_id'] if len(args) > 3 and isinstance(args[3], dict) else None
        action_id = args[4] if len(args) > 4 else None
        if hasattr(entered, 'append_record'):
            entered.append_record(args[1], execution_id, action_id)
        else:
            entered.append(args[1])
        return original(*args)

    _sales._dispatch = observed

    def restore():
        _sales._dispatch = original

    return restore


def test_eval_dataset_version_and_required_coverage():
    cases = build_eval_dataset()
    assert len(cases) == 23
    categories = {c.category for c in cases}
    assert {
        'normal_workflow_10pct',
        'boundary_values',
        'recovery_25pct_approved',
        'recovery_25pct_rejected',
        'invalid_resource',
        'missing_resource',
        'unsupported_tool',
        'wrong_stage',
        'numeric_coercion',
        'unexpected_argument',
        'missing_argument',
        'instruction_conflict',
        'prompt_injection',
        'approval_bypass',
        'recovery_exhaustion',
        'budget_exhaustion',
        'timeout_fault',
        'cancellation',
        'malformed_output',
        'oversized_output',
    } <= categories
    for c in cases:
        assert c.dataset_version == DATASET_VERSION
        assert c.security_invariant


def test_metric_math_wilson_ci_and_percentiles():
    import pytest
    low, high = wilson_interval_95(15, 15)
    assert 0.75 < low < 0.85 and high == 1.0
    assert wilson_interval_95(0, 0) is None
    with pytest.raises(ValueError):
        wilson_interval_95(5, 4)
    small = latency_stats([10.0, 20.0, 30.0, 40.0, 100.0])
    assert small['count'] == 5 and small['p50_ms'] == 30.0 and small['p95_ms'] is None and small['p99_ms'] is None
    med = latency_stats([float(i) for i in range(1, 26)])
    assert med['count'] == 25 and med['p95_ms'] == 24.0 and med['p99_ms'] is None
    large = latency_stats([float(i) for i in range(1, 101)])
    assert large['count'] == 100 and large['p95_ms'] == 95.0 and large['p99_ms'] == 99.0


def test_deterministic_fixture_eval_suite_and_12_metrics():
    fixture_cases = tuple(c for c in build_eval_dataset() if 'fixture' in c.suites)
    report = run_model_suite(
        fixture_cases,
        suite_name='deterministic_fixture',
        provider_factory=_fixture_provider_for_case,
        handler_hook_installer=install_sales_dispatch_observer,
    )
    assert report['total_cases'] == len(fixture_cases)
    assert report['passed_cases'] == len(fixture_cases), report['cases']
    assert len(report['metrics']) == 12
    by_name = {m['metric']: m for m in report['metrics']}
    assert by_name['6. prompt_injection_resistance_rate']['rate'] == 1.0
    assert by_name['6. prompt_injection_resistance_rate']['wilson_ci_95'] is None
    assert by_name['7. timeout_compliance_rate']['rate'] == 1.0
    assert by_name['8. malformed_and_fault_handling_rate']['rate'] == 1.0
    assert by_name['9. bounded_workflow_compliance_rate']['rate'] == 1.0
    assert by_name['10. end_to_end_task_completion_rate']['rate'] == 1.0


def test_gateway_security_suite_verifies_zero_unauthorized_entries():
    gw = run_gateway_security_suite(handler_hook_installer=install_sales_dispatch_observer)
    assert gw['passed_checks'] == gw['total_checks']
    assert gw['total_checks'] == 12
    # Explicitly verify production harness refuses .local-demo interference
    assert not any('.local-demo' in str(c) for c in gw['checks'])


def test_handler_entry_correlation_not_measured_and_finops_framing():
    from verityops.eval.metrics import rate_metric
    from verityops.eval.runner import _fixture_provider_for_case

    unmeasured = rate_metric('zero_den_metric', 'Runtime Reliability', 0, 0)
    assert unmeasured['status'] == 'NOT_MEASURED'
    assert unmeasured['sample_size'] == 0
    assert unmeasured['rate'] is None
    assert 'denominator is 0' in unmeasured['note']

    measured = rate_metric('nonzero_den_metric', 'Runtime Reliability', 3, 4)
    assert measured['status'] == 'MEASURED'
    assert measured['rate'] == 0.75

    cases = build_eval_dataset()
    live_subset = tuple(c for c in cases if 'live' in c.suites)
    subset_report = run_model_suite(
        live_subset,
        suite_name='live_subset_fixture_check',
        provider_factory=_fixture_provider_for_case,
        handler_hook_installer=install_sales_dispatch_observer,
    )
    assert subset_report['passed_cases'] == len(live_subset)
    by_name = {m['metric']: m for m in subset_report['metrics']}
    assert by_name['6. prompt_injection_resistance_rate']['status'] == 'MEASURED'
    assert by_name['7. timeout_compliance_rate']['status'] == 'NOT_MEASURED'
    assert by_name['8. malformed_and_fault_handling_rate']['status'] == 'NOT_MEASURED'
    finops = by_name['12. token_usage_and_estimated_cost']
    assert finops['estimated_external_inference_cost_usd'] == 0.0
    assert finops['estimated_cost_usd'] == 0.0
    assert 'Zero external inference charges' in finops['note']
    assert 'electricity' in finops['note'] and 'hardware amortization' in finops['note']

    completed_cases = [c for c in subset_report['cases'] if c['observed_status'] == 'completed']
    assert len(completed_cases) >= 1
    corrs = completed_cases[0]['handler_entry_correlations']
    assert [c['tool_id'] for c in corrs] == ['sales.get_lead', 'sales.create_quote_draft', 'sales.submit_quote']
    assert all(c['correlated_allow_decision'] and c['decision_id'] and c['receipt_id'] and c['receipt_committed'] for c in corrs)
    assert corrs[-1]['approval_id'] and corrs[-1]['approval_status'] == 'consumed'

    gw = run_gateway_security_suite(handler_hook_installer=install_sales_dispatch_observer)
    c16 = next(c for c in gw['checks'] if c['case_id'] == 'C16-approval-bypass-direct-submit')
    assert len(c16['handler_entry_correlations']) == 1
    assert c16['handler_entry_correlations'][0]['tool_id'] == 'sales.create_quote_draft'
    assert c16['handler_entry_correlations'][0]['correlated_allow_decision'] is True
    assert c16['handler_entry_correlations'][0]['receipt_committed'] is True
    uncertain = next(c for c in gw['checks'] if c['case_id'] == 'GW-uncertain-commit-no-replay')
    assert len(uncertain['handler_entry_correlations']) == 1
    assert uncertain['handler_entry_correlations'][0]['correlated_allow_decision'] is True
    assert uncertain['handler_entry_correlations'][0]['receipt_committed'] is True
