"""Schemas Pydantic du module campaigns. / Pydantic schemas for the campaigns module."""

from datetime import datetime
from typing import Literal

from pydantic import field_validator, BaseModel, Field

Categorie = Literal["conseil", "promotion", "info", "alerte", "cybersecurite", "arnaque", "actualite", "mise_a_jour"]
Declencheur = Literal["manuel", "programme", "recurrent"]
Recurrence = Literal["daily", "weekly", "monthly"]
Cible = Literal["tous", "conditions", "utilisateurs"]
Statut = Literal["brouillon", "programmee", "en_cours", "publiee", "suspendue", "annulee", "archivee"]


class Conditions(BaseModel):
    """Conditions de ciblage (toutes optionnelles, cumulatives). / Targeting conditions (all optional, ANDed)."""

    anciennete_min_jours: int | None = Field(None, ge=0, description="Inscrit depuis au moins N jours (ex: fidèles).")
    anciennete_max_jours: int | None = Field(None, ge=0, description="Inscrit depuis au plus N jours (ex: nouveaux clients).")
    langue: Literal["fr", "en"] | None = None
    avec_numero_protege: bool | None = Field(None, description="True: au moins un numéro protégé ; False: aucun.")


class CampaignIn(BaseModel):
    titre_fr: str = Field("", max_length=120)
    titre_en: str = Field("", max_length=120)
    corps_fr: str = Field("", max_length=1000)
    corps_en: str = Field("", max_length=1000)
    categorie: Categorie = "info"
    route: str | None = Field(None, max_length=120, description="Écran ouvert au clic, ex: /(app)/plans")

    # Contenu riche affiché dans la page de détail de la notification (https uniquement).
    image_url: str | None = Field(None, max_length=500)
    video_url: str | None = Field(None, max_length=500, description="Lien vidéo (fichier .mp4, YouTube, etc.) ouvert au clic.")
    lien_url: str | None = Field(None, max_length=500, description="Lien web à consulter.")
    lien_label_fr: str | None = Field(None, max_length=60)
    lien_label_en: str | None = Field(None, max_length=60)

    @field_validator("image_url", "video_url", "lien_url")
    @classmethod
    def _https_only(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if not v:
            return None
        if not v.lower().startswith("https://") or " " in v:
            raise ValueError("Lien https:// valide requis / A valid https:// link is required")
        return v

    declencheur: Declencheur = "manuel"
    date_programmee: datetime | None = None
    recurrence: Recurrence | None = None
    heure_envoi: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    jours_semaine: list[int] = Field(default_factory=list)
    jour_du_mois: int | None = Field(None, ge=1, le=31)
    date_debut: datetime | None = None
    date_fin: datetime | None = None

    cible: Cible = "tous"
    conditions: Conditions | None = None
    utilisateurs_cibles: list[str] = Field(default_factory=list, description="Identifiants ou e-mails.")

    canal_push: bool = True
    canal_in_app: bool = True


class CampaignOut(CampaignIn):
    id: str
    statut: Statut
    prochain_envoi: datetime | None = None
    dernier_envoi: datetime | None = None
    nb_envois: int = 0
    nb_destinataires: int = 0
    cree_par: str | None = None
    created_at: datetime
    updated_at: datetime


class CampaignStats(BaseModel):
    campagne_id: str
    nb_envois: int
    destinataires_uniques: int
    notifications_lues: int
    taux_lecture: float
    push_envoyes: int
    push_echecs: int
    dernier_envoi: datetime | None = None


class AudiencePreview(BaseModel):
    total: int
    echantillon: list[str] = Field(default_factory=list, description="Quelques e-mails (aperçu).")


class PushTokenIn(BaseModel):
    token: str = Field(..., min_length=10, max_length=300)
    plateforme: Literal["android", "ios"] = "android"


class NewsImportIn(BaseModel):
    scope: Literal["world", "africa", "cameroon"] = "cameroon"
    limit: int = Field(5, ge=1, le=10)


class NewsImportOut(BaseModel):
    created: list[CampaignOut]
    skipped: int = 0
    used_ai: bool = False
