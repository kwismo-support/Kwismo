"""Analyse de liens (fonctions pures, sans reseau).

FR — On ne declare jamais « arnaque » avec certitude : on renvoie un niveau (safe | suspicious | dangerous)
et des raisons. Le score est une somme de signaux independants ; les seuils sont volontairement prudents
pour limiter les fausses alertes.
EN — Pure link analysis: a level and reason codes, never a certainty.
"""

import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "rb.gy", "cutt.ly", "is.gd", "shorturl.at", "ow.ly", "buff.ly",
    "tiny.cc", "s.id", "urlz.fr", "lnkd.in", "goo.gl", "rebrand.ly", "v.gd", "t.ly", "bl.ink",
}

# TLD tres utilises pour l'hameconnage (jamais suffisants seuls).
RISKY_TLDS = {
    "top", "xyz", "click", "icu", "tk", "gq", "ml", "cf", "ga", "buzz", "monster", "rest", "cfd", "sbs",
    "shop", "live", "vip", "work", "loan", "zip", "mov", "cyou", "bond", "lol", "support",
}

MULTI_SUFFIXES = {
    "co.uk", "org.uk", "com.ng", "co.ke", "co.za", "com.gh", "co.tz", "co.ug", "com.eg", "com.tn",
    "gov.cm", "com.cm", "co.cm", "org.cm", "com.au", "com.br",
}

# Marque -> domaines officiels (registrables). Un domaine qui contient la marque sans en faire partie = imitation.
BRANDS: dict[str, set[str]] = {
    "orange": {"orange.com", "orange.cm", "orange.fr", "orange.ci", "orange.sn", "orangemoney.com"},
    "mtn": {"mtn.com", "mtn.cm", "mtn.ci", "mtn.co.za", "mtn.ng", "mtn.com.gh", "mtnonline.com"},
    "momo": {"mtn.com", "mtn.cm", "momo.mtn.com"},
    "moov": {"moov-africa.com", "moov-africa.ci", "moov-africa.bj", "moov.com"},
    "wave": {"wave.com"},
    "mpesa": {"safaricom.co.ke", "vodacom.co.tz", "m-pesa.com", "mpesa.com"},
    "safaricom": {"safaricom.co.ke"},
    "paypal": {"paypal.com"},
    "facebook": {"facebook.com", "fb.com", "fb.me"},
    "whatsapp": {"whatsapp.com", "wa.me", "whatsapp.net"},
    "instagram": {"instagram.com"},
    "google": {"google.com", "google.fr", "google.cm", "googleapis.com", "gstatic.com", "goo.gl", "youtube.com"},
    "apple": {"apple.com", "icloud.com"},
    "microsoft": {"microsoft.com", "live.com", "office.com", "outlook.com", "microsoftonline.com"},
    "amazon": {"amazon.com", "amazon.fr", "amazonaws.com"},
    "binance": {"binance.com"},
    "ecobank": {"ecobank.com"},
    "afriland": {"afrilandfirstbank.com"},
    "uba": {"ubagroup.com"},
    "kwismo": {"kwismo.com"},
}

BAIT_WORDS = (
    "login", "signin", "verify", "verif", "secure", "account", "update", "confirm", "otp", "pin", "password",
    "gain", "gagn", "win", "prize", "bonus", "claim", "reward", "free", "gratuit", "promo", "cadeau", "gift",
    "subvention", "bourse", "recrut", "emploi", "loan", "credit", "refund", "remboursement", "suspend", "bloque",
    "wallet", "transfer", "deposit", "depot",
)

_LEET = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a"})

_BRAND_SUFFIXES = {"money", "pay", "cm", "ci", "sn", "mobile", "momo", "secure", "login", "app", "service", "support", "client", "gain", "bonus", "official", "officiel"}

SAFE_EXACT = {"kwismo.com", "google.com", "youtube.com", "facebook.com", "whatsapp.com", "wikipedia.org"}


@dataclass
class LinkAnalysis:
    level: str = "safe"  # safe | suspicious | dangerous
    score: int = 0
    reasons: list[str] = field(default_factory=list)
    domain: str = ""
    host: str = ""


