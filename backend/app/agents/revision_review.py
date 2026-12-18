"""Advisory review of exact stored changes. It never mutates project content."""
from pydantic import BaseModel, Field


class ImpactReview(BaseModel):
    summary: str
    risks: list[str] = Field(max_length=15)
    approvals: list[str] = Field(max_length=15)
