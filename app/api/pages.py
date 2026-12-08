"""HTML page routes for serving the kith. workspace."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["pages"])


@router.get("/", response_class=HTMLResponse)
def render_workspace(request: Request) -> HTMLResponse:
    """Render the single-screen kith. workspace."""
    return templates.TemplateResponse(request=request, name="index.html")
