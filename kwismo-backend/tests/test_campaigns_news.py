"""Import d'actualite cybersecurite : parsing, brouillons, reformulation IA, garde SSRF."""

import pytest

from app.modules.campaigns import news
from app.modules.campaigns.schemas import CampaignIn

RSS = """<?xml version="1.0"?><rss xmlns:media="http://search.yahoo.com/mrss/" version="2.0"><channel>
<item><title>Vague d'arnaques Mobile Money au Cameroun - Jeune Afrique</title><link>https://example.com/a1</link>
<description>&lt;a href="x"&gt;Des faux agents demandent des codes.&lt;/a&gt;</description><source url="https://ja.com">Jeune Afrique</source>
<media:content url="https://cdn.example.com/i.jpg"/></item>
<item><title>Lien non sécurisé</title><link>http://example.com/bad</link></item>
<item><title>Sans source - Exemple Media</title><link>https://example.com/a2</link><description></description></item>
</channel></rss>"""


def test_parse_rss_extracts_clean_items() -> None:
    items = news.parse_rss(RSS, "fr")
    assert len(items) == 2  # l'item http:// est ecarte
    first = items[0]
    assert first.title == "Vague d'arnaques Mobile Money au Cameroun"
    assert first.source == "Jeune Afrique" and first.image == "https://cdn.example.com/i.jpg"
    assert first.summary == "Des faux agents demandent des codes."
    assert items[1].source == "Exemple Media" and items[1].title == "Sans source"


def test_parse_rss_rejects_xml_entities_and_garbage() -> None:
    assert news.parse_rss('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss/>', "fr") == []
    assert news.parse_rss("not xml", "fr") == []


def test_template_draft_is_valid_campaign_in_both_languages() -> None:
    item = news.parse_rss(RSS, "fr")[0]
    draft = news.template_draft(item, "cameroon")
    assert "au Cameroun" in draft["corps_fr"] and "in Cameroon" in draft["corps_en"]
    assert "Jeune Afrique" in draft["corps_fr"]
    c = CampaignIn(**draft, categorie=news.pick_category(item), lien_url=item.link)
    assert c.categorie == "arnaque" and len(c.titre_fr) <= 120 and len(c.corps_en) <= 1000


def test_clean_text_truncates_on_word_boundary() -> None:
    out = news.clean_text("mot " * 200, 50)
    assert len(out) <= 51 and out.endswith("…")


def test_parse_ai_json_validates_shape() -> None:
    ok = news.parse_ai_json('Voici : {"titre_fr":"A","titre_en":"B","corps_fr":"C","corps_en":"D"} merci')
    assert ok == {"titre_fr": "A", "titre_en": "B", "corps_fr": "C", "corps_en": "D"}
    assert news.parse_ai_json('{"titre_fr":"A"}') is None
    assert news.parse_ai_json("rien") is None


def test_interleave_mixes_sources() -> None:
    mk = lambda s, n: [news.NewsItem(f"{s}{i}", f"https://x/{s}{i}", "", s, "en") for i in range(n)]
    out = news.interleave([mk("a", 3), mk("b", 1)])
    assert [i.title for i in out] == ["a0", "b0", "a1", "a2"]


def test_ssrf_guard_blocks_private_and_non_https() -> None:
    for url in ("http://example.com", "https://127.0.0.1/x", "https://localhost/x", "https://169.254.169.254/",
                "https://10.0.0.5/", "ftp://example.com", "https://"):
        assert news.is_public_https(url) is False


@pytest.mark.asyncio
async def test_ai_rewrite_returns_none_without_key(monkeypatch) -> None:
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "", raising=False)
    item = news.parse_rss(RSS, "fr")[0]
    assert await news.ai_rewrite(item, "world") is None


def test_import_route_requires_admin(client) -> None:
    assert client.post("/admin/campaigns/import-news", json={"scope": "cameroon"}).status_code in (401, 403)
