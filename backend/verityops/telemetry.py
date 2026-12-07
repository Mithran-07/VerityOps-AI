"""Lightweight local OpenTelemetry-compatible observability with strict privacy & isolation.

External telemetry export is disabled by default. Telemetry spans and metrics are strictly
non-authoritative: they cannot authorize tools, fabricate receipts, hold SQLite locks, or
alter application state when an exporter fails or blocks.
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Callable, Literal

from opentelemetry import context as otel_context
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import SpanKind, Status, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

SAFE_SPAN_ATTRIBUTES = frozenset({
    'http.request.method',
    'http.route',
    'http.response.status_code',
    'verityops.provider_id',
    'verityops.model_id',
    'verityops.tool_id',
    'verityops.decision_effect',
    'verityops.reason_code',
    'verityops.execution_status',
    'verityops.execution_id',
    'verityops.action_id',
    'verityops.decision_id',
    'verityops.approval_id',
    'verityops.receipt_id',
    'verityops.recovery_count',
    'verityops.action_count',
    'verityops.model_turn',
    'verityops.outcome',
    'verityops.error_code',
    'verityops.truncated',
    'verityops.duration_ms',
    'verityops.active_duration_ms',
    'verityops.wait_duration_seconds',
    'gen_ai.system',
    'gen_ai.request.model',
    'gen_ai.usage.input_tokens',
    'gen_ai.usage.output_tokens',
})

SAFE_METRIC_DIMENSIONS = frozenset({
    'tool_id',
    'provider_id',
    'outcome',
    'effect',
    'reason_code',
    'method',
    'route',
    'status_class',
})

_HEX64_RE = re.compile(r'(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])')
_PROPAGATOR = TraceContextTextMapPropagator()
_MAX_JSONL_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class TelemetryConfig:
    enabled: bool = False
    export_mode: Literal['disabled', 'memory', 'local_jsonl'] = 'disabled'
    local_jsonl_path: str | None = None
    max_buffered_spans: int = 1024
    service_name: str = 'verityops-ai-local'

    def __post_init__(self) -> None:
        if self.max_buffered_spans < 1:
            raise ValueError('max_buffered_spans must be >= 1')
        if self.export_mode == 'local_jsonl' and not self.local_jsonl_path:
            raise ValueError('local_jsonl export_mode requires local_jsonl_path')


class _BoundedSpanExporter(SpanExporter):
    """In-memory / optional async local-JSONL exporter with bounded buffers & fault isolation."""

    def __init__(
        self,
        *,
        maxlen: int = 1024,
        jsonl_path: Path | None = None,
        delegate: SpanExporter | None = None,
        on_error: Callable[[], None] | None = None,
    ) -> None:
        self._spans: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._lock = Lock()
        self._jsonl_path = jsonl_path
        self._delegate = delegate
        self._on_error = on_error
        self.dropped_errors = 0
        self._file_queue: queue.Queue[str | None] | None = None
        self._writer_thread: threading.Thread | None = None
        if jsonl_path is not None:
            self._file_queue = queue.Queue(maxsize=maxlen)
            self._writer_thread = threading.Thread(
                target=self._jsonl_writer_loop,
                daemon=True,
                name='verityops-telemetry-jsonl',
            )
            self._writer_thread.start()

    def _note_error(self) -> None:
        with self._lock:
            self.dropped_errors += 1
        if self._on_error is not None:
            try:
                self._on_error()
            except Exception:
                pass

    def _write_jsonl_batch(self, lines: list[str]) -> None:
        assert self._jsonl_path is not None
        path = self._jsonl_path
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            raise OSError('Refusing symlink JSONL telemetry target')
        if path.exists() and path.stat().st_size >= _MAX_JSONL_BYTES:
            rotated = path.with_name(path.name + '.1')
            if rotated.is_symlink():
                raise OSError('Refusing symlink rotated telemetry target')
            os.replace(path, rotated)
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0)
        fd = os.open(path, flags, 0o600)
        try:
            os.chmod(path, 0o600)
            payload = ''.join(lines).encode('utf-8')
            os.write(fd, payload)
        finally:
            os.close(fd)

    def _jsonl_writer_loop(self) -> None:
        assert self._file_queue is not None
        while True:
            item = self._file_queue.get()
            if item is None:
                self._file_queue.task_done()
                return
            batch = [item]
            stop_after = False
            while len(batch) < 64:
                try:
                    nxt = self._file_queue.get_nowait()
                except queue.Empty:
                    break
                if nxt is None:
                    stop_after = True
                    self._file_queue.task_done()
                    break
                batch.append(nxt)
            try:
                self._write_jsonl_batch(batch)
            except Exception:
                self._note_error()
            finally:
                for _ in batch:
                    self._file_queue.task_done()
            if stop_after:
                return

    def export(self, spans) -> SpanExportResult:
        try:
            records = []
            for span in spans:
                ctx = span.get_span_context()
                parent = span.parent
                records.append({
                    'name': span.name,
                    'trace_id': format(ctx.trace_id, '032x') if ctx else None,
                    'span_id': format(ctx.span_id, '016x') if ctx else None,
                    'parent_span_id': format(parent.span_id, '016x') if parent else None,
                    'status': span.status.status_code.name,
                    'duration_ms': round(((span.end_time or 0) - (span.start_time or 0)) / 1_000_000.0, 4),
                    'attributes': dict(span.attributes or {}),
                })
            with self._lock:
                self._spans.extend(records)
            if self._file_queue is not None:
                for item in records:
                    try:
                        self._file_queue.put_nowait(json.dumps(item, sort_keys=True) + '\n')
                    except queue.Full:
                        self._note_error()
            if self._delegate is not None:
                self._delegate.export(spans)
            return SpanExportResult.SUCCESS
        except Exception:
            self._note_error()
            return SpanExportResult.FAILURE

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._spans)

    def clear(self) -> None:
        with self._lock:
            self._spans.clear()

    def shutdown(self) -> None:
        if self._file_queue is not None and self._writer_thread is not None:
            try:
                self._file_queue.put(None, timeout=1.0)
                self._writer_thread.join(timeout=2.0)
            except Exception:
                self._note_error()
        try:
            if self._delegate is not None:
                self._delegate.shutdown()
        except Exception:
            self._note_error()


class Telemetry:
    """Non-authoritative OpenTelemetry facade enforcing redaction and bounded cardinality."""

    def __init__(
        self,
        config: TelemetryConfig | None = None,
        *,
        span_exporter: SpanExporter | None = None,
    ) -> None:
        self.config = config or TelemetryConfig()
        self._secret_ring: deque[str] = deque(maxlen=256)
        self._secrets: set[str] = set()
        self._secret_lock = Lock()
        self._error_lock = Lock()
        self.exporter_errors = 0
        self._exporter: _BoundedSpanExporter | None = None
        self._metric_reader: InMemoryMetricReader | None = None
        self._tracer = None
        self._meter = None
        self._instruments: dict[str, Any] = {}

        if not self.config.enabled or (self.config.export_mode == 'disabled' and span_exporter is None):
            return

        resource = Resource.create({'service.name': self.config.service_name, 'deployment.environment': 'local'})
        jsonl = Path(self.config.local_jsonl_path) if self.config.export_mode == 'local_jsonl' and self.config.local_jsonl_path else None
        self._tracer_provider = TracerProvider(resource=resource)
        self._exporter = _BoundedSpanExporter(
            maxlen=self.config.max_buffered_spans,
            jsonl_path=jsonl,
            delegate=span_exporter,
            on_error=self._inc_error,
        )
        self._tracer_provider.add_span_processor(SimpleSpanProcessor(self._exporter))
        self._tracer = self._tracer_provider.get_tracer('verityops.local', '0.1.0')

        if self.config.export_mode != 'disabled':
            self._metric_reader = InMemoryMetricReader()
            self._meter_provider = MeterProvider(resource=resource, metric_readers=[self._metric_reader])
            self._meter = self._meter_provider.get_meter('verityops.local', '0.1.0')
            self._init_instruments()

    def _inc_error(self) -> None:
        with self._error_lock:
            self.exporter_errors += 1

    def _init_instruments(self) -> None:
        m = self._meter
        assert m is not None
        self._instruments = {
            'inference_duration_ms': m.create_histogram('verityops.inference.duration_ms', unit='ms'),
            'inference_proposals': m.create_counter('verityops.inference.proposals'),
            'inference_failures': m.create_counter('verityops.inference.failures'),
            'validation_failures': m.create_counter('verityops.validation.failures'),
            'gateway_decisions': m.create_counter('verityops.gateway.decisions'),
            'gateway_duration_ms': m.create_histogram('verityops.gateway.duration_ms', unit='ms'),
            'handler_duration_ms': m.create_histogram('verityops.handler.duration_ms', unit='ms'),
            'receipt_commit_duration_ms': m.create_histogram('verityops.receipt.commit_duration_ms', unit='ms'),
            'execution_active_duration_ms': m.create_histogram('verityops.execution.active_duration_ms', unit='ms'),
            'approval_wait_duration_seconds': m.create_histogram('verityops.approval.wait_duration_seconds', unit='s'),
            'execution_completed': m.create_counter('verityops.execution.completed'),
            'execution_cancelled': m.create_counter('verityops.execution.cancelled'),
            'execution_interrupted': m.create_counter('verityops.execution.interrupted'),
            'recovery_proposed': m.create_counter('verityops.recovery.proposed'),
            'outcome_uncertain': m.create_counter('verityops.outcome.uncertain'),
            'http_request_duration_ms': m.create_histogram('verityops.http.request_duration_ms', unit='ms'),
        }

    def register_secret(self, secret: str | None) -> None:
        if secret and len(secret) >= 8:
            with self._secret_lock:
                if secret in self._secrets:
                    return
                if len(self._secret_ring) == self._secret_ring.maxlen:
                    evicted = self._secret_ring.popleft()
                    self._secrets.discard(evicted)
                self._secret_ring.append(secret)
                self._secrets.add(secret)

    def _scrub_value(self, key: str, value: Any) -> Any:
        if value is None or isinstance(value, (bool, int, float)):
            return value
        text = _HEX64_RE.sub('[REDACTED]', str(value))
        with self._secret_lock:
            secrets_snapshot = tuple(self._secrets)
        for sec in secrets_snapshot:
            if sec in text:
                text = text.replace(sec, '[REDACTED]')
        return text[:128]

    def sanitize_span_attributes(self, attrs: dict[str, Any] | None) -> dict[str, Any]:
        if not attrs:
            return {}
        out: dict[str, Any] = {}
        for k, v in attrs.items():
            if k in SAFE_SPAN_ATTRIBUTES and v is not None:
                out[k] = self._scrub_value(k, v)
        return out

    def sanitize_metric_labels(self, labels: dict[str, Any] | None) -> dict[str, str]:
        if not labels:
            return {}
        out: dict[str, str] = {}
        for k, v in labels.items():
            if k in SAFE_METRIC_DIMENSIONS and v is not None:
                out[k] = str(self._scrub_value(k, v))[:64]
        return out

    def extract_traceparent(self, traceparent: str | None):
        if not self.config.enabled or not traceparent or self._tracer is None:
            return None
        try:
            return _PROPAGATOR.extract({'traceparent': traceparent})
        except Exception:
            return None

    def capture_context(self):
        if not self.config.enabled or self._tracer is None:
            return None
        try:
            return otel_context.get_current()
        except Exception:
            return None

    @contextmanager
    def use_context(self, ctx):
        if not self.config.enabled or ctx is None:
            yield
            return
        token = None
        try:
            token = otel_context.attach(ctx)
        except Exception:
            token = None
        try:
            yield
        finally:
            if token is not None:
                try:
                    otel_context.detach(token)
                except Exception:
                    pass

    @contextmanager
    def span(
        self,
        name: str,
        *,
        attributes: dict[str, Any] | None = None,
        kind: SpanKind = SpanKind.INTERNAL,
        parent_context=None,
    ):
        if not self.config.enabled or self._tracer is None:
            yield None
            return
        try:
            safe_attrs = self.sanitize_span_attributes(attributes)
            cm = self._tracer.start_as_current_span(name, context=parent_context, kind=kind, attributes=safe_attrs)
            sp = cm.__enter__()
        except Exception:
            self._inc_error()
            yield None
            return
        try:
            yield sp
        except Exception as exc:
            try:
                sp.set_status(Status(StatusCode.ERROR))
                if hasattr(exc, 'code'):
                    sp.set_attribute('verityops.error_code', str(self._scrub_value('verityops.error_code', exc.code))[:64])
            except Exception:
                self._inc_error()
            raise
        finally:
            try:
                cm.__exit__(None, None, None)
            except Exception:
                self._inc_error()

    def set_attributes(self, span_obj, attrs: dict[str, Any]) -> None:
        if not self.config.enabled or span_obj is None:
            return
        try:
            for k, v in self.sanitize_span_attributes(attrs).items():
                span_obj.set_attribute(k, v)
        except Exception:
            self._inc_error()

    def emit_instant_span(self, name: str, *, attributes: dict[str, Any] | None = None, parent_context=None) -> None:
        if not self.config.enabled or self._tracer is None:
            return
        try:
            with self.span(name, attributes=attributes, parent_context=parent_context):
                pass
        except Exception:
            self._inc_error()

    def add_counter(self, name: str, value: int = 1, labels: dict[str, Any] | None = None) -> None:
        if not self.config.enabled or name not in self._instruments:
            return
        try:
            self._instruments[name].add(value, attributes=self.sanitize_metric_labels(labels))
        except Exception:
            self._inc_error()

    def record_histogram(self, name: str, value: float, labels: dict[str, Any] | None = None) -> None:
        if not self.config.enabled or name not in self._instruments:
            return
        try:
            self._instruments[name].record(float(value), attributes=self.sanitize_metric_labels(labels))
        except Exception:
            self._inc_error()

    def spans_snapshot(self) -> list[dict[str, Any]]:
        if self._exporter is None:
            return []
        return self._exporter.snapshot()

    def metrics_snapshot(self) -> dict[str, list[dict[str, Any]]]:
        if not self.config.enabled or self._metric_reader is None:
            return {}
        try:
            data = self._metric_reader.get_metrics_data()
            out: dict[str, list[dict[str, Any]]] = {}
            if not data:
                return out
            for rm in data.resource_metrics:
                for sm in rm.scope_metrics:
                    for metric in sm.metrics:
                        pts = []
                        for pt in metric.data.data_points:
                            entry: dict[str, Any] = {'attributes': dict(pt.attributes)}
                            if hasattr(pt, 'value'):
                                entry['value'] = pt.value
                            if hasattr(pt, 'count'):
                                entry['count'] = pt.count
                                entry['sum'] = pt.sum
                            pts.append(entry)
                        out[metric.name] = pts
            return out
        except Exception:
            self._inc_error()
            return {}

    def close(self) -> None:
        try:
            if hasattr(self, '_tracer_provider'):
                self._tracer_provider.shutdown()
        except Exception:
            self._inc_error()
        try:
            if hasattr(self, '_meter_provider'):
                self._meter_provider.shutdown()
        except Exception:
            self._inc_error()
