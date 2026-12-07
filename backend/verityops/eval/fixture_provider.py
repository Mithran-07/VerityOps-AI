"""Test- and evaluation-only deterministic StructuredInferenceProvider.

This module must NEVER be imported by production API or coordinator wiring,
nor registered in create_production_provider(). All outputs emitted remain strictly
untrusted and flow through SalesGraph._parse and the deterministic Core gateway.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from threading import Event
from typing import Any, Callable

from ..errors import CoreError
from ..providers import (
    ModelCapability,
    StructuredInferenceRequest,
    StructuredInferenceResponse,
)
from ..schemas import canonical

FIXTURE_DIGEST = 'f' * 64


@dataclass(frozen=True, slots=True)
class FixtureOutcome:
    """Declarative response or injected fault for a single provider call."""

    content: str = ''
    tool_calls: tuple = ()
    prompt_tokens: int = 180
    output_tokens: int = 42
    truncated: bool = False
    model_id_override: str | None = None
    digest_override: str | None = None
    error_code: str | None = None
    delay_seconds: float = 0.0
    ignore_cancel: bool = False


class DeterministicFixtureProvider:
    """In-memory deterministic provider strictly for unit tests and CP-A3 harnesses."""

    provider_id = 'deterministic-fixture'

    def __init__(
        self,
        *,
        model_id: str = 'fixture-deterministic-v1',
        digest: str = FIXTURE_DIGEST,
        outcomes: list[FixtureOutcome | Callable[[StructuredInferenceRequest], FixtureOutcome]] | None = None,
        discover_error: str | None = None,
        on_discover: Callable[[], None] | None = None,
    ) -> None:
        self.identifier = model_id
        self.digest: str | None = digest
        self._initial_digest = digest
        self._outcomes = list(outcomes) if outcomes is not None else None
        self._discover_error = discover_error
        self._on_discover = on_discover
        self.requests: list[StructuredInferenceRequest] = []
        self.cancelled_observed = Event()

    def capability(self) -> ModelCapability:
        return ModelCapability(
            provider_id=self.provider_id,
            model_id=self.identifier,
            pinned_version_or_digest=self.digest or self._initial_digest,
            supported_architectures=('fixture',),
            supports_strict_json_schema=True,
            max_context_tokens=4096,
            max_output_tokens=768,
            data_residency='fixture-in-memory',
            network_mode='in_memory',
            zero_data_retention=True,
        )

    def discover(self) -> dict[str, Any]:
        if self._on_discover is not None:
            self._on_discover()
        if self._discover_error:
            raise CoreError(self._discover_error)
        return {
            'model_id': self.identifier,
            'model_digest': self.digest,
            'capabilities': ['completion', 'tools'],
            'size_bytes': 0,
            'details': {'family': 'fixture'},
        }

    def generate_structured_proposal(
        self, request: StructuredInferenceRequest
    ) -> StructuredInferenceResponse:
        if self._discover_error:
            raise CoreError(self._discover_error)
        self.requests.append(request)
        if request.cancel_event is not None and request.cancel_event.is_set():
            self.cancelled_observed.set()
            raise CoreError('RUN_NOT_ACTIVE')
        started = time.monotonic()
        if self._outcomes is not None:
            if not self._outcomes:
                raise CoreError('MODEL_OUTPUT_INVALID')
            item = self._outcomes.pop(0)
            outcome = item(request) if callable(item) else item
        else:
            outcome = self._default_sales_step(request)

        if outcome.delay_seconds > 0:
            deadline = time.monotonic() + min(outcome.delay_seconds, request.timeout_seconds)
            while time.monotonic() < deadline:
                if request.cancel_event is not None and request.cancel_event.is_set() and not outcome.ignore_cancel:
                    self.cancelled_observed.set()
                    raise CoreError('RUN_NOT_ACTIVE')
                time.sleep(0.01)
            if outcome.delay_seconds >= request.timeout_seconds:
                raise CoreError('MODEL_TIMEOUT')

        if request.cancel_event is not None and request.cancel_event.is_set() and not outcome.ignore_cancel:
            self.cancelled_observed.set()
            raise CoreError('RUN_NOT_ACTIVE')
        if outcome.error_code:
            raise CoreError(outcome.error_code)

        return StructuredInferenceResponse(
            request_id=request.request_id,
            provider_id=self.provider_id,
            model_id=outcome.model_id_override or self.identifier,
            observed_version_or_digest=outcome.digest_override or self.digest or self._initial_digest,
            content=outcome.content,
            tool_calls=outcome.tool_calls,
            prompt_tokens=outcome.prompt_tokens,
            output_tokens=outcome.output_tokens,
            truncated=outcome.truncated,
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    def _default_sales_step(self, request: StructuredInferenceRequest) -> FixtureOutcome:
        payload = json.loads(request.messages[-1]['content'])
        observations = payload['observed_results']
        task = payload['task']
        if not observations:
            proposal = {'tool_id': 'sales.get_lead', 'arguments': {'lead_id': task['lead_id']}}
        elif observations[-1]['tool_id'] == 'sales.get_lead':
            proposal = {'tool_id': 'sales.create_quote_draft', 'arguments': task}
        else:
            proposal = {
                'tool_id': 'sales.submit_quote',
                'arguments': {'quote_id': observations[-1]['result']['quote_id']},
            }
        return FixtureOutcome(content=canonical(proposal), prompt_tokens=200, output_tokens=40)
