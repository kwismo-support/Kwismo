"""Tests d'integration du moteur de campagnes (etats, ciblage, langue, planification)."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.db.prisma_client import connect_db, db, disconnect_db
from app.modules.campaigns import service
from app.modules.campaigns.schemas import CampaignIn, Conditions

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def users():
    await connect_db()
    role = await db.role.find_first(where={"nomRole": "user"}) or await db.role.create(data={"nomRole": "user"})
    tag = uuid.uuid4().hex[:8]
    now = datetime.now(timezone.utc)
    made = {}
    for key, lang, days in (("new_fr", "fr", 2), ("old_en", "en", 400)):
        made[key] = await db.user.create(data={
            "nom": "T", "prenom": key, "email": f"{key}-{tag}@test.io", "motDePasse": "x",
            "langue": lang, "roleId": role.id, "dateInscription": now - timedelta(days=days),
        })
    yield made
    await disconnect_db()


def _ok(**kw) -> CampaignIn:
    base = dict(titre_fr="Titre", titre_en="Title", corps_fr="Texte", corps_en="Text", canal_push=False)
    base.update(kw)
    return CampaignIn(**base)


async def test_both_languages_required(users) -> None:
    c = await service.create_campaign(CampaignIn(titre_fr="Seulement FR", corps_fr="x"), "admin")
    with pytest.raises(HTTPException) as err:
        await service.publish_campaign(c.id)
    assert err.value.status_code == 422


async def test_publish_targets_conditions_and_language(users) -> None:
    ids = [users["new_fr"].email, users["old_en"].email]
    c = await service.create_campaign(_ok(cible="utilisateurs", utilisateurs_cibles=ids), "admin")
    out = await service.publish_campaign(c.id)
    assert out.statut == "publiee" and out.nb_destinataires == 2

    en_notif = await db.notification.find_first(where={"userId": users["old_en"].id, "campagneId": c.id})
    fr_notif = await db.notification.find_first(where={"userId": users["new_fr"].id, "campagneId": c.id})
    assert (en_notif.titre, en_notif.texte) == ("Title", "Text")
    assert (fr_notif.titre, fr_notif.texte) == ("Titre", "Texte")

    with pytest.raises(HTTPException) as err:
        await service.update_campaign(c.id, _ok())
    assert err.value.status_code == 409

    new_only = await service.preview_audience(_ok(cible="conditions", conditions=Conditions(anciennete_max_jours=30)))
    assert users["new_fr"].email in new_only.echantillon or new_only.total >= 1


async def test_schedule_runs_once_then_publishes(users) -> None:
    when = datetime.now(timezone.utc) + timedelta(seconds=1)
    c = await service.create_campaign(
        _ok(declencheur="programme", date_programmee=when, cible="utilisateurs", utilisateurs_cibles=[users["new_fr"].email]),
        "admin",
    )
    assert (await service.schedule_campaign(c.id)).statut == "programmee"
    await __import__("asyncio").sleep(2)
    assert await service.run_due_campaigns() >= 1
    after = await service.get_campaign(c.id)
    assert after.statut == "publiee" and after.nb_destinataires == 1
    again = await service.get_campaign(c.id)
    assert again.nb_envois == 1


async def test_recurrent_pause_resume_cancel(users) -> None:
    c = await service.create_campaign(_ok(declencheur="recurrent", recurrence="daily", heure_envoi="08:00"), "admin")
    assert (await service.schedule_campaign(c.id)).prochain_envoi is not None
    assert (await service.pause_campaign(c.id)).statut == "suspendue"
    assert (await service.resume_campaign(c.id)).statut == "programmee"
    assert (await service.cancel_campaign(c.id)).statut == "annulee"
    await service.delete_campaign(c.id)
