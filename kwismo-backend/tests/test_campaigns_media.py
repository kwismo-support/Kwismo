"""Contenu riche des campagnes : liens https, categories « journal »."""

import pytest
from pydantic import ValidationError

from app.modules.campaigns.schemas import CampaignIn
from app.modules.notifications.schemas import NotificationOut


def test_media_links_must_be_https() -> None:
    ok = CampaignIn(image_url="https://cdn.kwismo.com/a.jpg", video_url="https://youtu.be/x", lien_url="https://kwismo.com/blog")
    assert ok.image_url.startswith("https://")
    for field in ("image_url", "video_url", "lien_url"):
        with pytest.raises(ValidationError):
            CampaignIn(**{field: "http://evil.example/x"})
        with pytest.raises(ValidationError):
            CampaignIn(**{field: "javascript:alert(1)"})


def test_empty_media_becomes_none() -> None:
    c = CampaignIn(image_url="  ", video_url="", lien_url=None)
    assert c.image_url is None and c.video_url is None and c.lien_url is None


@pytest.mark.parametrize("cat", ["cybersecurite", "arnaque", "actualite", "mise_a_jour", "conseil", "promotion", "info", "alerte"])
def test_journal_categories_accepted(cat: str) -> None:
    assert CampaignIn(categorie=cat).categorie == cat


def test_unknown_category_rejected() -> None:
    with pytest.raises(ValidationError):
        CampaignIn(categorie="spam")


def test_notification_out_carries_media() -> None:
    from datetime import datetime
    n = NotificationOut(id="1", texte="x", date=datetime.now(), image_url="https://a.b/c.png", lien_url="https://a.b", lien_label="Lire")
    assert n.image_url and n.lien_label == "Lire"
