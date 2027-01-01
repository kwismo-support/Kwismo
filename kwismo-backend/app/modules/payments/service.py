"""Paiement SasPay : config chiffree, client API, paiements, abonnements, webhooks.

FR — La cle API et le secret webhook sont stockes chiffres (Fernet) en base, ne sont
dechiffres qu'au moment de l'appel SasPay, et ne sont jamais renvoyes ni journalises.
EN — API key and webhook secret are stored encrypted (Fernet), decrypted only when
calling SasPay, and never returned nor logged.
"""

import hashlib
import hmac
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import HTTPException

from app.db.prisma_client import db
from app.modules.payments import store
from app.modules.payments.fees import FeeRule, compute_fee, country_from_dial
from app.utils.crypto import decrypt_field, encrypt_field

logger = logging.getLogger("kwismo.backend")

LIVE_URL = "https://api.saspay.me/api/v1"
SANDBOX_URL = "https://sandbox-api.saspay.me/api/v1"
WEBHOOK_TOLERANCE_S = 300
PENDING_REUSE = timedelta(minutes=30)
PENDING_TTL = timedelta(hours=24)
CONFIG_ID = "saspay"


def _err(code: int, fr: str, en: str) -> HTTPException:
    return HTTPException(status_code=code, detail=f"{fr} / {en}")


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Fonctions pures (testables) / Pure helpers
# ---------------------------------------------------------------------------

def environment_of(api_key: str | None) -> str | None:
    if not api_key:
        return None
    if api_key.startswith("sk_live_"):
        return "live"
    if api_key.startswith("sk_test_"):
        return "sandbox"
    return None


def base_url_for(api_key: str) -> str:
    return LIVE_URL if environment_of(api_key) == "live" else SANDBOX_URL


def mask_key(value: str | None) -> str | None:
    """sk_live_abcdef1234 -> sk_live_••••••••1234 (jamais plus de 4 caracteres reveles)."""
    if not value:
        return None
    prefix = "sk_live_" if value.startswith("sk_live_") else "sk_test_" if value.startswith("sk_test_") else ""
    return f"{prefix}{'•' * 8}{value[-4:]}"


def mask_secret(value: str | None) -> str | None:
    return f"{'•' * 8}{value[-4:]}" if value else None


def compute_signature(secret: str, timestamp: str, raw_body: bytes) -> str:
    return hmac.new(secret.encode(), f"{timestamp}.".encode() + raw_body, hashlib.sha256).hexdigest()


def verify_signature(secret: str, timestamp: str | None, signature: str | None, raw_body: bytes,
                     now: float | None = None) -> bool:
    if not secret or not timestamp or not signature:
        return False
    try:
        ts = int(timestamp)
    except ValueError:
        return False
    if abs((now if now is not None else time.time()) - ts) > WEBHOOK_TOLERANCE_S:
        return False
    return hmac.compare_digest(compute_signature(secret, timestamp, raw_body), signature.strip().lower())


def unwrap(body):
    """SasPay enveloppe parfois {success,data,code} : gerer les deux formes."""
    if isinstance(body, dict) and "data" in body and ("success" in body or "code" in body):
        return body["data"]
    return body


def format_amount(montant: int) -> str:
    return f"{montant}.00"


def amounts_match(expected: int, received) -> bool:
    if received is None:
        return True
    try:
        return Decimal(str(received)) == Decimal(expected)
    except (InvalidOperation, ValueError):
        return False


# ---------------------------------------------------------------------------
# Configuration chiffree / Encrypted config
# ---------------------------------------------------------------------------

async def _load_secrets() -> dict:
    row = await db.paymentconfig.find_unique(where={"id": CONFIG_ID})
    if not row or not row.secretsEnc:
        return {}
    try:
        return json.loads(decrypt_field(row.secretsEnc))
    except Exception:
        logger.error("Config paiement illisible (cle de chiffrement modifiee ?)")
        return {}


async def get_settings_masked(webhook_url: str) -> dict:
    row = await db.paymentconfig.find_unique(where={"id": CONFIG_ID})
    secrets = await _load_secrets()
    api_key = secrets.get("api_key")
    return {
        "configured": bool(api_key),
        "environment": environment_of(api_key),
        "api_key_masked": mask_key(api_key),
        "webhook_secret_masked": mask_secret(secrets.get("webhook_secret")),
        "currency": row.currency if row else "XAF",
        "return_url": row.returnUrl if row else None,
        "webhook_url": webhook_url,
        "updated_at": row.updatedAt if row else None,
    }


