"""Achats integres Apple App Store / Google Play : verification cote serveur.

FR — Le telephone envoie le justificatif d'achat ; le serveur le verifie AUPRES du store
(Apple : signature JWS + chaine de certificats epinglee sur la racine Apple ; Google : API
Play Developer) avant d'activer l'abonnement. Rien n'est cru sur parole.
EN — The phone sends the purchase proof; the server verifies it with the store itself.
"""

import base64
import hashlib
import json
import logging
import time
from datetime import datetime, timezone

import httpx
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils as asym_utils
from fastapi import HTTPException
from jose import jwt as jose_jwt

from app.core.config import get_settings

logger = logging.getLogger("kwismo.backend")

# Empreinte SHA-256 de « Apple Root CA - G3 » (https://www.apple.com/certificateauthority/).
APPLE_ROOT_G3_SHA256 = "63343abfb89a6a03ebb57e9b3f5fa7be7c4f5c756f3017b3a8c488c3653e9179"
PLAY_SCOPE = "https://www.googleapis.com/auth/androidpublisher"
PLAY_TOKEN_URL = "https://oauth2.googleapis.com/token"
PLAY_ACTIVE_STATES = {"SUBSCRIPTION_STATE_ACTIVE", "SUBSCRIPTION_STATE_IN_GRACE_PERIOD"}


def _err(code: int, fr: str, en: str) -> HTTPException:
    return HTTPException(status_code=code, detail={"message_fr": fr, "message_en": en})


def product_id_for(plan_code: str) -> str:
    """Identifiant du produit cree dans App Store Connect / Play Console pour une formule."""
    return "kwismo_" + plan_code.lower().replace("-", "_")


def plan_code_from_product(product_id: str, codes: list[str]) -> str | None:
    for c in codes:
        if product_id_for(c) == product_id:
            return c
    return None


def allowed_bundle_ids() -> set[str]:
    return {b.strip() for b in get_settings().store_bundle_ids.split(",") if b.strip()}


def _b64url(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


# --------------------------------------------------------------------------- Apple
def verify_apple_jws(jws: str, root_sha256: str = APPLE_ROOT_G3_SHA256, now_ms: int | None = None) -> dict:
    """Verifie une transaction StoreKit 2 (JWS) et renvoie sa charge utile."""
    try:
        head_b64, payload_b64, sig_b64 = jws.split(".")
        header = json.loads(_b64url(head_b64))
        chain = [x509.load_der_x509_certificate(base64.b64decode(c)) for c in header["x5c"]]
        if header.get("alg") != "ES256" or len(chain) < 2:
            raise ValueError("bad header")
        if hashlib.sha256(chain[-1].public_bytes(serialization.Encoding.DER)).hexdigest() != root_sha256:
            raise ValueError("root not pinned")
        for child, parent in zip(chain, chain[1:]):
            child.verify_directly_issued_by(parent)
        sig = _b64url(sig_b64)
        if len(sig) != 64:
            raise ValueError("bad signature")
        der = asym_utils.encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
        chain[0].public_key().verify(der, f"{head_b64}.{payload_b64}".encode(), ec.ECDSA(hashes.SHA256()))
        payload = json.loads(_b64url(payload_b64))
    except (ValueError, KeyError, InvalidSignature, TypeError) as exc:
        logger.warning("Justificatif Apple invalide : %s", type(exc).__name__)
        raise _err(400, "Justificatif d'achat invalide.", "Invalid purchase proof.") from exc
    return payload


def check_apple_payload(payload: dict, product_id: str, now_ms: int | None = None) -> dict:
    now_ms = now_ms or int(time.time() * 1000)
    if payload.get("bundleId") not in allowed_bundle_ids() or payload.get("productId") != product_id:
        raise _err(400, "Achat non reconnu pour cette application.", "Purchase does not match this app.")
    if payload.get("revocationDate"):
        raise _err(400, "Achat annule ou rembourse.", "Purchase was revoked.")
    exp = payload.get("expiresDate")
    if exp is not None and int(exp) <= now_ms:
        raise _err(400, "Abonnement expire.", "Subscription expired.")
    return {
        "transaction_id": str(payload.get("originalTransactionId") or payload.get("transactionId")),
        "environment": (payload.get("environment") or "").lower() or None,
        "expires": datetime.fromtimestamp(int(exp) / 1000, timezone.utc) if exp else None,
    }


async def verify_apple(jws: str, product_id: str) -> dict:
    return check_apple_payload(verify_apple_jws(jws), product_id)


# --------------------------------------------------------------------------- Google
async def _play_access_token(client: httpx.AsyncClient, sa: dict) -> str:
    now = int(time.time())
    assertion = jose_jwt.encode(
        {"iss": sa["client_email"], "scope": PLAY_SCOPE, "aud": PLAY_TOKEN_URL, "iat": now, "exp": now + 3000},
        sa["private_key"], algorithm="RS256",
    )
    r = await client.post(PLAY_TOKEN_URL, data={
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
    r.raise_for_status()
    return r.json()["access_token"]


def check_google_payload(data: dict, product_id: str, user_id: str) -> dict:
    if data.get("subscriptionState") not in PLAY_ACTIVE_STATES:
        raise _err(400, "Abonnement non actif.", "Subscription is not active.")
    items = data.get("lineItems") or []
    if not any(i.get("productId") == product_id for i in items):
        raise _err(400, "Achat non reconnu pour cette formule.", "Purchase does not match this plan.")
    owner = (data.get("externalAccountIdentifiers") or {}).get("obfuscatedExternalAccountId")
    if owner and owner != user_id:
        raise _err(403, "Cet achat appartient a un autre compte.", "This purchase belongs to another account.")
    expiry = next((i.get("expiryTime") for i in items if i.get("productId") == product_id), None)
    return {
        "transaction_id": data.get("latestOrderId") or "",
        "environment": "sandbox" if data.get("testPurchase") is not None else "live",
        "expires": datetime.fromisoformat(expiry.replace("Z", "+00:00")) if expiry else None,
    }


async def verify_google(purchase_token: str, product_id: str, user_id: str, package_name: str | None = None) -> dict:
    raw = get_settings().google_play_service_account_json
    if not raw:
        raise _err(503, "Achats Google Play non configures sur le serveur.", "Google Play purchases are not configured.")
    package = package_name if package_name in allowed_bundle_ids() else sorted(allowed_bundle_ids())[0]
    try:
        sa = json.loads(raw)
        async with httpx.AsyncClient(timeout=15) as client:
            token = await _play_access_token(client, sa)
            r = await client.get(
                f"https://androidpublisher.googleapis.com/androidpublisher/v3/applications/{package}"
                f"/purchases/subscriptionsv2/tokens/{purchase_token}",
                headers={"Authorization": f"Bearer {token}"},
            )
            if r.status_code in (400, 404, 410):
                raise _err(400, "Justificatif d'achat invalide.", "Invalid purchase proof.")
            r.raise_for_status()
            data = r.json()
    except HTTPException:
        raise
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        logger.warning("Verification Google Play impossible : %s", type(exc).__name__)
        raise _err(502, "Verification de l'achat impossible, reessayez.", "Could not verify the purchase, try again.") from exc
    out = check_google_payload(data, product_id, user_id)
    out["transaction_id"] = out["transaction_id"] or hashlib.sha256(purchase_token.encode()).hexdigest()[:40]
    return out
