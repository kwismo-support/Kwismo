"""Verification de liens : regles admin + heuristiques + depliage des liens raccourcis + flux publics."""

import logging
import re
from urllib.parse import urljoin, urlsplit

import httpx
from fastapi import HTTPException

from app.db.prisma_client import db
from app.modules.campaigns.news import is_public_https
from app.modules.links.heuristics import SHORTENERS, analyze, registrable_domain, strip_url

logger = logging.getLogger("kwismo.backend")

DOMAIN_RE = re.compile(r"^(?=.{3,253}$)([a-z0-9-]{1,63}\.)+[a-z0-9-]{2,63}$")

# Plateformes d'hebergement partagees : on ne bloque jamais le domaine entier a partir d'un flux public.
SHARED_HOSTS = {
    "github.io", "pages.dev", "blogspot.com", "wixsite.com", "weebly.com", "web.app", "firebaseapp.com",
    "herokuapp.com", "vercel.app", "netlify.app", "amazonaws.com", "googleusercontent.com", "appspot.com",
    "workers.dev", "glitch.me", "repl.co", "000webhostapp.com", "wordpress.com", "sites.google.com",
    "drive.google.com", "docs.google.com", "dropbox.com", "onedrive.live.com", "mediafire.com", "t.me",
    "facebook.com", "youtube.com", "google.com", "cloudfront.net", "azurewebsites.net", "r2.dev",
}

FEEDS = {
    "urlhaus": "https://urlhaus.abuse.ch/downloads/text_online/",
    "openphish": "https://openphish.com/feed.txt",
}
MAX_FEED_DOMAINS = 20000


def _err(code: int, fr: str, en: str) -> HTTPException:
    return HTTPException(status_code=code, detail=f"{fr} / {en}")


def clean_domain(value: str) -> str:
    v = (value or "").strip().lower()
    if "//" in v:
        v = urlsplit(v).hostname or ""
    v = v.strip("./")
    if not DOMAIN_RE.match(v):
        raise _err(422, "Domaine invalide.", "Invalid domain.")
    return registrable_domain(v)


async def _rule_for(host: str, domain: str):
    return await db.linkrule.find_first(where={"domain": {"in": list({host, domain})}})


async def expand_short_url(url: str, max_hops: int = 3) -> str | None:
    """Suit les redirections d'un lien raccourci connu (jamais d'autre hote), chaque etape controlee (SSRF)."""
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
            current = url
            for _ in range(max_hops):
                host = (urlsplit(current).hostname or "").lower()
                if registrable_domain(host) not in SHORTENERS or not is_public_https(current.replace("http://", "https://", 1)):
                    return current if current != url else None
                r = await client.get(current.replace("http://", "https://", 1), headers={"User-Agent": "KwismoLinkCheck/1.0"})
                loc = r.headers.get("location")
                if r.status_code not in (301, 302, 303, 307, 308) or not loc:
                    return None
                current = urljoin(current, loc)
            return current if current != url else None
    except Exception:
        return None


async def check_url(raw_url: str) -> dict:
    url = strip_url(raw_url) or raw_url.strip()
    a = analyze(url)
    final_domain = None
    level, score, reasons = a.level, a.score, list(a.reasons)

    if a.domain:
        rule = await _rule_for(a.host, a.domain)
        if rule and rule.type == "allow":
            return {"level": "safe", "score": 0, "reasons": ["allowlisted"], "domain": a.domain, "final_domain": None}
        if rule and rule.type == "block":
            return {"level": "dangerous", "score": 100, "reasons": ["blocklist"], "domain": a.domain, "final_domain": None}

    if a.domain in SHORTENERS:
        target = await expand_short_url(url)
        if target:
            b = analyze(strip_url(target) or target)
            final_domain = b.domain or None
            if b.domain:
                rule = await _rule_for(b.host, b.domain)
                if rule and rule.type == "block":
                    return {"level": "dangerous", "score": 100, "reasons": ["shortener", "blocklist"],
                            "domain": a.domain, "final_domain": final_domain}
            if b.score > score:
                score, reasons = b.score, ["shortener"] + [r for r in b.reasons if r != "shortener"]
                level = "dangerous" if score >= 70 else "suspicious" if score >= 35 else "safe"

    return {"level": level, "score": score, "reasons": reasons, "domain": a.domain, "final_domain": final_domain}


# ---------------------------------------------------------------------------
# Regles admin / Admin rules
# ---------------------------------------------------------------------------

def _rule_out(r) -> dict:
    return {"id": r.id, "domain": r.domain, "type": r.type, "source": r.source, "note": r.note, "created_at": r.createdAt}


async def list_rules(page: int, page_size: int, q: str | None, rule_type: str | None):
    where: dict = {}
    if q:
        where["domain"] = {"contains": q.lower()}
    if rule_type:
        where["type"] = rule_type
    total = await db.linkrule.count(where=where)
    rows = await db.linkrule.find_many(where=where, order={"createdAt": "desc"}, skip=(page - 1) * page_size, take=page_size)
    return [_rule_out(r) for r in rows], total


async def add_rule(domain: str, rule_type: str, note: str | None) -> dict:
    d = clean_domain(domain)
    data = {"type": rule_type, "note": note, "source": "admin"}
    r = await db.linkrule.upsert(where={"domain": d}, data={"create": {"domain": d, **data}, "update": data})
    return _rule_out(r)


async def delete_rule(rule_id: str) -> None:
    if not await db.linkrule.find_unique(where={"id": rule_id}):
        raise _err(404, "Règle introuvable.", "Rule not found.")
    await db.linkrule.delete(where={"id": rule_id})


def domains_from_feed(text: str) -> set[str]:
    out: set[str] = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            host = (urlsplit(line).hostname or "").lower()
        except ValueError:
            continue
        if not host or not DOMAIN_RE.match(host):  # on ignore les adresses IP
            continue
        d = registrable_domain(host)
        if d in SHARED_HOSTS or any(host.endswith("." + s) or host == s for s in SHARED_HOSTS):
            continue
        out.add(d)
    return out


async def sync_feeds() -> dict:
    found: set[str] = set()
    used: list[str] = []
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        for name, url in FEEDS.items():
            try:
                r = await client.get(url, headers={"User-Agent": "KwismoLinkCheck/1.0"})
                r.raise_for_status()
                found |= domains_from_feed(r.text)
                used.append(name)
            except Exception as exc:
                logger.warning("Flux de liens indisponible (%s) : %s", name, type(exc).__name__)
    existing = {r.domain for r in await db.linkrule.find_many(where={"domain": {"in": list(found)[:MAX_FEED_DOMAINS]}})} if found else set()
    fresh = [d for d in list(found)[:MAX_FEED_DOMAINS] if d not in existing]
    added = 0
    for d in fresh:
        try:
            await db.linkrule.create(data={"domain": d, "type": "block", "source": "feed"})
            added += 1
        except Exception:
            continue
    return {"added": added, "skipped": len(found) - added, "sources": used}