async def save_settings(payload, admin_id: str) -> None:
    secrets = await _load_secrets()
    if payload.api_key is not None and payload.api_key.get_secret_value().strip():
        key = payload.api_key.get_secret_value().strip()
        if not environment_of(key):
            raise _err(422, "La cle doit commencer par sk_live_ ou sk_test_.",
                       "Key must start with sk_live_ or sk_test_.")
        secrets["api_key"] = key
    if payload.webhook_secret is not None and payload.webhook_secret.get_secret_value().strip():
        secrets["webhook_secret"] = payload.webhook_secret.get_secret_value().strip()
    if payload.return_url and not payload.return_url.startswith("https://"):
        raise _err(422, "L'URL de retour doit commencer par https://.", "Return URL must start with https://.")
    data = {
        "secretsEnc": encrypt_field(json.dumps(secrets)) if secrets else None,
        "currency": payload.currency.upper(),
        "returnUrl": payload.return_url or None,
        "updatedBy": admin_id,
    }
    await db.paymentconfig.upsert(
        where={"id": CONFIG_ID}, data={"create": {"id": CONFIG_ID, **data}, "update": data},
    )


async def get_fee_rules() -> list[FeeRule]:
    row = await db.paymentconfig.find_unique(where={"id": CONFIG_ID})
    if not row or not row.feeRules:
        return []
    try:
        return [FeeRule(**r) for r in json.loads(row.feeRules)]
    except Exception:
        logger.error("Regles de frais illisibles")
        return []


async def save_fee_rules(rules: list[FeeRule], admin_id: str) -> list[FeeRule]:
    data = {"feeRules": json.dumps([r.model_dump() for r in rules]), "updatedBy": admin_id}
    await db.paymentconfig.upsert(
        where={"id": CONFIG_ID}, data={"create": {"id": CONFIG_ID, **data}, "update": data},
    )
    return rules


async def detect_country(user_id: str, hint: str | None = None) -> str | None:
    if hint and len(hint) == 2 and hint.isalpha():
        return None if hint.upper() == "XX" else hint.upper()
    phones = await db.userphone.find_many(where={"userId": user_id}, include={"country": True},
                                          order={"createdAt": "asc"})
    for ph in phones:
        iso = country_from_dial(ph.country.codePays if ph.country else None)
        if iso:
            return iso
    return None


async def _plan_for(plan_id: str):
    plan = await db.subscriptionplan.find_unique(where={"id": plan_id})
    if not plan or not plan.estActif:
        raise _err(404, "Formule introuvable.", "Plan not found.")
    if plan.prixFcfa <= 0:
        raise _err(400, "Cette formule est gratuite.", "This plan is free.")
    return plan


def client_breakdown(price: int, fee: dict, currency: str) -> dict:
    """Ce que le CLIENT voit : jamais de detail interne ni de prestataire."""
    user_fee = fee["fee"] if fee["payer"] == "user" else 0
    return {"price": price, "service_fee": user_fee, "total": price + user_fee, "currency": currency}


async def quote(user_id: str, plan_id: str, country: str | None) -> dict:
    plan = await _plan_for(plan_id)
    cfg = await db.paymentconfig.find_unique(where={"id": CONFIG_ID})
    iso = await detect_country(user_id, country)
    fee = compute_fee(await get_fee_rules(), plan.prixFcfa, iso)
    return client_breakdown(plan.prixFcfa, fee, cfg.currency if cfg else "XAF")


INTERNATIONAL = "XX"
_RATES_TTL = 3600.0
_rates_cache: tuple[float, list[dict]] | None = None


def parse_rates(rows) -> tuple[list[dict], dict[str, list[dict]]]:
    """(pays disponibles, reseaux par pays) a partir de la liste des tarifs du prestataire."""
    countries: dict[str, dict] = {}
    methods: dict[str, list[dict]] = {}
    for r in rows or []:
        code = str(r.get("country_code", "")).upper()
        if len(code) != 2 or code.startswith("X"):  # XC/XY/XX : pays techniques (USD)
            continue
        if not (r.get("payin") or {}).get("available"):
            continue
        countries.setdefault(code, {"code": code, "name": r.get("country_name") or code, "currency": r.get("currency")})
        name, ncode = r.get("network_name") or r.get("network_code"), r.get("network_code")
        if ncode and all(m["code"] != ncode for m in methods.setdefault(code, [])):
            methods[code].append({"code": ncode, "name": name})
    return sorted(countries.values(), key=lambda c: c["name"]), methods


