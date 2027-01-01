"""Schemas du module de protection des liens."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class LinkCheckIn(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048, description="Lien a verifier (la requete ?... est ignoree).")


class LinkCheckOut(BaseModel):
    level: Literal["safe", "suspicious", "dangerous"]
    score: int = Field(..., ge=0, le=100)
    reasons: list[str] = Field(default_factory=list, description="Codes de raison (ex: brand_lookalike:orange).")
    domain: str = ""
    final_domain: str | None = Field(None, description="Domaine final apres depliage d'un lien raccourci.")


class LinkRuleIn(BaseModel):
    domain: str = Field(..., min_length=3, max_length=253, examples=["orange-money-gain.top"])
    type: Literal["block", "allow"] = "block"
    note: str | None = Field(None, max_length=200)


class LinkRuleOut(BaseModel):
    id: str
    domain: str
    type: str
    source: str
    note: str | None = None
    created_at: datetime


class FeedSyncOut(BaseModel):
    added: int
    skipped: int
    sources: list[str]
