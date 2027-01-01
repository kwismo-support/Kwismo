"""Schemas Pydantic du module notifications. / Pydantic schemas for the notifications module."""

from datetime import datetime

from pydantic import BaseModel, Field


class NotificationOut(BaseModel):
    id: str
    texte: str = Field(..., examples=["Appel suspect détecté de +237690000005."])
    lu: bool = False
    date: datetime
    titre: str | None = None
    categorie: str = "system"
    route: str | None = None
    image_url: str | None = None
    video_url: str | None = None
    lien_url: str | None = None
    lien_label: str | None = None


class PendingLocalOut(BaseModel):
    """Notification a afficher par le relais natif (telephone sans push)."""

    id: str
    titre: str | None = None
    texte: str
    route: str | None = None
    categorie: str = "system"
    push_delivered: bool = Field(False, description="True si un push a deja ete envoye pour cette notification.")