async def _rates() -> list[dict]:
    global _rates_cache
    if _rates_cache and time.time() - _rates_cache[0] < _RATES_TTL:
        return _rates_cache[1]
    secrets = await _load_secrets()
    key = secrets.get("api_key")
    if not key:
        return []
    try:
        rows = await _call("GET", "/pricing/my-rates/", key)
    except HTTPException:
        return _rates_cache[1] if _rates_cache else []
    rows = rows if isinstance(rows, list) else (rows or {}).get("results", [])
    _rates_cache = (time.time(), rows)
    return rows


async def payment_options(user_id: str, plan_id: str, country: str | None) -> dict:
    """Pays proposes (defaut = pays du numero de telephone du compte) et moyens de ce pays."""
    default = await detect_country(user_id, None)
    countries, methods = parse_rates(await _rates())
    chosen = (country or default or "").upper() or None
    if chosen == INTERNATIONAL:
        chosen_methods = [{"code": "card", "name": "Carte bancaire / Bank card"}]
    else:
        chosen_methods = methods.get(chosen or "", [])
    quote_country = None if chosen == INTERNATIONAL else chosen
    return {
        "default_country": default,
        "selected_country": chosen,
        "countries": countries + [{"code": INTERNATIONAL, "name": "International", "currency": "USD"}],
        "methods": chosen_methods,
        "quote": await quote(user_id, plan_id, quote_country),
    }


async def preview_fee(amount: int, country: str | None) -> dict:
    return compute_fee(await get_fee_rules(), amount, country.upper() if country else None)


async def reset_settings() -> None:
    await db.paymentconfig.delete_many(where={"id": CONFIG_ID})


# ---------------------------------------------------------------------------
# Client SasPay / SasPay client
# ---------------------------------------------------------------------------

_transport: httpx.AsyncBaseTransport | None = None  # injectable en test


async def _call(method: str, path: str, api_key: str, json_body: dict | None = None):
    try:
        async with httpx.AsyncClient(timeout=20, transport=_transport) as client:
            resp = await client.request(
                method, f"{base_url_for(api_key)}{path}", json=json_body,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            )
    except httpx.HTTPError as exc:
        logger.warning("SasPay injoignable: %s", type(exc).__name__)
        raise _err(502, "Service de paiement injoignable.", "Payment service unreachable.")
    if resp.status_code >= 400:
        logger.warning("SasPay %s %s -> %s", method, path.split("?")[0], resp.status_code)
        raise _err(502, "Le service de paiement a refuse la requete.", "Payment service rejected the request.")
    try:
        return unwrap(resp.json())
    except ValueError:
        raise _err(502, "Reponse de paiement invalide.", "Invalid payment response.")


async def _require_key() -> tuple[str, dict]:
    secrets = await _load_secrets()
    key = secrets.get("api_key")
    if not key:
        raise _err(503, "Paiement non configure.", "Payment not configured.")
    return key, secrets


async def test_connection() -> dict:
    secrets = await _load_secrets()
    key = secrets.get("api_key")
    if not key:
        return {"ok": False, "environment": None, "message": "Cle API non configuree / API key not configured"}
    try:
        await _call("GET", "/pricing/my-rates/", key)
    except HTTPException:
        return {"ok": False, "environment": environment_of(key),
                "message": "Connexion refusee : verifiez la cle / Connection refused: check the key"}
    return {"ok": True, "environment": environment_of(key), "message": "Connexion SasPay OK / SasPay connection OK"}


# ---------------------------------------------------------------------------
# Paiements / Payments
# ---------------------------------------------------------------------------

def payment_out(p) -> dict:
    return {
        "id": p.id, "user_id": p.userId, "plan_code": p.planCode, "montant": p.montant,
        "frais": p.frais, "frais_payeur": p.fraisPayeur, "total": p.total or p.montant, "pays": p.pays,
        "devise": p.devise, "statut": p.statut, "environnement": p.environnement,
        "date_creation": p.dateCreation, "date_paiement": p.datePaiement,
    }


