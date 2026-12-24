"""Resolution de l'audience d'une campagne. / Campaign audience resolution."""

import json
from datetime import datetime, timedelta, timezone

from app.db.prisma_client import db


def _loads(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


async def resolve_users(campaign) -> list:
    """Retourne les utilisateurs (role user, compte actif) vises par la campagne."""
    where: dict = {"statut": "active", "role": {"is": {"nomRole": "user"}}}

    if campaign.cible == "utilisateurs":
        ids = [str(x).strip() for x in _loads(campaign.utilisateursCibles, []) if str(x).strip()]
        if not ids:
            return []
        where["OR"] = [{"id": {"in": ids}}, {"email": {"in": [i.lower() for i in ids]}}]

    elif campaign.cible == "conditions":
        cond = _loads(campaign.conditions, {})
        now = datetime.now(timezone.utc)
        date_filter: dict = {}
        if cond.get("anciennete_min_jours") is not None:
            date_filter["lte"] = now - timedelta(days=int(cond["anciennete_min_jours"]))
        if cond.get("anciennete_max_jours") is not None:
            date_filter["gte"] = now - timedelta(days=int(cond["anciennete_max_jours"]))
        if date_filter:
            where["dateInscription"] = date_filter
        if cond.get("langue") in ("fr", "en"):
            where["langue"] = cond["langue"]
        if cond.get("avec_numero_protege") is True:
            where["phones"] = {"some": {}}
        elif cond.get("avec_numero_protege") is False:
            where["phones"] = {"none": {}}

    return await db.user.find_many(where=where)
