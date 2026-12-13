import json
import logging
import re
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import Counter
from opentelemetry import trace
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.routing import Match

from app import service
from app.auth import current_principal, is_admin, require_admin
from app.db import engine, get_db
from app.feature_flags import is_enabled
from app.config import get_settings
from app.schemas import LearnerUpsert, OfferingCreate
from app.telemetry import configure_telemetry, instrument_application, record_enrollment, record_http_request

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("waitlist")
tracer = trace.get_tracer("course-waitlist.domain")
ENROLLMENT_OUTCOMES = Counter(
    "waitlist_enrollment_outcomes_total", "Enrollment outcomes", ["status"]
)
WAITLIST_PROMOTIONS = Counter(
    "waitlist_promotions_total", "Learners promoted from the waitlist"
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Local convenience only. Production schema changes are managed by Alembic.
    yield
    engine.dispose()

settings = get_settings()
configure_telemetry()
app = FastAPI(
    title="Course Waitlist API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.environment != "prod" else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.environment != "prod" else None,
)
# Prometheus metrics are exposed by the authenticated /metrics endpoint below.
instrument_application(app, engine)

def route_template(scope) -> str:
    """Return the matched route template (e.g. /v1/offerings/{offering_id}), or 'unmatched'.

    Starlette does not place the matched route in the ASGI scope, so match the app's routes.
    Templates keep raw identifiers out of logs, spans and metric labels.
    """
    for candidate in app.routes:
        match, _ = candidate.matches(scope)
        path = getattr(candidate, "path", None)
        if match == Match.FULL and path is not None:
            return path
    return "unmatched"

@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    route = route_template(request.scope)
    logger.warning(json.dumps({"event": "integrity_conflict", "route": route}))
    return JSONResponse(status_code=409, content={"detail": "The requested record conflicts with existing data"})

@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    logger.error(json.dumps({"event": "database_error", "exception_type": type(exc).__name__}))
    return JSONResponse(status_code=503, content={"detail": "Database temporarily unavailable"})

@app.middleware("http")
async def request_logging(request, call_next):
    import time
    import uuid
    supplied_request_id = request.headers.get("x-request-id")
    try:
        request_id = str(uuid.UUID(supplied_request_id)) if supplied_request_id else str(uuid.uuid4())
    except (ValueError, AttributeError):
        request_id = str(uuid.uuid4())
    # Correlate logs and response headers without trusting arbitrary caller-supplied IDs.
    request.state.request_id = request_id
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    response.headers["x-content-type-options"] = "nosniff"
    response.headers["referrer-policy"] = "no-referrer"
    response.headers["strict-transport-security"] = "max-age=31536000; includeSubDomains"
    # Resolve the route template before touching span attributes; raw paths may contain IDs.
    template = route_template(request.scope)
    active_span = trace.get_current_span()
    if active_span.is_recording():
        # Route templates replace raw path values so learner IDs never enter spans.
        active_span.set_attribute("http.route", template)
        active_span.set_attribute("url.path", template)
        active_span.set_attribute("url.full", template)
        active_span.set_attribute("http.target", template)
        active_span.set_attribute("http.url", template)
        active_span.set_attribute("url.query", "")
    span_context = active_span.get_span_context()
    trace_id = format(span_context.trace_id, "032x") if span_context.is_valid else None
    span_id = format(span_context.span_id, "016x") if span_context.is_valid else None
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    record_http_request(request.method, template, response.status_code, duration_ms)
    logger.info(json.dumps({
        "event": "http_request",
        "request_id": request_id,
        "trace_id": trace_id,
        "span_id": span_id,
        "method": request.method,
        "route": template,
        "status": response.status_code,
        "duration_ms": duration_ms,
    }))
    return response

def audit_event(request: Request, action: str, resource_type: str, details: dict) -> None:
    """Emit a structured audit record without logging learner identifiers or secrets."""
    logger.info(json.dumps({
        "event": "audit",
        "request_id": getattr(request.state, "request_id", None),
        "action": action,
        "resource_type": resource_type,
        "details": details,
    }))


@app.get("/health/live", include_in_schema=False)
def liveness():
    return {"status":"ok"}

@app.get("/health/ready", include_in_schema=False)
def readiness(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status":"ready"}

@app.get("/metrics", include_in_schema=False)
def metrics(_=Depends(require_admin)):
    from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

@app.get("/")
def root():
    return {"service": "course-waitlist-api", "status": "running"}

@app.post("/v1/offerings", status_code=201)
def create_offering(
    payload: OfferingCreate,
    request: Request,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    offering = service.create_offering(db, payload)
    audit_event(request, "offering.create", "offering", {"offering_id": offering.id})
    return {"id": offering.id}


@app.put("/v1/learners")
def upsert_learner(
    payload: LearnerUpsert,
    request: Request,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    result = service.upsert_learner(db, payload)
    WAITLIST_PROMOTIONS.inc(len(result["promoted"]))
    if result["promoted"]:
        record_enrollment("PROMOTED_BY_TRANSCRIPT_UPDATE", len(result["promoted"]))
    audit_event(
        request,
        "learner.transcript.upsert",
        "learner",
        {"completed_course_count": len(payload.completed_courses), "promoted_count": len(result["promoted"])},
    )
    return result

def authorize_learner(learner_id: str, principal: dict):
    """Allow self-service access or an explicitly privileged administrator."""
    if principal.get("sub") != learner_id and not is_admin(principal):
        raise HTTPException(status_code=403, detail="Cannot manage another learner")

def _require_enrollment_writes() -> None:
    """Kill switch: during an incident, operators turn enrollment writes off without a code change."""
    if not is_enabled("enrollment_writes"):
        raise HTTPException(status_code=503, detail="Enrollment changes are temporarily disabled")

IDEMPOTENCY_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")


def idempotency_scope(principal: dict, key: str | None) -> tuple[str, str] | None:
    """Scope a client-supplied Idempotency-Key to the caller so keys never cross users."""
    if key is None:
        return None
    if not IDEMPOTENCY_KEY_PATTERN.fullmatch(key):
        raise HTTPException(status_code=422, detail="Idempotency-Key must be 8-128 characters of A-Z, a-z, 0-9, _ or -")
    return (str(principal.get("sub")), key)


def _record_outcome(result: dict) -> None:
    # A replayed retry already counted its outcome the first time; counting again would inflate metrics.
    if result.get("idempotent_replay"):
        return
    ENROLLMENT_OUTCOMES.labels(status=result["status"]).inc()
    WAITLIST_PROMOTIONS.inc(len(result.get("promoted", [])))
    record_enrollment(result["status"], len(result.get("promoted", [])))


@app.post("/v1/offerings/{offering_id}/learners/{learner_id}/enroll")
def enroll(offering_id: str, learner_id: str, db: Session=Depends(get_db), principal=Depends(current_principal),
           idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    authorize_learner(learner_id, principal)
    _require_enrollment_writes()
    scope = idempotency_scope(principal, idempotency_key)
    with tracer.start_as_current_span("waitlist.enroll") as span:
        span.set_attribute("offering.id", offering_id)
        result = service.enroll(db, offering_id, learner_id, scope)
        span.set_attribute("enrollment.status", result["status"])
    _record_outcome(result)
    return result

@app.delete("/v1/offerings/{offering_id}/learners/{learner_id}")
def drop(offering_id: str, learner_id: str, db: Session=Depends(get_db), principal=Depends(current_principal),
         idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    authorize_learner(learner_id, principal)
    _require_enrollment_writes()
    scope = idempotency_scope(principal, idempotency_key)
    with tracer.start_as_current_span("waitlist.drop") as span:
        span.set_attribute("offering.id", offering_id)
        result = service.drop(db, offering_id, learner_id, scope)
        span.set_attribute("enrollment.status", result["status"])
    _record_outcome(result)
    return result

@app.get("/v1/offerings/{offering_id}")
def get_snapshot(offering_id: str, db: Session=Depends(get_db), principal=Depends(current_principal)):
    # Only administrators see the full roster (learner IDs). Other learners see counts and their own status.
    if is_admin(principal):
        return service.snapshot(db, offering_id)
    return service.learner_snapshot(db, offering_id, principal.get("sub"))