async def subscribe(user_id: str, plan_id: str, country: str | None = None) -> dict:
    api_key, _ = await _require_key()
    plan = await _plan_for(plan_id)
    user = await db.user.find_unique(where={"id": user_id})
    if not user:
        raise _err(404, "Utilisateur introuvable.", "User not found.")

    recent = await db.payment.find_first(
        where={"userId": user_id, "planId": plan.id, "statut": "pending",
               "checkoutUrl": {"not": None}, "dateCreation": {"gte": _now() - PENDING_REUSE}},
        order={"dateCreation": "desc"},
    )
    if recent:
        return {"payment_id": recent.id, "checkout_url": recent.checkoutUrl}

    cfg = await db.paymentconfig.find_unique(where={"id": CONFIG_ID})
    currency = cfg.currency if cfg else "XAF"
    iso = await detect_country(user_id, country)
    fee = compute_fee(await get_fee_rules(), plan.prixFcfa, iso)
    payment = await db.payment.create(data={
        "userId": user_id, "planId": plan.id, "planCode": plan.code, "montant": plan.prixFcfa,
        "frais": fee["fee"], "fraisPayeur": fee["payer"], "total": fee["total"], "pays": iso,
        "devise": currency, "environnement": environment_of(api_key),
    })
    body = {
        # Montant exact debite au client ; les frais (si a sa charge) y sont inclus.
        # DEDUCTED : le client est debite exactement de ce montant (total previsible).
        "amount": format_amount(fee["total"]), "currency": currency, "fee_charge_mode": "DEDUCTED",
        "customer_email": user.email, "customer_name": f"{user.prenom} {user.nom}".strip(),
        "description": f"Kwismo - {plan.nomFr}",
        "metadata": {"payment_id": payment.id, "user_id": user_id, "plan_code": plan.code},
    }
    if iso:
        body["country"] = iso
    if cfg and cfg.returnUrl:
        body["return_url"] = cfg.returnUrl
    try:
        data = await _call("POST", "/checkout-sessions/", api_key, body)
        session_id, url = str(data["id"]), data["checkout_url"]
    except (HTTPException, KeyError, TypeError):
        await db.payment.update(where={"id": payment.id}, data={"statut": "failed"})
        raise _err(502, "Impossible de creer la session de paiement.", "Could not create payment session.")
    await db.payment.update(where={"id": payment.id}, data={"sessionId": session_id, "checkoutUrl": url})
    return {"payment_id": payment.id, "checkout_url": url}


async def _activate(payment, reference: str | None) -> None:
    """Idempotent : seul le premier appel (pending->success) cree l'abonnement."""
    claimed = await db.payment.update_many(
        where={"id": payment.id, "statut": "pending"},
        data={"statut": "success", "datePaiement": _now(), "transactionRef": reference},
    )
    if not claimed:
        return
    plan = await db.subscriptionplan.find_unique(where={"id": payment.planId})
    days = plan.dureeJours if plan else 30
    now = _now()
    current = await db.usersubscription.find_first(
        where={"userId": payment.userId, "statut": "active", "dateFin": {"gt": now}},
        order={"dateFin": "desc"},
    )
    start = current.dateFin if current else now
    await db.usersubscription.create(data={
        "userId": payment.userId, "planId": payment.planId, "planCode": payment.planCode,
        "dateDebut": start, "dateFin": start + timedelta(days=days), "paymentId": payment.id,
    })


async def refresh_payment(payment):
    """Interroge SasPay et met a jour le paiement. Livraison uniquement si verify = SUCCESS."""
    if payment.statut != "pending":
        return payment
    if not payment.sessionId:
        return payment
    if payment.dateCreation < _now() - PENDING_TTL:
        await db.payment.update_many(where={"id": payment.id, "statut": "pending"}, data={"statut": "expired"})
        return await db.payment.find_unique(where={"id": payment.id})
    api_key, _ = await _require_key()
    st = await _call("GET", f"/checkout-sessions/{payment.sessionId}/status/", api_key)
    status = str((st or {}).get("status", "")).upper()
    if status == "PAID" and st.get("transaction_id"):
        tx = await _call("GET", f"/payments/{st['transaction_id']}/verify/", api_key)
        tx_status = str((tx or {}).get("status", "")).upper()
        cur_ok = not tx.get("currency") or str(tx["currency"]).upper() == payment.devise.upper()
        if tx_status == "SUCCESS" and cur_ok and amounts_match(payment.total or payment.montant, tx.get("requested_amount")):
            await _activate(payment, tx.get("reference") or st.get("transaction_reference"))
        elif tx_status in ("FAILED", "CANCELLED"):
            await db.payment.update_many(where={"id": payment.id, "statut": "pending"},
                                         data={"statut": tx_status.lower()})
        elif tx_status == "SUCCESS":
            logger.error("Paiement %s : montant/devise incoherents, non active", payment.id)
    elif status in ("EXPIRED", "CANCELLED", "FAILED"):
        await db.payment.update_many(where={"id": payment.id, "statut": "pending"},
                                     data={"statut": "expired" if status == "EXPIRED" else status.lower()})
    return await db.payment.find_unique(where={"id": payment.id})


