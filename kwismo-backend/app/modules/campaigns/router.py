"""Routes admin des campagnes + jetons push utilisateur. / Admin campaign routes + user push tokens."""

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import require_roles
from app.core.schemas import AUTH_RESPONSES, Message, Page
from app.modules.campaigns import service
from app.modules.campaigns.schemas import NewsImportIn, NewsImportOut, AudiencePreview, CampaignIn, CampaignOut, CampaignStats, PushTokenIn

router = APIRouter(tags=["Campaigns"])
ADMIN = ("super_admin", "admin")


@router.get("/admin/campaigns", response_model=Page[CampaignOut], responses=AUTH_RESPONSES,
            summary="[Admin] Lister les campagnes / List campaigns")
async def list_campaigns(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    statut: str | None = None, categorie: str | None = None, q: str | None = None,
    user=Depends(require_roles(*ADMIN)),
):
    return await service.list_campaigns(page, page_size, statut, categorie, q)


@router.post("/admin/campaigns", response_model=CampaignOut, status_code=status.HTTP_201_CREATED,
             responses=AUTH_RESPONSES, summary="[Admin] Créer une campagne (brouillon) / Create a campaign (draft)")
async def create_campaign(payload: CampaignIn, user=Depends(require_roles(*ADMIN))):
    return await service.create_campaign(payload, user.id)


@router.post("/admin/campaigns/audience-preview", response_model=AudiencePreview, responses=AUTH_RESPONSES,
             summary="[Admin] Aperçu de l'audience ciblée / Audience preview")
async def audience_preview(payload: CampaignIn, user=Depends(require_roles(*ADMIN))):
    return await service.preview_audience(payload)


@router.post("/admin/campaigns/import-news", response_model=NewsImportOut, responses=AUTH_RESPONSES,
             summary="[Admin] Importer l'actualité cybersécurité en brouillons / Import cyber news as drafts")
async def import_news(payload: NewsImportIn, user=Depends(require_roles(*ADMIN))):
    return await service.import_news(payload.scope, payload.limit, user.id)


@router.get("/admin/campaigns/{campaign_id}", response_model=CampaignOut, responses=AUTH_RESPONSES,
            summary="[Admin] Détail d'une campagne / Campaign detail")
async def get_campaign(campaign_id: str, user=Depends(require_roles(*ADMIN))):
    return await service.get_campaign(campaign_id)


@router.put("/admin/campaigns/{campaign_id}", response_model=CampaignOut, responses=AUTH_RESPONSES,
            summary="[Admin] Modifier une campagne / Update a campaign")
async def update_campaign(campaign_id: str, payload: CampaignIn, user=Depends(require_roles(*ADMIN))):
    return await service.update_campaign(campaign_id, payload)


@router.delete("/admin/campaigns/{campaign_id}", response_model=Message, responses=AUTH_RESPONSES,
               summary="[Admin] Supprimer une campagne / Delete a campaign")
async def delete_campaign(campaign_id: str, user=Depends(require_roles(*ADMIN))):
    await service.delete_campaign(campaign_id)
    return Message(message="Campagne supprimée.")


@router.get("/admin/campaigns/{campaign_id}/stats", response_model=CampaignStats, responses=AUTH_RESPONSES,
            summary="[Admin] Statistiques d'une campagne / Campaign stats")
async def campaign_stats(campaign_id: str, user=Depends(require_roles(*ADMIN))):
    return await service.campaign_stats(campaign_id)


def _action(path: str, fn, summary: str):
    @router.post(f"/admin/campaigns/{{campaign_id}}/{path}", response_model=CampaignOut,
                 responses=AUTH_RESPONSES, summary=summary, name=f"campaign_{path}")
    async def _handler(campaign_id: str, user=Depends(require_roles(*ADMIN))):
        return await fn(campaign_id)
    return _handler


_action("publish", service.publish_campaign, "[Admin] Publier maintenant / Publish now")
_action("schedule", service.schedule_campaign, "[Admin] Programmer / Schedule")
_action("pause", service.pause_campaign, "[Admin] Suspendre / Pause")
_action("resume", service.resume_campaign, "[Admin] Reprendre / Resume")
_action("cancel", service.cancel_campaign, "[Admin] Annuler / Cancel")
_action("archive", service.archive_campaign, "[Admin] Archiver / Archive")


@router.post("/admin/campaigns/{campaign_id}/duplicate", response_model=CampaignOut, responses=AUTH_RESPONSES,
             summary="[Admin] Dupliquer / Duplicate")
async def duplicate_campaign(campaign_id: str, user=Depends(require_roles(*ADMIN))):
    return await service.duplicate_campaign(campaign_id, user.id)


@router.post("/admin/campaigns/{campaign_id}/test", response_model=dict, responses=AUTH_RESPONSES,
             summary="[Admin] Envoyer un test à moi-même / Send a test to myself")
async def send_test(campaign_id: str, user=Depends(require_roles(*ADMIN))):
    return await service.send_test(campaign_id, user.id)


# ---------------------------------------------------------------------------
# Utilisateur (mobile) : jeton push
# ---------------------------------------------------------------------------

@router.post("/notifications/push-token", response_model=Message, responses=AUTH_RESPONSES,
             summary="Enregistrer le jeton push de l'appareil / Register device push token")
async def register_push_token(payload: PushTokenIn, user=Depends(require_roles("user", "partner"))):
    await service.register_push_token(user.id, payload.token, payload.plateforme)
    return Message(message="Jeton enregistré.")


@router.delete("/notifications/push-token", response_model=Message, responses=AUTH_RESPONSES,
               summary="Retirer le jeton push / Unregister push token")
async def unregister_push_token(token: str = Query(..., min_length=10), user=Depends(require_roles("user", "partner"))):
    await service.unregister_push_token(user.id, token)
    return Message(message="Jeton retiré.")
