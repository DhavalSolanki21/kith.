"""Observability and security telemetry API routes."""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user, get_telemetry_tracker
from app.models.schemas import CurrentUser, ObservabilityMetricsResponse
from app.services.telemetry import ObservabilityTracker

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("/observability", response_model=ObservabilityMetricsResponse)
def get_observability_metrics(
    current_user: CurrentUser = Depends(get_current_user),
    tracker: ObservabilityTracker = Depends(get_telemetry_tracker),
) -> ObservabilityMetricsResponse:
    """Return user-scoped semantic cache and prompt-injection defense metrics."""
    return tracker.get_metrics(current_user.id)
