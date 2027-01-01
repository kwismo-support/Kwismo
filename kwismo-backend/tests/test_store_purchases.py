"""Achats integres : verification Apple (JWS, chaine epinglee) et Google (etats, proprietaire)."""

import base64
import datetime as dt
import hashlib
import json

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils as asym_utils
from cryptography.x509.oid import NameOID
from fastapi import HTTPException

from app.modules.payments import store


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _cert(subject_cn, key, issuer_cn, issuer_key):
    now = dt.datetime.now(dt.timezone.utc)
    return (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject_cn)]))
            .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer_cn)]))
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
            .sign(issuer_key, hashes.SHA256()))


def _chain():
    root_k, mid_k, leaf_k = (ec.generate_private_key(ec.SECP256R1()) for _ in range(3))
    root = _cert("root", root_k, "root", root_k)
    mid = _cert("mid", mid_k, "root", root_k)
    leaf = _cert("leaf", leaf_k, "mid", mid_k)
    der = lambda c: base64.b64encode(c.public_bytes(serialization.Encoding.DER)).decode()
    fp = hashlib.sha256(root.public_bytes(serialization.Encoding.DER)).hexdigest()
    return leaf_k, [der(leaf), der(mid), der(root)], fp


def _jws(leaf_k, x5c, payload, alg="ES256"):
    h = _b64(json.dumps({"alg": alg, "x5c": x5c}).encode())
    p = _b64(json.dumps(payload).encode())
    r, s = asym_utils.decode_dss_signature(leaf_k.sign(f"{h}.{p}".encode(), ec.ECDSA(hashes.SHA256())))
    return f"{h}.{p}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


PAYLOAD = {"bundleId": "com.kwismo.mobile", "productId": "kwismo_solo_monthly", "transactionId": "t1",
           "originalTransactionId": "o1", "environment": "Production", "expiresDate": 4102444800000}


def test_product_id_mapping():
    assert store.product_id_for("solo_monthly") == "kwismo_solo_monthly"
    assert store.plan_code_from_product("kwismo_family_yearly", ["solo", "family_yearly"]) == "family_yearly"
    assert store.plan_code_from_product("other", ["solo"]) is None


def test_apple_valid_chain_and_payload():
    k, x5c, fp = _chain()
    payload = store.verify_apple_jws(_jws(k, x5c, PAYLOAD), root_sha256=fp)
    info = store.check_apple_payload(payload, "kwismo_solo_monthly")
    assert info["transaction_id"] == "o1" and info["environment"] == "production"


def test_apple_rejects_unpinned_root_tamper_and_bad_alg():
    k, x5c, fp = _chain()
    good = _jws(k, x5c, PAYLOAD)
    with pytest.raises(HTTPException):
        store.verify_apple_jws(good, root_sha256="00" * 32)
    h, p, s = good.split(".")
    forged = _b64(json.dumps({**PAYLOAD, "productId": "kwismo_gold"}).encode())
    with pytest.raises(HTTPException):
        store.verify_apple_jws(f"{h}.{forged}.{s}", root_sha256=fp)
    with pytest.raises(HTTPException):
        store.verify_apple_jws(_jws(k, x5c, PAYLOAD, alg="none"), root_sha256=fp)
    with pytest.raises(HTTPException):
        store.verify_apple_jws("garbage", root_sha256=fp)
    k2, x5c2, _ = _chain()  # chaine valide mais racine differente
    with pytest.raises(HTTPException):
        store.verify_apple_jws(_jws(k2, x5c2, PAYLOAD), root_sha256=fp)


@pytest.mark.parametrize("patch", [{"bundleId": "evil.app"}, {"productId": "kwismo_other"},
                                   {"revocationDate": 1}, {"expiresDate": 1000}])
def test_apple_payload_checks(patch):
    with pytest.raises(HTTPException):
        store.check_apple_payload({**PAYLOAD, **patch}, "kwismo_solo_monthly")


GOOGLE = {"subscriptionState": "SUBSCRIPTION_STATE_ACTIVE", "latestOrderId": "GPA.1",
          "lineItems": [{"productId": "kwismo_solo_monthly", "expiryTime": "2099-01-01T00:00:00Z"}],
          "externalAccountIdentifiers": {"obfuscatedExternalAccountId": "u1"}}


def test_google_ok_and_grace_period():
    assert store.check_google_payload(GOOGLE, "kwismo_solo_monthly", "u1")["transaction_id"] == "GPA.1"
    grace = {**GOOGLE, "subscriptionState": "SUBSCRIPTION_STATE_IN_GRACE_PERIOD"}
    assert store.check_google_payload(grace, "kwismo_solo_monthly", "u1")["expires"].year == 2099


@pytest.mark.parametrize("data,uid,pid", [
    ({**GOOGLE, "subscriptionState": "SUBSCRIPTION_STATE_EXPIRED"}, "u1", "kwismo_solo_monthly"),
    ({**GOOGLE, "subscriptionState": "SUBSCRIPTION_STATE_CANCELED"}, "u1", "kwismo_solo_monthly"),
    (GOOGLE, "u2", "kwismo_solo_monthly"),
    (GOOGLE, "u1", "kwismo_gold"),
])
def test_google_rejections(data, uid, pid):
    with pytest.raises(HTTPException):
        store.check_google_payload(data, pid, uid)


@pytest.mark.asyncio
async def test_google_not_configured(monkeypatch):
    monkeypatch.setattr(store, "get_settings", lambda: type("S", (), {"google_play_service_account_json": "", "store_bundle_ids": "com.kwismo.mobile"})())
    with pytest.raises(HTTPException) as e:
        await store.verify_google("tok" * 10, "kwismo_solo_monthly", "u1")
    assert e.value.status_code == 503