def strip_url(raw: str) -> str:
    """Retire requete et fragment (peuvent contenir des jetons personnels) avant tout stockage/journalisation."""
    try:
        u = urlsplit((raw or "").strip())
    except ValueError:
        return ""
    if not u.scheme or not u.netloc:
        return ""
    return f"{u.scheme.lower()}://{u.netloc.lower()}{u.path}"


def registrable_domain(host: str) -> str:
    host = host.strip(".").lower()
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    parts = host.split(".")
    if len(parts) <= 2:
        return host
    last2 = ".".join(parts[-2:])
    if last2 in MULTI_SUFFIXES and len(parts) >= 3:
        return ".".join(parts[-3:])
    return last2


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return bool(re.fullmatch(r"\d{8,10}|0x[0-9a-f]+", host))  # IP ecrite en decimal/hexa


def analyze(raw_url: str) -> LinkAnalysis:
    res = LinkAnalysis()
    try:
        u = urlsplit((raw_url or "").strip())
    except ValueError:
        res.level, res.score, res.reasons = "suspicious", 40, ["malformed"]
        return res

    scheme = (u.scheme or "").lower()
    if scheme in ("javascript", "data", "vbscript", "file", "blob"):
        res.level, res.score, res.reasons = "dangerous", 90, ["bad_scheme"]
        return res
    if scheme not in ("http", "https") or not u.hostname:
        return res  # autre schema (tel:, mailto: ...) : hors perimetre

    host = u.hostname.lower().rstrip(".")
    res.host = host
    res.domain = registrable_domain(host)
    score = 0
    reasons: list[str] = []
    labels = host.split(".")
    path = (u.path or "").lower()
    full = f"{host}{path}"

    official = any(res.domain in doms for doms in BRANDS.values())
    if res.domain in SAFE_EXACT or official:
        # Domaine officiel connu : on ne regarde que le schema.
        if scheme == "http":
            score += 10
            reasons.append("no_https")
        res.score, res.reasons = score, reasons
        res.level = "safe"
        return res

    if u.username or "@" in (u.netloc or ""):
        score += 35; reasons.append("credentials_in_url")
    if _is_ip(host):
        score += 40; reasons.append("ip_host")
    if "xn--" in host:
        score += 30; reasons.append("punycode")
    if scheme == "http":
        score += 15; reasons.append("no_https")
    if u.port and u.port not in (80, 443):
        score += 15; reasons.append("odd_port")
    if len(labels) >= 5:
        score += 15; reasons.append("many_subdomains")
    if host.count("-") >= 3:
        score += 12; reasons.append("many_hyphens")
    if res.domain.split(".")[-1] in RISKY_TLDS:
        score += 18; reasons.append("risky_tld")
    if res.domain in SHORTENERS:
        score += 12; reasons.append("shortener")
    if len(raw_url) > 200:
        score += 8; reasons.append("very_long")

    # Imitation de marque : la marque apparait dans l'hote mais le domaine n'est pas l'officiel.
    tokens = re.split(r"[.\-_]", host.translate(_LEET))
    for brand, domains in BRANDS.items():
        hit = any(t == brand or (t.startswith(brand) and t[len(brand):] in _BRAND_SUFFIXES) for t in tokens)
        if hit and res.domain not in domains:
            score += 50; reasons.append(f"brand_lookalike:{brand}")
            break

    bait = [w for w in BAIT_WORDS if w in full]
    if bait:
        score += min(24, 8 * len(bait)); reasons.append("bait_words")
    if re.search(r"\d", res.domain.split(".")[0]) and any(c.isalpha() for c in res.domain.split(".")[0]) \
            and re.search(r"[a-z]\d[a-z]|[a-z]0[a-z]|[a-z]1[a-z]", res.domain.split(".")[0]):
        score += 10; reasons.append("digit_substitution")

    res.score = min(100, score)
    res.reasons = reasons
    res.level = "dangerous" if res.score >= 70 else "suspicious" if res.score >= 35 else "safe"
    return res
