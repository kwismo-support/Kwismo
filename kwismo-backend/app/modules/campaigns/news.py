"""Aide a la redaction du « journal » : recupere l'actualite cybersecurite et prepare des BROUILLONS.

FR — Jamais de publication automatique : chaque actualite devient une campagne en brouillon que l'equipe
relit, modifie, programme ou publie. Les sources sont une liste fermee (flux RSS) ; les liens d'articles ne
sont suivis (image de couverture) qu'apres controle anti-SSRF.
EN — Fetches cybersecurity news and prepares DRAFT campaigns only; nothing is ever published automatically.
"""

import html
import ipaddress
import json
import logging
import re
import socket
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlparse
from xml.etree import ElementTree as ET

import httpx

from app.core.config import get_settings

logger = logging.getLogger("kwismo.backend")

Scope = str  # world | africa | cameroon

GN = "https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={gl}:{hl}"

# (url, langue) par portee : liste fermee, aucune URL fournie par l'utilisateur.
SOURCES: dict[str, list[tuple[str, str]]] = {
    "world": [
        ("https://feeds.feedburner.com/TheHackersNews", "en"),
        ("https://www.bleepingcomputer.com/feed/", "en"),
        (GN.format(q=quote("cybersécurité arnaque fraude"), hl="fr", gl="FR"), "fr"),
    ],
    "africa": [
        (GN.format(q=quote("cybersécurité Afrique arnaque"), hl="fr", gl="SN"), "fr"),
        (GN.format(q=quote("Africa cybersecurity scam fraud"), hl="en", gl="NG"), "en"),
    ],
    "cameroon": [
        (GN.format(q=quote("cybersécurité Cameroun"), hl="fr", gl="CM"), "fr"),
        (GN.format(q=quote("arnaque Mobile Money Cameroun"), hl="fr", gl="CM"), "fr"),
        (GN.format(q=quote("Cameroon cybercrime scam"), hl="en", gl="CM"), "en"),
    ],
}

SCOPE_LABEL = {
    "world": ("dans le monde", "worldwide"),
    "africa": ("en Afrique", "in Africa"),
    "cameroon": ("au Cameroun", "in Cameroon"),
}

SCAM_WORDS = ("scam", "fraud", "phishing", "arnaque", "escroquerie", "fraude", "hameçonnage", "hameconnage")


@dataclass
class NewsItem:
    title: str
    link: str
    summary: str
    source: str
    lang: str
    image: str | None = None


# ---------------------------------------------------------------------------
# Parsing (pur) / Pure parsing
# ---------------------------------------------------------------------------

def clean_text(raw: str | None, limit: int = 400) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        cut = text[:limit].rsplit(" ", 1)[0]
        text = cut.rstrip(" ,;:-") + "…"
    return text


def parse_rss(xml_text: str, lang: str) -> list[NewsItem]:
    if "<!DOCTYPE" in xml_text or "<!ENTITY" in xml_text:  # entites externes / bombes XML refusees
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    ns = {"media": "http://search.yahoo.com/mrss/"}
    items: list[NewsItem] = []
    for it in root.iter("item"):
        title = clean_text(it.findtext("title"), 200)
        link = (it.findtext("link") or "").strip()
        if not title or not link.lower().startswith("https://"):
            continue
        source = clean_text(it.findtext("source"), 60)
        # Google News : « Titre - Source » (le suffixe est retire du titre)
        if source and title.endswith(f" - {source}"):
            title = title[: -len(f" - {source}")].strip()
        elif not source and " - " in title:
            title, source = title.rsplit(" - ", 1)
            source = source.strip()
        image = None
        media = it.find("media:content", ns)
        if media is None:
            media = it.find("media:thumbnail", ns)
        if media is not None and (media.get("url") or "").lower().startswith("https://"):
            image = media.get("url")
        enc = it.find("enclosure")
        if image is None and enc is not None and (enc.get("type") or "").startswith("image/") \
                and (enc.get("url") or "").lower().startswith("https://"):
            image = enc.get("url")
        items.append(NewsItem(title=title, link=link, summary=clean_text(it.findtext("description")),
                              source=source or urlparse(link).netloc, lang=lang, image=image))
    return items


def _same_as_title(summary: str, title: str) -> bool:
    s, t = summary.lower(), title.lower()
    return not s or s.startswith(t[:40]) or t.startswith(s[:40])


