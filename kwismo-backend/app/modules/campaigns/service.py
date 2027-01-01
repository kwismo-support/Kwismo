"""Logique metier des campagnes de notifications. / Notification campaigns business logic.

Etats / States :
  brouillon  -> modifiable, jamais envoye
  programmee -> en attente de sa (prochaine) execution
  en_cours   -> execution en cours (verrou anti-doublon)
  publiee    -> envoyee (campagnes ponctuelles terminees)
  suspendue  -> en pause (reprise possible)
  annulee    -> abandonnee
  archivee   -> rangee
"""

import json
import logging
from datetime import datetime, timezone

import httpx
from fastapi import HTTPException, status

from app.core.schemas import Page
from app.db.prisma_client import db
from app.modules.campaigns.audience import resolve_users
from app.modules.campaigns.schedule import as_utc, compute_next
from app.modules.campaigns.schemas import (
    AudiencePreview,
    CampaignIn,
    CampaignOut,
    CampaignStats,
    Conditions,
)

logger = logging.getLogger("kwismo.backend")

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
EDITABLE = {"brouillon", "suspendue", "programmee"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _err(code: int, fr: str, en: str) -> HTTPException:
    return HTTPException(status_code=code, detail=f"{fr} / {en}")


# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------

def _loads(raw: str | None, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _out(c) -> CampaignOut:
    cond = _loads(c.conditions, None)
    days = [int(x) for x in (c.joursSemaine or "").split(",") if x.strip().isdigit()]
    return CampaignOut(
        id=c.id,
        titre_fr=c.titreFr, titre_en=c.titreEn, corps_fr=c.corpsFr, corps_en=c.corpsEn,
        categorie=c.categorie, route=c.route,
        image_url=c.imageUrl, video_url=c.videoUrl, lien_url=c.lienUrl,
        lien_label_fr=c.lienLabelFr, lien_label_en=c.lienLabelEn,
        declencheur=c.declencheur, date_programmee=c.dateProgrammee, recurrence=c.recurrence,
        heure_envoi=c.heureEnvoi, jours_semaine=days, jour_du_mois=c.jourDuMois,
        date_debut=c.dateDebut, date_fin=c.dateFin,
        cible=c.cible, conditions=Conditions(**cond) if cond else None,
        utilisateurs_cibles=_loads(c.utilisateursCibles, []),
        canal_push=c.canalPush, canal_in_app=c.canalInApp,
        statut=c.statut, prochain_envoi=c.prochainEnvoi, dernier_envoi=c.dernierEnvoi,
        nb_envois=c.nbEnvois, nb_destinataires=c.nbDestinataires, cree_par=c.creePar,
        created_at=c.createdAt, updated_at=c.updatedAt,
    )


def _data(p: CampaignIn) -> dict:
    return {
        "titreFr": p.titre_fr.strip(), "titreEn": p.titre_en.strip(),
        "corpsFr": p.corps_fr.strip(), "corpsEn": p.corps_en.strip(),
        "categorie": p.categorie, "route": (p.route or None),
        "imageUrl": p.image_url, "videoUrl": p.video_url, "lienUrl": p.lien_url,
        "lienLabelFr": (p.lien_label_fr or "").strip() or None, "lienLabelEn": (p.lien_label_en or "").strip() or None,
        "declencheur": p.declencheur,
        "dateProgrammee": as_utc(p.date_programmee), "recurrence": p.recurrence,
        "heureEnvoi": p.heure_envoi,
        "joursSemaine": ",".join(str(d) for d in sorted(set(p.jours_semaine))) or None,
        "jourDuMois": p.jour_du_mois,
        "dateDebut": as_utc(p.date_debut), "dateFin": as_utc(p.date_fin),
        "cible": p.cible,
        "conditions": json.dumps(p.conditions.model_dump(exclude_none=True)) if p.conditions else None,
        "utilisateursCibles": json.dumps(p.utilisateurs_cibles) if p.utilisateurs_cibles else None,
        "canalPush": p.canal_push, "canalInApp": p.canal_in_app,
    }


async def _get(campaign_id: str):
    c = await db.campaign.find_unique(where={"id": campaign_id})
    if not c:
        raise _err(404, "Campagne introuvable.", "Campaign not found.")
    return c


def _next_for(c, after: datetime | None = None) -> datetime | None:
    return compute_next(
        c.declencheur, after or _now(), c.dateProgrammee, c.recurrence, c.heureEnvoi,
        c.joursSemaine, c.jourDuMois, c.dateDebut, c.dateFin,
    )


def _validate_ready(c) -> None:
    """Une campagne ne peut etre envoyee/planifiee que si tout est renseigne dans les deux langues."""
    missing = [n for n, v in (("titre FR", c.titreFr), ("titre EN", c.titreEn), ("texte FR", c.corpsFr), ("texte EN", c.corpsEn)) if not (v or "").strip()]
    if missing:
        raise _err(422, f"Champs obligatoires manquants : {', '.join(missing)}.", f"Missing required fields: {', '.join(missing)}.")
    if not (c.canalPush or c.canalInApp):
        raise _err(422, "Choisissez au moins un canal (push ou in-app).", "Pick at least one channel (push or in-app).")
    if c.cible == "utilisateurs" and not _loads(c.utilisateursCibles, []):
        raise _err(422, "Aucun utilisateur cible.", "No target user.")
    if c.declencheur == "programme" and not c.dateProgrammee:
        raise _err(422, "Date de programmation requise.", "Schedule date required.")
    if c.declencheur == "recurrent":
        if not c.recurrence or not c.heureEnvoi:
            raise _err(422, "Récurrence et heure requises.", "Recurrence and time are required.")
        if c.recurrence == "weekly" and not c.joursSemaine:
            raise _err(422, "Choisissez au moins un jour de la semaine.", "Pick at least one weekday.")
        if c.recurrence == "monthly" and not c.jourDuMois:
            raise _err(422, "Jour du mois requis.", "Day of month required.")


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

async def list_campaigns(page: int, page_size: int, statut: str | None, categorie: str | None, q: str | None) -> Page[CampaignOut]:
    where: dict = {}
    if statut:
        where["statut"] = statut
    else:
        where["statut"] = {"not": "archivee"}
    if categorie:
        where["categorie"] = categorie
    if q:
        where["OR"] = [{"titreFr": {"contains": q}}, {"titreEn": {"contains": q}}]
    total = await db.campaign.count(where=where)
    rows = await db.campaign.find_many(where=where, order={"createdAt": "desc"}, skip=(page - 1) * page_size, take=page_size)
    return Page(items=[_out(r) for r in rows], total=total, page=page, page_size=page_size)


async def get_campaign(campaign_id: str) -> CampaignOut:
    return _out(await _get(campaign_id))


async def create_campaign(payload: CampaignIn, admin_id: str) -> CampaignOut:
    c = await db.campaign.create(data={**_data(payload), "statut": "brouillon", "creePar": admin_id})
    return _out(c)


async def update_campaign(campaign_id: str, payload: CampaignIn) -> CampaignOut:
    c = await _get(campaign_id)
    if c.statut not in EDITABLE:
        raise _err(409, "Cette campagne n'est plus modifiable.", "This campaign can no longer be edited.")
    updated = await db.campaign.update(where={"id": campaign_id}, data=_data(payload))
    if updated.statut == "programmee":
        nxt = _next_for(updated)
        updated = await db.campaign.update(where={"id": campaign_id}, data={"prochainEnvoi": nxt})
    return _out(updated)


async def delete_campaign(campaign_id: str) -> None:
    c = await _get(campaign_id)
    if c.statut not in {"brouillon", "annulee", "archivee"}:
        raise _err(409, "Annulez ou archivez la campagne avant de la supprimer.", "Cancel or archive the campaign before deleting it.")
    await db.campaign.delete(where={"id": campaign_id})


async def duplicate_campaign(campaign_id: str, admin_id: str) -> CampaignOut:
    c = await _get(campaign_id)
    copy = await db.campaign.create(data={
        "titreFr": c.titreFr + " (copie)", "titreEn": c.titreEn + " (copy)",
        "corpsFr": c.corpsFr, "corpsEn": c.corpsEn, "categorie": c.categorie, "route": c.route,
        "imageUrl": c.imageUrl, "videoUrl": c.videoUrl, "lienUrl": c.lienUrl,
        "lienLabelFr": c.lienLabelFr, "lienLabelEn": c.lienLabelEn,
        "declencheur": c.declencheur, "dateProgrammee": None, "recurrence": c.recurrence,
        "heureEnvoi": c.heureEnvoi, "joursSemaine": c.joursSemaine, "jourDuMois": c.jourDuMois,
        "cible": c.cible, "conditions": c.conditions, "utilisateursCibles": c.utilisateursCibles,
        "canalPush": c.canalPush, "canalInApp": c.canalInApp, "statut": "brouillon", "creePar": admin_id,
    })
    return _out(copy)


# ---------------------------------------------------------------------------
# Transitions d'etat
# ---------------------------------------------------------------------------

async def schedule_campaign(campaign_id: str) -> CampaignOut:
    c = await _get(campaign_id)
    if c.statut not in {"brouillon", "suspendue"}:
        raise _err(409, "Seule une campagne en brouillon ou suspendue peut être programmée.", "Only a draft or paused campaign can be scheduled.")
    if c.declencheur == "manuel":
        raise _err(422, "Une campagne manuelle s'envoie directement (bouton Publier).", "A manual campaign is sent directly (Publish button).")
    _validate_ready(c)
    nxt = _next_for(c)
    if nxt is None:
        raise _err(422, "Aucune date d'envoi future : vérifiez la date, l'heure et la période.", "No future send date: check date, time and period.")
    return _out(await db.campaign.update(where={"id": campaign_id}, data={"statut": "programmee", "prochainEnvoi": nxt}))


async def pause_campaign(campaign_id: str) -> CampaignOut:
    c = await _get(campaign_id)
    if c.statut != "programmee":
        raise _err(409, "Seule une campagne programmée peut être suspendue.", "Only a scheduled campaign can be paused.")
    return _out(await db.campaign.update(where={"id": campaign_id}, data={"statut": "suspendue"}))


async def resume_campaign(campaign_id: str) -> CampaignOut:
    c = await _get(campaign_id)
    if c.statut != "suspendue":
        raise _err(409, "Seule une campagne suspendue peut être reprise.", "Only a paused campaign can be resumed.")
    return await schedule_campaign(campaign_id)


async def cancel_campaign(campaign_id: str) -> CampaignOut:
    c = await _get(campaign_id)
    if c.statut not in {"brouillon", "programmee", "suspendue"}:
        raise _err(409, "Cette campagne ne peut plus être annulée.", "This campaign can no longer be cancelled.")
    return _out(await db.campaign.update(where={"id": campaign_id}, data={"statut": "annulee", "prochainEnvoi": None}))


async def archive_campaign(campaign_id: str) -> CampaignOut:
    c = await _get(campaign_id)
    if c.statut not in {"publiee", "annulee"}:
        raise _err(409, "Seule une campagne publiée ou annulée peut être archivée.", "Only a published or cancelled campaign can be archived.")
    return _out(await db.campaign.update(where={"id": campaign_id}, data={"statut": "archivee"}))


async def publish_campaign(campaign_id: str) -> CampaignOut:
    """Envoi immediat. / Immediate send."""
    c = await _get(campaign_id)
    if c.statut not in {"brouillon", "programmee", "suspendue"}:
        raise _err(409, "Cette campagne ne peut plus être publiée.", "This campaign can no longer be published.")
    _validate_ready(c)
    claimed = await db.campaign.update_many(where={"id": campaign_id, "statut": c.statut}, data={"statut": "en_cours"})
    if not claimed:
        raise _err(409, "Campagne déjà en cours d'envoi.", "Campaign is already being sent.")
    c.statut = "en_cours"
    await execute(c, was_status=None, keep_schedule=c.declencheur != "manuel")
    return _out(await _get(campaign_id))


# ---------------------------------------------------------------------------
# Audience & stats
# ---------------------------------------------------------------------------

async def preview_audience(payload: CampaignIn) -> AudiencePreview:
    class _Tmp:  # reutilise resolve_users sans enregistrer
        cible = payload.cible
        conditions = json.dumps(payload.conditions.model_dump(exclude_none=True)) if payload.conditions else None
        utilisateursCibles = json.dumps(payload.utilisateurs_cibles)

    users = await resolve_users(_Tmp)
    return AudiencePreview(total=len(users), echantillon=[u.email for u in users[:5]])


async def campaign_stats(campaign_id: str) -> CampaignStats:
    c = await _get(campaign_id)
    deliveries = await db.campaigndelivery.find_many(where={"campaignId": campaign_id})
    users = {d.userId for d in deliveries}
    notif_ids = [d.notificationId for d in deliveries if d.notificationId]
    lues = await db.notification.count(where={"campagneId": campaign_id, "lu": True}) if notif_ids else 0
    total_notifs = len(notif_ids)
    return CampaignStats(
        campagne_id=campaign_id, nb_envois=c.nbEnvois, destinataires_uniques=len(users),
        notifications_lues=lues, taux_lecture=round(lues / total_notifs, 3) if total_notifs else 0.0,
        push_envoyes=sum(1 for d in deliveries if d.pushStatut == "envoye"),
        push_echecs=sum(1 for d in deliveries if d.pushStatut == "echec"),
        dernier_envoi=c.dernierEnvoi,
    )


async def send_test(campaign_id: str, admin_id: str) -> dict:
    """Envoie la campagne uniquement a l'administrateur connecte (verification du rendu)."""
    c = await _get(campaign_id)
    _validate_ready(c)
    admin = await db.user.find_unique(where={"id": admin_id})
    if not admin:
        raise _err(404, "Utilisateur introuvable.", "User not found.")
    sent = await _deliver_to(c, [admin], occurrence=f"test-{_now().isoformat()}")
    return {"destinataires": sent}


# ---------------------------------------------------------------------------
# Moteur d'envoi
# ---------------------------------------------------------------------------

async def _deliver_to(c, users: list, occurrence: str) -> int:
    messages: list[dict] = []
    token_owner: dict[str, str] = {}
    delivered = 0

    for u in users:
        english = (u.langue or "fr") == "en"
        titre = c.titreEn if english else c.titreFr
        corps = c.corpsEn if english else c.corpsFr
        try:
            notif_id = None
            if c.canalInApp:
                n = await db.notification.create(data={
                    "userId": u.id, "texte": corps, "titre": titre, "categorie": c.categorie,
                    "route": c.route, "campagneId": c.id, "lu": False,
                    "imageUrl": c.imageUrl, "videoUrl": c.videoUrl, "lienUrl": c.lienUrl,
                    "lienLabel": (c.lienLabelEn if english else c.lienLabelFr),
                })
                notif_id = n.id
            await db.campaigndelivery.create(data={
                "campaignId": c.id, "userId": u.id, "occurrenceKey": occurrence, "notificationId": notif_id,
            })
        except Exception as exc:  # doublon (unique) ou erreur ponctuelle : on passe au suivant
            logger.info("Livraison ignoree pour %s (%s) : %s", u.id, c.id, exc)
            continue
        delivered += 1
        if c.canalPush:
            tokens = await db.pushtoken.find_many(where={"userId": u.id, "actif": True})
            for t in tokens:
                token_owner[t.token] = u.id
                messages.append({
                    "to": t.token, "title": titre, "body": corps, "sound": "default",
                    "channelId": "default", "priority": "high",
                    "data": {"route": c.route, "campagneId": c.id, "notificationId": notif_id},
                })

    if messages:
        await _send_push(c.id, occurrence, messages, token_owner)
    return delivered


async def _send_push(campaign_id: str, occurrence: str, messages: list[dict], token_owner: dict[str, str]) -> None:
    async with httpx.AsyncClient(timeout=20) as client:
        for i in range(0, len(messages), 100):
            chunk = messages[i:i + 100]
            try:
                resp = await client.post(EXPO_PUSH_URL, json=chunk, headers={"Accept": "application/json"})
                tickets = resp.json().get("data", [])
            except Exception as exc:
                logger.warning("Echec envoi push Expo : %s", exc)
                tickets = [{"status": "error"}] * len(chunk)
            for msg, ticket in zip(chunk, tickets):
                ok = ticket.get("status") == "ok"
                uid = token_owner.get(msg["to"])
                if uid:
                    await db.campaigndelivery.update_many(
                        where={"campaignId": campaign_id, "userId": uid, "occurrenceKey": occurrence},
                        data={"pushStatut": "envoye" if ok else "echec"},
                    )
                if not ok and (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
                    await db.pushtoken.update_many(where={"token": msg["to"]}, data={"actif": False})


async def execute(c, was_status: str | None, keep_schedule: bool = False) -> None:
    """Execute une occurrence (campagne deja verrouillee en `en_cours`)."""
    now = _now()
    occurrence = now.isoformat()
    try:
        users = await resolve_users(c)
        sent = await _deliver_to(c, users, occurrence)
        nxt = None
        if c.declencheur == "recurrent" or keep_schedule:
            nxt = _next_for(c, after=now)
        await db.campaign.update(where={"id": c.id}, data={
            "statut": "programmee" if nxt else "publiee",
            "prochainEnvoi": nxt, "dernierEnvoi": now,
            "nbEnvois": c.nbEnvois + 1, "nbDestinataires": c.nbDestinataires + sent,
        })
        logger.info("Campagne %s envoyee a %s utilisateur(s).", c.id, sent)
    except Exception as exc:
        logger.error("Echec execution campagne %s : %s", c.id, exc)
        await db.campaign.update(where={"id": c.id}, data={"statut": "suspendue"})


async def run_due_campaigns() -> int:
    """Appele par le planificateur : execute toutes les campagnes echues. Retourne le nombre traite."""
    due = await db.campaign.find_many(where={"statut": "programmee", "prochainEnvoi": {"lte": _now()}})
    done = 0
    for c in due:
        claimed = await db.campaign.update_many(
            where={"id": c.id, "statut": "programmee", "prochainEnvoi": c.prochainEnvoi},
            data={"statut": "en_cours"},
        )
        if not claimed:
            continue  # une autre instance l'a prise
        c.statut = "en_cours"
        await execute(c, was_status="programmee")
        done += 1
    return done


# ---------------------------------------------------------------------------
# Jetons push (cote utilisateur)
# ---------------------------------------------------------------------------

async def register_push_token(user_id: str, token: str, plateforme: str) -> None:
    existing = await db.pushtoken.find_unique(where={"token": token})
    if existing:
        await db.pushtoken.update(where={"token": token}, data={"userId": user_id, "actif": True, "plateforme": plateforme})
    else:
        await db.pushtoken.create(data={"userId": user_id, "token": token, "plateforme": plateforme})


async def unregister_push_token(user_id: str, token: str) -> None:
    await db.pushtoken.update_many(where={"token": token, "userId": user_id}, data={"actif": False})


# ---------------------------------------------------------------------------
# Import d'actualite cybersecurite (brouillons a relire)
# ---------------------------------------------------------------------------

async def import_news(scope: str, limit: int, admin_id: str) -> dict:
    from app.modules.campaigns import news

    if scope not in news.SOURCES:
        raise _err(422, "Portée inconnue (world, africa, cameroon).", "Unknown scope (world, africa, cameroon).")
    items = await news.fetch_items(scope)
    created: list[CampaignOut] = []
    skipped = 0
    used_ai = False
    for item in items:
        if len(created) >= limit:
            break
        if await db.campaign.find_first(where={"lienUrl": item.link}):
            skipped += 1
            continue
        draft = await news.ai_rewrite(item, scope)
        used_ai = used_ai or draft is not None
        draft = draft or news.template_draft(item, scope)
        image = item.image or await news.fetch_cover_image(item.link)
        payload = CampaignIn(
            **draft, categorie=news.pick_category(item), declencheur="manuel", cible="tous",
            image_url=image, lien_url=item.link,
            lien_label_fr="Lire l'article", lien_label_en="Read the article",
        )
        created.append(await create_campaign(payload, admin_id))
    return {"created": created, "skipped": skipped, "used_ai": used_ai}
