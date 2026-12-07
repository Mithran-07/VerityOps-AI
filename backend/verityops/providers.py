"""Narrow synchronous model-provider abstraction.

Providers generate untrusted structured proposals only. They never receive gateway
permits, database connections, operator credentials, or execution authority.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from threading import Event
from typing import Any, Literal, Protocol, runtime_checkable

from .errors import CoreError


@dataclass(frozen=True, slots=True)
class ModelCapability:
    provider_id: str
    model_id: str
    pinned_version_or_digest: str
    supported_architectures: tuple[str, ...]
    supports_strict_json_schema: bool
    max_context_tokens: int
    max_output_tokens: int
    data_residency: str
    network_mode: Literal['loopback_only', 'in_memory', 'disabled']
    zero_data_retention: bool = False


@dataclass(frozen=True, slots=True)
class StructuredInferenceRequest:
    request_id: str
    execution_id: str
    expected_tool_id: str | None
    step_schema: dict[str, Any]
    messages: tuple[dict[str, str], ...]
    timeout_seconds: float
    max_context_tokens: int = 4096
    max_output_tokens: int = 768
    max_response_bytes: int = 32768
    temperature: float = 0.0
    seed: int | None = 0
    cancel_event: Event | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise CoreError('DEADLINE_EXCEEDED')
        if not 1 <= self.max_output_tokens <= 4096 or self.max_response_bytes <= 0:
            raise CoreError('INVALID_ARGUMENTS')


@dataclass(frozen=True)
class Reply:
    """Backward-compatible bounded untrusted reply envelope."""

    content: str = field(repr=False)
    tool_calls: tuple = ()
    prompt_tokens: int = 0
    output_tokens: int = 0
    truncated: bool = False


@dataclass(frozen=True, slots=True)
class StructuredInferenceResponse:
    request_id: str
    provider_id: str
    model_id: str
    observed_version_or_digest: str
    content: str = field(repr=False)
    tool_calls: tuple = ()
    prompt_tokens: int = 0
    output_tokens: int = 0
    truncated: bool = False
    latency_ms: int = 0

    def to_reply(self) -> Reply:
        return Reply(
            content=self.content,
            tool_calls=self.tool_calls,
            prompt_tokens=self.prompt_tokens,
            output_tokens=self.output_tokens,
            truncated=self.truncated,
        )


@runtime_checkable
class StructuredInferenceProvider(Protocol):
    """Synchronous cancellation-aware contract compatible with SalesGraph."""

    @property
    def provider_id(self) -> str: ...

    @property
    def identifier(self) -> str: ...

    @property
    def digest(self) -> str | None: ...

    def capability(self) -> ModelCapability: ...

    def discover(self) -> dict[str, Any]: ...

    def generate_structured_proposal(
        self, request: StructuredInferenceRequest
    ) -> StructuredInferenceResponse: ...


class MicrosoftFoundryProviderStub:
    """Non-executable CP-A2 compatibility stub for future Microsoft Foundry endpoints.

    Intended future production contract (NOT active in CP-A1-A4):
    - SDK: openai.AsyncOpenAI / OpenAI targeting `https://<resource>.openai.azure.com/openai/v1/`
      or `https://<resource>.services.ai.azure.com/models` with `max_retries=0`.
    - Auth: Keyless Microsoft Entra Managed Identity (`DefaultAzureCredential`,
      `disableLocalAuth=true`, Foundry User RBAC).
    - Privacy: Regional Standard pinning plus Modified Abuse Monitoring (MAM ZDR)
      before any non-synthetic payload leaves the local trust boundary.
    - Guarantees: Returns strictly untrusted structured proposals validated cleanly by
      the VerityOps gateway; zero Foundry Agent Service tool execution and zero silent
      fallback between local and cloud providers.
    """

    provider_id = 'microsoft-foundry'

    def __init__(self, model_id: str = 'gpt-4o-mini') -> None:
        self.identifier = model_id
        self.digest: str | None = None

    def capability(self) -> ModelCapability:
        return ModelCapability(
            provider_id=self.provider_id,
            model_id=self.identifier,
            pinned_version_or_digest='unconfigured-stub',
            supported_architectures=(),
            supports_strict_json_schema=True,
            max_context_tokens=128000,
            max_output_tokens=768,
            data_residency='disabled-local-only',
            network_mode='disabled',
            zero_data_retention=False,
        )

    def discover(self) -> dict[str, Any]:
        raise CoreError('MODEL_UNAVAILABLE')

    def generate_structured_proposal(
        self, request: StructuredInferenceRequest
    ) -> StructuredInferenceResponse:
        raise CoreError('MODEL_UNAVAILABLE')


class UnavailableProviderStub:
    """Explicit fail-closed stub returned for unsupported or disabled providers."""

    def __init__(self, provider_id: str, model_id: str = 'unconfigured') -> None:
        self.provider_id = provider_id
        self.identifier = model_id
        self.digest: str | None = None

    def capability(self) -> ModelCapability:
        return ModelCapability(
            provider_id=self.provider_id,
            model_id=self.identifier,
            pinned_version_or_digest='unavailable',
            supported_architectures=(),
            supports_strict_json_schema=False,
            max_context_tokens=0,
            max_output_tokens=0,
            data_residency='disabled-local-only',
            network_mode='disabled',
            zero_data_retention=False,
        )

    def discover(self) -> dict[str, Any]:
        raise CoreError('MODEL_UNAVAILABLE')

    def generate_structured_proposal(
        self, request: StructuredInferenceRequest
    ) -> StructuredInferenceResponse:
        raise CoreError('MODEL_UNAVAILABLE')


def create_production_provider(
    provider_id: str = 'ollama-local',
    *,
    model_id: str = 'qwen2.5:3b-instruct',
) -> StructuredInferenceProvider:
    """Server-owned provider factory. Test fixture providers are never registered here."""
    if provider_id == 'ollama-local':
        from .local_model import OllamaProvider

        return OllamaProvider(model_id)
    if provider_id == 'microsoft-foundry':
        return MicrosoftFoundryProviderStub(model_id=model_id)
    raise CoreError('MODEL_UNAVAILABLE')
