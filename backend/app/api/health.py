"""Health endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.schemas import HealthResponse, ToolStatusResponse
from app.application.check_tools import check_tools
from app.infrastructure.tool_probe import probe_tool

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Report that the server is running and which external tools are installed.

    A plain `def` (not `async`) so FastAPI runs the blocking subprocess probes in a worker
    thread instead of stalling the event loop.
    """
    statuses = check_tools(probe_tool)
    return HealthResponse(
        status="ok",
        tools={s.name: ToolStatusResponse.from_domain(s) for s in statuses},
    )
