"""Fixed-loopback Ollama transport and StructuredInferenceProvider implementation.

No proxies, redirects, model pulls, or silent fallback.
"""
import http.client
import re
import socket
import threading
import time
from uuid import uuid4
from .errors import CoreError
from .providers import (
    ModelCapability,
    Reply,
    StructuredInferenceRequest,
    StructuredInferenceResponse,
)
from .schemas import ARGUMENTS, canonical, parse_json

OUTPUT_SCHEMA = {
    'type': 'object',
    'properties': {
        'tool_id': {'type': 'string', 'enum': ['sales.get_lead', 'sales.create_quote_draft', 'sales.submit_quote']},
        'arguments': {'type': 'object'},
    },
    'required': ['tool_id', 'arguments'],
    'additionalProperties': False,
}

VERIFIED_LOCAL_MODELS = {
    'qwen2.5:3b-instruct': ModelCapability(
        provider_id='ollama-local',
        model_id='qwen2.5:3b-instruct',
        pinned_version_or_digest='357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b',
        supported_architectures=('qwen2',),
        supports_strict_json_schema=True,
        max_context_tokens=4096,
        max_output_tokens=768,
        data_residency='loopback-only',
        network_mode='loopback_only',
        zero_data_retention=True,
    ),
    'qwen2.5:3b': ModelCapability(
        provider_id='ollama-local',
        model_id='qwen2.5:3b',
        pinned_version_or_digest='unpinned-local-tag',
        supported_architectures=('qwen2',),
        supports_strict_json_schema=True,
        max_context_tokens=4096,
        max_output_tokens=768,
        data_residency='loopback-only',
        network_mode='loopback_only',
        zero_data_retention=True,
    ),
}


def build_step_output_schema(messages) -> dict:
    """Derive exact step-scoped structured-output schema for constrained decoding."""
    try:
        payload = parse_json(messages[-1]['content'])
        expected = payload.get('required_next_tool')
    except (ValueError, AttributeError, KeyError, IndexError, TypeError):
        return OUTPUT_SCHEMA
    if expected not in ARGUMENTS:
        return OUTPUT_SCHEMA
    arguments_schema = ARGUMENTS[expected].model_json_schema()
    if expected == 'sales.submit_quote':
        # Copy the receipt-established reference exactly; this is format guidance,
        # not an approval or a substitute for gateway resource authorization.
        try:
            reference = payload['observed_results'][-1]['result']['quote_id']
            ARGUMENTS[expected].model_validate({'quote_id': reference})
        except (ValueError, AttributeError, KeyError, IndexError, TypeError):
            return OUTPUT_SCHEMA
        arguments_schema['properties']['quote_id']['enum'] = [reference]
    return {
        'type': 'object',
        'properties': {'tool_id': {'const': expected}, 'arguments': arguments_schema},
        'required': ['tool_id', 'arguments'],
        'additionalProperties': False,
    }


