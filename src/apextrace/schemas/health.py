"""Health response contracts."""

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Response returned by the application liveness endpoint."""

    status: str = Field(description="Liveness status of the application.", examples=["ok"])
    service: str = Field(description="Service identifier.", examples=["apextrace"])
    version: str = Field(description="Running application version.", examples=["0.1.0"])


class ReadinessCheck(BaseModel):
    """One dependency the API needs before it can serve real responses."""

    name: str = Field(description="Dependency name.", examples=["database"])
    ready: bool = Field(description="Whether the dependency is usable right now.")
    detail: str = Field(description="Short, non-sensitive explanation of the result.")


class ReadinessResponse(BaseModel):
    """Response returned by the readiness endpoint used by container probes."""

    status: str = Field(description="Overall readiness.", examples=["ready", "degraded"])
    service: str = Field(description="Service identifier.", examples=["apextrace"])
    version: str = Field(description="Running application version.", examples=["0.1.0"])
    checks: list[ReadinessCheck] = Field(description="Per-dependency results.")
