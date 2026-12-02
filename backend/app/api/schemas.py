"""Request and response shapes of the HTTP API."""

from __future__ import annotations

from pydantic import BaseModel

from app.domain.tools import ToolStatus


class ToolStatusResponse(BaseModel):
    """One external tool as shown to the frontend."""

    available: bool
    version: str | None
    path: str | None

    @classmethod
    def from_domain(cls, status: ToolStatus) -> ToolStatusResponse:
        """Convert the domain object into its API shape."""
        return cls(available=status.available, version=status.version, path=status.path)


class HealthResponse(BaseModel):
    """Answer of `/api/health`: the server is up, plus which tools it can use."""

    status: str
    tools: dict[str, ToolStatusResponse]
