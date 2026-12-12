"""OpenTelemetry tracing and metrics; ECS ADOT sidecar exports to AWS observability services."""
import os

from opentelemetry import metrics, trace
from opentelemetry.util.types import AttributeValue as AnyValue
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

_http_requests = None
_http_duration = None
_enrollment_outcomes = None
_waitlist_promotions = None


def configure_telemetry() -> None:
    global _http_requests, _http_duration, _enrollment_outcomes, _waitlist_promotions
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        return

    resource = Resource.create(
        {
            "service.name": os.getenv("OTEL_SERVICE_NAME", "course-waitlist-api"),
            "service.version": os.getenv("APP_VERSION", "unknown"),
            "deployment.environment": os.getenv("ENVIRONMENT", "local"),
        }
    )

    sample_ratio = float(os.getenv("OTEL_TRACE_SAMPLE_RATIO", "0.10"))
    sample_ratio = min(1.0, max(0.0, sample_ratio))
    tracer_provider = TracerProvider(
        sampler=ParentBased(root=TraceIdRatioBased(sample_ratio)),
        resource=resource,
    )
    tracer_provider.add_span_processor(
        BatchSpanProcessor(
            OTLPSpanExporter(
                endpoint=endpoint,
                insecure=os.getenv("OTEL_EXPORTER_OTLP_INSECURE", "true").lower() == "true",
            )
        )
    )
    trace.set_tracer_provider(tracer_provider)

    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(
            endpoint=endpoint,
            insecure=os.getenv("OTEL_EXPORTER_OTLP_INSECURE", "true").lower() == "true",
        ),
        export_interval_millis=60000,
    )
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[metric_reader]))
    meter = metrics.get_meter("course-waitlist")
    _http_requests = meter.create_counter(
        "http.server.request.count", unit="{request}", description="Completed HTTP requests"
    )
    _http_duration = meter.create_histogram(
        "http.server.request.duration", unit="ms", description="HTTP request duration"
    )
    _enrollment_outcomes = meter.create_counter(
        "waitlist.enrollment.outcomes", unit="{request}", description="Enrollment outcomes"
    )
    _waitlist_promotions = meter.create_counter(
        "waitlist.promotions", unit="{learner}", description="Waitlist learners promoted"
    )


def record_http_request(method: str, route: str, status_code: int, duration_ms: float) -> None:
    if _http_requests is None or _http_duration is None:
        return
    attributes: dict[str, AnyValue] = {
        "http.request.method": method,
        "http.route": route,
        "http.response.status_code": status_code,
    }
    _http_requests.add(1, attributes)
    _http_duration.record(duration_ms, attributes)


def record_enrollment(status: str, promoted_count: int = 0) -> None:
    if _enrollment_outcomes is not None:
        _enrollment_outcomes.add(1, {"enrollment.status": status})
    if _waitlist_promotions is not None and promoted_count:
        _waitlist_promotions.add(promoted_count)


def instrument_application(app, engine) -> None:
    """Attach framework/database tracing when the optional instrumentation extras exist.

    Core API behavior and unit tests remain usable without these optional hooks;
    production images install them from requirements.txt for full telemetry.
    """
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
    except ImportError:
        import logging
        logging.getLogger(__name__).warning(
            "OpenTelemetry FastAPI/SQLAlchemy instrumentation is unavailable; "
            "install the pinned requirements for production telemetry"
        )
        return

    FastAPIInstrumentor.instrument_app(
        app,
        excluded_urls="health/live,health/ready,metrics",
    )
    SQLAlchemyInstrumentor().instrument(engine=engine)
