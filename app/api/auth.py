"""Public authentication configuration endpoint for Supabase frontend initialization."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.models.schemas import AuthConfigResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/config", response_model=AuthConfigResponse)
def get_auth_config(settings: Settings = Depends(get_settings)) -> AuthConfigResponse:
    """Return public Supabase URL, anon key, and whether authentication is enabled."""
    return AuthConfigResponse(
        supabase_url=settings.supabase_url,
        supabase_anon_key=settings.supabase_anon_key,
        auth_enabled=settings.auth_enabled,
    )