def template_draft(item: NewsItem, scope: str) -> dict:
    """Brouillon sans IA : titre de l'article + rappel de prudence. A relire par l'equipe."""
    where_fr, where_en = SCOPE_LABEL.get(scope, SCOPE_LABEL["world"])
    tip_fr = "Restez vigilant : ne communiquez jamais vos codes ni vos identifiants."
    tip_en = "Stay alert: never share your codes or credentials."
    extra = "" if _same_as_title(item.summary, item.title) else f" {item.summary}"
    body_src = f"{item.title}.{extra}"
    fr = f"Cybersécurité {where_fr} : {body_src} (Source : {item.source}) {tip_fr}"
    en = f"Cybersecurity {where_en}: {body_src} (Source: {item.source}) {tip_en}"
    return {
        "titre_fr": item.title[:120], "titre_en": item.title[:120],
        "corps_fr": fr[:1000], "corps_en": en[:1000],
    }


def pick_category(item: NewsItem) -> str:
    low = f"{item.title} {item.summary}".lower()
    return "arnaque" if any(w in low for w in SCAM_WORDS) else "cybersecurite"


def parse_ai_json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return None
    keys = ("titre_fr", "titre_en", "corps_fr", "corps_en")
    if not all(isinstance(d.get(k), str) and d[k].strip() for k in keys):
        return None
    return {"titre_fr": d["titre_fr"].strip()[:120], "titre_en": d["titre_en"].strip()[:120],
            "corps_fr": d["corps_fr"].strip()[:1000], "corps_en": d["corps_en"].strip()[:1000]}


async def ai_rewrite(item: NewsItem, scope: str) -> dict | None:
    """Reformule en FR + EN avec Claude si ANTHROPIC_API_KEY est defini ; sinon None."""
    settings = get_settings()
    if not settings.anthropic_api_key:
        return None
    where_fr, _ = SCOPE_LABEL.get(scope, SCOPE_LABEL["world"])
    prompt = (
        "Tu rédiges une courte notification pour l'application Kwismo (protection contre les arnaques et la "
        f"fraude Mobile Money, public africain, portée : {where_fr}). À partir UNIQUEMENT de l'article ci-dessous, "
        "écris un titre (max 70 caractères) et un texte (max 350 caractères, ton clair et rassurant, une "
        "consigne pratique à la fin) en français ET en anglais. N'invente aucun fait.\n"
        f"Titre : {item.title}\nRésumé : {item.summary}\nSource : {item.source}\n\n"
        'Réponds uniquement par un objet JSON : {"titre_fr":"","titre_en":"","corps_fr":"","corps_en":""}'
    )
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01",
                         "content-type": "application/json"},
                json={"model": settings.news_ai_model, "max_tokens": 700,
                      "messages": [{"role": "user", "content": prompt}]},
            )
        r.raise_for_status()
        text = "".join(b.get("text", "") for b in r.json().get("content", []))
        return parse_ai_json(text)
    except Exception as exc:  # reseau, quota, format : repli sur le modele sans IA
        logger.warning("Reformulation IA indisponible (%s)", type(exc).__name__)
        return None


# ---------------------------------------------------------------------------
# Reseau / Network (avec garde anti-SSRF)
# ---------------------------------------------------------------------------

def is_public_https(url: str) -> bool:
    try:
        u = urlparse(url)
        if u.scheme != "https" or not u.hostname:
            return False
        for info in socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:
        return False


_OG = re.compile(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', re.I)
_OG2 = re.compile(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', re.I)


async def fetch_cover_image(url: str) -> str | None:
    """Image de couverture (og:image) d'une page publique ; 3 redirections max, chacune re-controlee."""
    if "news.google.com" in url:
        return None
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
            for _ in range(4):
                if not is_public_https(url):
                    return None
                r = await client.get(url, headers={"User-Agent": "KwismoNewsBot/1.0"})
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
                    return None
                head = r.text[:200_000]
                m = _OG.search(head) or _OG2.search(head)
                img = html.unescape(m.group(1)).strip() if m else None
                return img if img and img.lower().startswith("https://") and len(img) <= 500 else None
    except Exception:
        return None
    return None


def interleave(lists: list[list[NewsItem]]) -> list[NewsItem]:
    out: list[NewsItem] = []
    for i in range(max((len(x) for x in lists), default=0)):
        for lst in lists:
            if i < len(lst):
                out.append(lst[i])
    return out


async def fetch_items(scope: str) -> list[NewsItem]:
    per_source: list[list[NewsItem]] = []
    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        for url, lang in SOURCES.get(scope, []):
            try:
                r = await client.get(url, headers={"User-Agent": "KwismoNewsBot/1.0"})
                r.raise_for_status()
                per_source.append(parse_rss(r.text, lang))
            except Exception as exc:
                logger.warning("Flux actualite indisponible (%s)", type(exc).__name__)
    # Un article par lien ; on alterne les sources pour varier les sujets.
    out = interleave(per_source)
    seen, unique = set(), []
    for it in out:
        if it.link not in seen:
            seen.add(it.link)
            unique.append(it)
    return unique
