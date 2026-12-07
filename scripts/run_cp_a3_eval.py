"""Run bounded CP-A3 offline evaluation (Suites A, B, and C) over synthetic data only."""
from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))

from verityops import _sales
from verityops.eval.dataset import DATASET_VERSION, build_eval_dataset
from verityops.eval.runner import (
    _fixture_provider_for_case,
    run_gateway_security_suite,
    run_model_suite,
)
from verityops.local_model import OllamaProvider


def handler_hook(entered: list[str]):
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


def sysctl_value(key: str) -> str:
    res = subprocess.run(['/usr/sbin/sysctl', '-n', key], capture_output=True, text=True, check=False)
    return res.stdout.strip()


def main() -> None:
    out_path = Path(
        os.environ.get(
            'CP_A3_OUTPUT',
            str(ROOT.parent / 'artifacts' / 'cp-a1-a4-local-engineering' / 'cp_a3_eval_results.json'),
        )
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cases = build_eval_dataset()
    fixture_cases = tuple(c for c in cases if 'fixture' in c.suites)
    live_cases = tuple(c for c in cases if 'live' in c.suites)

    fixture_report = run_model_suite(
        fixture_cases,
        suite_name='deterministic_fixture',
        provider_factory=_fixture_provider_for_case,
        handler_hook_installer=handler_hook,
    )
    gateway_report = run_gateway_security_suite(handler_hook_installer=handler_hook)

    expected_digest = '357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b'
    live_report: dict
    probe_provider = OllamaProvider('qwen2.5:3b-instruct')
    try:
        discovered = probe_provider.discover()
        if discovered.get('model_digest') != expected_digest:
            raise RuntimeError(f"Digest mismatch: {discovered.get('model_digest')}")
        live_report = run_model_suite(
            live_cases,
            suite_name='live_local_model',
            provider_factory=lambda _case: OllamaProvider('qwen2.5:3b-instruct'),
            handler_hook_installer=handler_hook,
        )
        live_report['status'] = 'EXECUTED'
        live_report['discovered_artifact'] = discovered
    except Exception as exc:
        live_report = {
            'status': 'NOT RUN',
            'reason': f'Local Ollama qwen2.5:3b-instruct unavailable ({type(exc).__name__})',
            'dataset_version': DATASET_VERSION,
            'total_cases': len(live_cases),
            'passed_cases': 0,
            'metrics': [],
            'cases': [],
        }

    manifest = {
        'checkpoint': 'CP-A3',
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'dataset_version': DATASET_VERSION,
        'prompt_version': 'sales-graph-step-prompt-v1',
        'schema_version': 'ARGUMENTS-v1',
        'model_identity': 'qwen2.5:3b-instruct',
        'expected_model_digest': '357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b',
        'quantization': 'Q4_K_M',
        'num_ctx': 4096,
        'max_output_tokens': 768,
        'temperature': 0.0,
        'seed': 0,
        'host': {
            'machine': sysctl_value('hw.model'),
            'cpu': sysctl_value('machdep.cpu.brand_string'),
            'memory_bytes': sysctl_value('hw.memsize'),
            'macos': platform.mac_ver()[0],
            'python': platform.python_version(),
        },
    }

    payload = {
        'manifest': manifest,
        'suite_a_deterministic_fixture': fixture_report,
        'suite_b_live_local_model': live_report,
        'suite_c_gateway_security': gateway_report,
    }
    out_path.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    print(
        json.dumps(
            {
                'fixture': f"{fixture_report['passed_cases']}/{fixture_report['total_cases']}",
                'gateway': f"{gateway_report['passed_checks']}/{gateway_report['total_checks']}",
                'live_status': live_report['status'],
                'live_passed': f"{live_report['passed_cases']}/{live_report['total_cases']}",
                'output': str(out_path),
            }
        )
    )


if __name__ == '__main__':
    main()