async def get_payment_status(user_id: str, payment_id: str) -> dict:
    payment = await db.payment.find_first(where={"id": payment_id, "userId": user_id})
    if not payment:
        raise _err(404, "Paiement introuvable.", "Payment not found.")
    payment = await refresh_payment(payment)
    sub = await db.usersubscription.find_unique(where={"paymentId": payment.id})
    return {"payment_id": payment.id, "statut": payment.statut, "plan_code": payment.planCode,
            "date_fin": sub.dateFin if sub else None}


async def my_payments(user_id: str, limit: int = 50) -> list[dict]:
    """Historique cote client : detail de commande, sans aucune info sur le prestataire."""
    rows = await db.payment.find_many(where={"userId": user_id}, order={"dateCreation": "desc"}, take=limit)
    return [{
        "payment_id": p.id, "plan_code": p.planCode, "price": p.montant,
        "service_fee": p.frais if p.fraisPayeur == "user" else 0,
        "total": p.total or p.montant, "currency": p.devise, "statut": p.statut,
        "date_creation": p.dateCreation, "date_paiement": p.datePaiement,
    } for p in rows]


async def my_subscription(user_id: str) -> dict:
    sub = await db.usersubscription.find_first(
        where={"userId": user_id, "statut": "active", "dateFin": {"gt": _now()}}, order={"dateFin": "desc"},
    )
    return {"active": bool(sub), "plan_code": sub.planCode if sub else None, "date_fin": sub.dateFin if sub else None}


async def reconcile_pending(limit: int = 50) -> int:
    rows = await db.payment.find_many(
        where={"statut": "pending", "sessionId": {"not": None},
               "dateCreation": {"gte": _now() - timedelta(hours=48)}},
        order={"dateCreation": "desc"}, take=limit,
    )
    n = 0
    for p in rows:
        try:
            await refresh_payment(p)
            n += 1
        except HTTPException:
            continue
    return n


async def handle_webhook(raw_body: bytes, timestamp: str | None, signature: str | None) -> dict:
    """Repond TOUJOURS 200 (le prestataire verifie l'URL a la creation du webhook, avant que le secret
    existe chez nous) mais n'agit que si la signature est valide."""
    secret = (await _load_secrets()).get("webhook_secret")
    if not secret or not signature:
        return {"received": True, "verified": False}
    if not verify_signature(secret, timestamp, signature, raw_body):
        logger.warning("Webhook de paiement ignore : signature invalide")
        return {"received": True, "verified": False}
    try:
        event = str(json.loads(raw_body).get("event", ""))
    except ValueError:
        return {"received": True, "verified": True}
    if event.startswith("transaction."):
        await reconcile_pending()
    return {"received": True, "verified": True}


async def list_payments(page: int, page_size: int, statut: str | None):
    where = {"statut": statut} if statut else {}
    total = await db.payment.count(where=where)
    rows = await db.payment.find_many(where=where, order={"dateCreation": "desc"},
                                      skip=(page - 1) * page_size, take=page_size)
    return [payment_out(p) for p in rows], total


async def store_verify(user_id: str, platform: str, product_id: str, token: str, package_name: str | None = None) -> dict:
    """Achat integre : verifie le justificatif aupres du store puis active la formule (idempotent)."""
    plans = await db.subscriptionplan.find_many(where={"estActif": True})
    code = store.plan_code_from_product(product_id, [p.code for p in plans])
    plan = next((p for p in plans if p.code == code), None)
    if not plan:
        raise _err(404, "Formule introuvable.", "Plan not found.")
    if platform == "ios":
        info = await store.verify_apple(token, product_id)
    else:
        info = await store.verify_google(token, product_id, user_id, package_name)

    ref = f"store:{platform}:{info['transaction_id']}"
    existing = await db.payment.find_unique(where={"sessionId": ref})
    if existing:
        if existing.userId != user_id:
            raise _err(409, "Cet achat est deja utilise par un autre compte.", "This purchase is already used by another account.")
        return {"plan_code": plan.code, "expires_at": info["expires"]}
    payment = await db.payment.create(data={
        "userId": user_id, "planId": plan.id, "planCode": plan.code, "montant": plan.prixFcfa,
        "devise": "XAF", "sessionId": ref, "statut": "pending", "environnement": info["environment"],
    })
    await _activate(payment, ref)
    return {"plan_code": plan.code, "expires_at": info["expires"]}