class OllamaModel:
    provider_id = 'ollama-local'
    identifier = 'qwen2.5:3b-instruct'
    digest = None

    def __init__(self, identifier='qwen2.5:3b-instruct'):
        # Only explicitly curated small local model artifacts in the verified envelope are admitted.
        if identifier not in VERIFIED_LOCAL_MODELS:
            raise CoreError('MODEL_UNAVAILABLE')
        self.identifier = identifier
        self._capability = VERIFIED_LOCAL_MODELS[identifier]

    def capability(self) -> ModelCapability:
        return ModelCapability(
            provider_id=self.provider_id,
            model_id=self.identifier,
            pinned_version_or_digest=self.digest or self._capability.pinned_version_or_digest,
            supported_architectures=self._capability.supported_architectures,
            supports_strict_json_schema=self._capability.supports_strict_json_schema,
            max_context_tokens=self._capability.max_context_tokens,
            max_output_tokens=self._capability.max_output_tokens,
            data_residency=self._capability.data_residency,
            network_mode=self._capability.network_mode,
            zero_data_retention=self._capability.zero_data_retention,
        )

    def _abort_on_cancel(self, connection, cancel_event, finished: threading.Event) -> None:
        while not finished.is_set():
            if cancel_event.wait(0.02):
                while not finished.is_set():
                    sock = getattr(connection, 'sock', None)
                    if sock is not None and hasattr(sock, 'shutdown'):
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        return
                    if finished.wait(0.01):
                        return
                return

    def _request(self, path, body=None, timeout=3, max_bytes=32768, cancel_event=None):
        if cancel_event is not None and cancel_event.is_set():
            raise CoreError('RUN_NOT_ACTIVE')
        deadline = time.monotonic() + timeout
        connection = http.client.HTTPConnection('127.0.0.1', 11434, timeout=timeout)
        finished = threading.Event()
        watcher = None
        if cancel_event is not None:
            watcher = threading.Thread(
                target=self._abort_on_cancel,
                args=(connection, cancel_event, finished),
                daemon=True,
                name='verityops-cancel-watcher',
            )
        try:
            if watcher is not None:
                watcher.start()
            connection.request(
                'POST' if body is not None else 'GET',
                '/api/' + path,
                body=canonical(body).encode() if body is not None else None,
                headers={'Content-Type': 'application/json'},
            )
            if cancel_event is not None and cancel_event.is_set():
                raise CoreError('RUN_NOT_ACTIVE')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CoreError('MODEL_TIMEOUT')
            sock = connection.sock
            if sock:
                try:
                    sock.settimeout(remaining)
                except Exception:
                    pass
            response = connection.getresponse()
            if cancel_event is not None and cancel_event.is_set():
                raise CoreError('RUN_NOT_ACTIVE')
            if response.status != 200:
                raise CoreError('MODEL_UNAVAILABLE')
            chunks = bytearray()
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise CoreError('RUN_NOT_ACTIVE')
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise CoreError('MODEL_TIMEOUT')
                if sock:
                    try:
                        sock.settimeout(remaining)
                    except Exception:
                        pass
                try:
                    chunk = response.read1(min(4096, max_bytes + 1 - len(chunks)))
                except (socket.timeout, TimeoutError):
                    if cancel_event is not None and cancel_event.is_set():
                        raise CoreError('RUN_NOT_ACTIVE') from None
                    if time.monotonic() >= deadline:
                        raise CoreError('MODEL_TIMEOUT') from None
                    continue
                if cancel_event is not None and cancel_event.is_set():
                    raise CoreError('RUN_NOT_ACTIVE')
                if not chunk:
                    break
                chunks.extend(chunk)
                if len(chunks) > max_bytes:
                    raise CoreError('OUTPUT_OVERFLOW')
            return parse_json(bytes(chunks).decode('utf-8'))
        except CoreError:
            raise
        except (socket.timeout, TimeoutError):
            if cancel_event is not None and cancel_event.is_set():
                raise CoreError('RUN_NOT_ACTIVE') from None
            raise CoreError('MODEL_TIMEOUT') from None
        except (OSError, ValueError, http.client.HTTPException):
            if cancel_event is not None and cancel_event.is_set():
                raise CoreError('RUN_NOT_ACTIVE') from None
            raise CoreError('MODEL_UNAVAILABLE') from None
        finally:
            finished.set()
            if watcher is not None:
                watcher.join(timeout=0.5)
            connection.close()

    def _validate_digest_pin(self, actual_digest: str) -> None:
        if not isinstance(actual_digest, str) or not re.fullmatch('[0-9a-f]{64}', actual_digest):
            raise CoreError('MODEL_UNAVAILABLE')
        pinned = self._capability.pinned_version_or_digest
        if re.fullmatch('[0-9a-f]{64}', pinned) and actual_digest != pinned:
            raise CoreError('MODEL_UNAVAILABLE')

    def discover(self, *, cancel_event=None):
        tags = self._request('tags', max_bytes=262144, cancel_event=cancel_event)
        if not isinstance(tags, dict) or not isinstance(tags.get('models'), list):
            raise CoreError('MODEL_UNAVAILABLE')
        model = next((m for m in tags['models'] if isinstance(m, dict) and m.get('name') == self.identifier), None)
        if not model:
            raise CoreError('MODEL_UNAVAILABLE')
        self._validate_digest_pin(model.get('digest'))
        show = self._request('show', {'model': self.identifier}, max_bytes=1048576, cancel_event=cancel_event)
        if not isinstance(show, dict) or not isinstance(show.get('model_info'), dict):
            raise CoreError('MODEL_UNAVAILABLE')
        architecture = show['model_info'].get('general.architecture')
        if show.get('remote_host') or show.get('remote_model') or architecture not in self._capability.supported_architectures:
            raise CoreError('MODEL_UNAVAILABLE')
        self.digest = model['digest']
        return {
            'model_id': self.identifier,
            'model_digest': self.digest,
            'capabilities': show.get('capabilities', []),
            'size_bytes': model.get('size'),
            'details': model.get('details', {}),
        }

    def generate(self, messages, timeout, *, cancel_event=None):
        req = StructuredInferenceRequest(
            request_id=str(uuid4()),
            execution_id='legacy-direct-call',
            expected_tool_id=None,
            step_schema=build_step_output_schema(messages),
            messages=tuple(messages),
            timeout_seconds=timeout,
            max_context_tokens=self._capability.max_context_tokens,
            max_output_tokens=self._capability.max_output_tokens,
            max_response_bytes=32768,
            cancel_event=cancel_event,
        )
        return self.generate_structured_proposal(req).to_reply()

    def generate_structured_proposal(self, request: StructuredInferenceRequest) -> StructuredInferenceResponse:
        if not isinstance(self.digest, str) or not re.fullmatch('[0-9a-f]{64}', self.digest):
            raise CoreError('MODEL_UNAVAILABLE')
        if request.cancel_event is not None and request.cancel_event.is_set():
            raise CoreError('RUN_NOT_ACTIVE')
        started = time.monotonic()
        tags = self._request('tags', timeout=min(3, request.timeout_seconds), max_bytes=262144, cancel_event=request.cancel_event)
        if not isinstance(tags, dict) or not isinstance(tags.get('models'), list):
            raise CoreError('MODEL_UNAVAILABLE')
        current = next((m for m in tags['models'] if isinstance(m, dict) and m.get('name') == self.identifier), None)
        if not current or current.get('digest') != self.digest:
            raise CoreError('MODEL_UNAVAILABLE')
        remaining = request.timeout_seconds - (time.monotonic() - started)
        if remaining <= 0:
            raise CoreError('MODEL_TIMEOUT')
        output_schema = request.step_schema or build_step_output_schema(request.messages)
        data = self._request(
            'chat',
            {
                'model': self.identifier,
                'messages': list(request.messages),
                'stream': False,
                'format': output_schema,
                'keep_alive': '30s',
                'options': {
                    'num_ctx': min(request.max_context_tokens, self._capability.max_context_tokens),
                    'num_predict': min(request.max_output_tokens, self._capability.max_output_tokens),
                    'temperature': request.temperature,
                    'seed': 0 if request.seed is None else request.seed,
                },
            },
            timeout=remaining,
            max_bytes=request.max_response_bytes,
            cancel_event=request.cancel_event,
        )
        if not isinstance(data, dict) or data.get('model') != self.identifier or data.get('done') is not True:
            raise CoreError('MODEL_OUTPUT_INVALID')
        message = data.get('message')
        if not isinstance(message, dict):
            raise CoreError('MODEL_OUTPUT_INVALID')
        return StructuredInferenceResponse(
            request_id=request.request_id,
            provider_id=self.provider_id,
            model_id=self.identifier,
            observed_version_or_digest=current['digest'],
            content=message.get('content', ''),
            tool_calls=tuple(message.get('tool_calls') or ()),
            prompt_tokens=data.get('prompt_eval_count'),
            output_tokens=data.get('eval_count'),
            truncated=data.get('done_reason') == 'length',
            latency_ms=int((time.monotonic() - started) * 1000),
        )


class OllamaProvider(OllamaModel):
    """Explicit StructuredInferenceProvider alias for loopback Ollama transport."""
