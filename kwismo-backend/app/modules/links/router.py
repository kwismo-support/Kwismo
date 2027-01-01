"""Routes de protection des liens."""

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import require_roles
from app.core.schemas import AUTH_RESPONSES, Message, Page
from app.core.security import CurrentUser, get_current_user
from app.modules.links import service
from app.modules.links.schemas import FeedSyncOut, LinkCheckIn, LinkCheckOut, LinkRuleIn, LinkRuleOut

router = APIRouter(tags=["Link protection"])
admin = Depends(require_roles("super_admin", "admin"))


@router.post("/links/check", response_model=LinkCheckOut, responses=AUTH_RESPONSES,
             summary="Analyser un lien avant de l'ouvrir / Check a link before opening it")
async def check_link(payload: LinkCheckIn, user: CurrentUser = Depends(get_current_user)):
    """Niveau safe / suspicious / dangerous. « safe » signifie « aucun signal », pas une garantie."""
    return await service.check_url(payload.url)


@router.get("/admin/link-rules", response_model=Page[LinkRuleOut], responses=AUTH_RESPONSES,
            summary="[Admin] Règles de domaines")
async def list_rules(page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100),
                     q: str | None = None, type: str | None = Query(None, pattern="^(block|allow)$"),
                     user: CurrentUser = admin):
    items, total = await service.list_rules(page, page_size, q, type)
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("/admin/link-rules", response_model=LinkRuleOut, status_code=status.HTTP_201_CREATED,
             responses=AUTH_RESPONSES, summary="[Admin] Bloquer ou autoriser un domaine")
async def add_rule(payload: LinkRuleIn, user: CurrentUser = admin):
    return await service.add_rule(payload.domain, payload.type, payload.note)


@router.delete("/admin/link-rules/{rule_id}", response_model=Message, responses=AUTH_RESPONSES,
               summary="[Admin] Supprimer une règle")
async def delete_rule(rule_id: str, user: CurrentUser = admin):
    await service.delete_rule(rule_id)
    return Message(message_fr="Règle supprimée.", message_en="Rule deleted.")


@router.post("/admin/link-rules/sync-feeds", response_model=FeedSyncOut, responses=AUTH_RESPONSES,
             summary="[Admin] Importer les flux publics de domaines malveillants")
async def sync_feeds(user: CurrentUser = admin):
    return await service.sync_feeds()
