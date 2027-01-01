"""Protection des liens : heuristiques, nettoyage, flux, routes (sans base ni reseau)."""

import pytest

from app.modules.links import service
from app.modules.links.heuristics import analyze, registrable_domain, strip_url


@pytest.mark.parametrize("url,level", [
    ("https://www.google.com/search?q=x", "safe"),
    ("https://kwismo.com/a", "safe"),
    ("https://mtn.cm/momo", "safe"),
    ("https://orange.cm/", "safe"),
    ("https://example.org/about", "safe"),
    ("https://orange-money-cm-gain.top/verify/otp", "dangerous"),
    ("https://momo-mtn-bonus.xyz/claim", "dangerous"),
    ("https://paypa1-secure-login.com/account", "dangerous"),
    ("javascript:alert(1)", "dangerous"),
    ("https://orangemoney-cm.com/login", "suspicious"),
    ("http://192.168.4.4/login", "suspicious"),
])
def test_levels(url: str, level: str) -> None:
    assert analyze(url).level == level, analyze(url)


def test_no_false_positive_on_common_words() -> None:
    for url in ("https://orangeville.ca/", "https://microwave.com/", "https://waves.com/x", "https://cuba-travel.com"):
        assert analyze(url).level == "safe", url


def test_strip_url_removes_query_and_fragment() -> None:
    assert strip_url("HTTPS://Ex.com/Path?token=secret#frag") == "https://ex.com/Path"
    assert strip_url("pas une url") == ""
    assert "secret" not in strip_url("https://a.b/c?token=secret")


def test_registrable_domain() -> None:
    assert registrable_domain("a.b.example.co.uk") == "example.co.uk"
    assert registrable_domain("www.orange.cm") == "orange.cm"
    assert registrable_domain("1.2.3.4") == "1.2.3.4"


def test_brand_real_domain_never_flagged() -> None:
    a = analyze("https://www.mtn.cm/momo/login")
    assert a.level == "safe" and "brand_lookalike:mtn" not in a.reasons


def test_feed_parsing_skips_ips_and_shared_hosts() -> None:
    text = "# comment\nhttp://evil-bank-login.top/x\nhttp://1.2.3.4/a\nhttps://user.github.io/p\nhttps://a.b.evil.xyz/z?x=1\n"
    assert service.domains_from_feed(text) == {"evil-bank-login.top", "evil.xyz"}


def test_clean_domain() -> None:
    assert service.clean_domain("https://WWW.Evil-Site.top/path") == "evil-site.top"
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        service.clean_domain("not a domain")


def test_routes_require_auth(client) -> None:
    assert client.post("/links/check", json={"url": "https://a.b"}).status_code in (401, 403)
    assert client.get("/admin/link-rules").status_code in (401, 403)
    assert client.post("/admin/link-rules/sync-feeds").status_code in (401, 403)
