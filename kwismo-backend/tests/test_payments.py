"""Tests du module de paiement SasPay (unitaires : sans base ni reseau)."""

import json
import time

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from pydantic import SecretStr

from app.modules.payments import service
from app.modules.payments.schemas import PaymentSettingsIn, PaymentSettingsOut

def test_environment_and_base_url() -> None:
    assert service.environment_of("sk_live_abc") == "live"
    assert service.environment_of("sk_test_abc") == "sandbox"
    assert service.environment_of("pk_x") is None and service.environment_of(None) is None
    assert service.base_url_for("sk_live_abc") == "https://api.saspay.me/api/v1"
    assert service.base_url_for("sk_test_abc") == "https://sandbox-api.saspay.me/api/v1"


def test_masking_never_reveals_secret() -> None:
    key = "sk_live_SUPERSECRETVALUE1234"
    masked = service.mask_key(key)
    assert masked.endswith("1234") and "SUPERSECRET" not in masked and masked.startswith("sk_live_")
    assert "SECRETWH" not in service.mask_secret("whsec_SECRETWH9f3c")
    assert service.mask_key(None) is None


def test_settings_out_schema_has_no_clear_secret_fields() -> None:
    fields = set(PaymentSettingsOut.model_fields)
    assert "api_key" not in fields and "webhook_secret" not in fields
    assert {"api_key_masked", "webhook_secret_masked"} <= fields


def test_settings_in_secrets_are_not_leaked_by_repr_or_dump() -> None:
    p = PaymentSettingsIn(api_key=SecretStr("sk_test_ABCDEFGH"), webhook_secret=SecretStr("whsec_zzz"))
    assert "ABCDEFGH" not in repr(p) and "ABCDEFGH" not in p.model_dump_json()
    assert "whsec_zzz" not in repr(p)


def test_encryption_round_trip(monkeypatch) -> None:
    from app.utils import crypto
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "field_encryption_key", Fernet.generate_key().decode(), raising=False)
    crypto._fernet.cache_clear()
    blob = crypto.encrypt_field(json.dumps({"api_key": "sk_live_PLAINTEXT"}))
    assert "PLAINTEXT" not in blob
    assert json.loads(crypto.decrypt_field(blob))["api_key"] == "sk_live_PLAINTEXT"
    crypto._fernet.cache_clear()


def test_signature_valid_and_tampered() -> None:
    body = b'{"event":"transaction.success","data":{"id":"1"}}'
    ts = str(int(time.time()))
    sig = service.compute_signature("whsec_x", ts, body)
    assert service.verify_signature("whsec_x", ts, sig, body)
    assert service.verify_signature("whsec_x", ts, sig.upper(), body)
    assert not service.verify_signature("whsec_x", ts, sig, body + b" ")
    assert not service.verify_signature("other", ts, sig, body)
    assert not service.verify_signature("whsec_x", None, sig, body)
    assert not service.verify_signature("whsec_x", ts, None, body)
    assert not service.verify_signature("", ts, sig, body)


def test_signature_rejects_old_timestamp() -> None:
    body = b"{}"
    old = str(int(time.time()) - 301)
    assert not service.verify_signature("s", old, service.compute_signature("s", old, body), body)
    assert not service.verify_signature("s", "abc", "x", body)


def test_unwrap_and_amounts() -> None:
    assert service.unwrap({"success": True, "data": {"id": "1"}, "code": 200}) == {"id": "1"}
    assert service.unwrap({"id": "1"}) == {"id": "1"}
    assert service.format_amount(5000) == "5000.00"
    assert service.amounts_match(5000, "5000.00") and service.amounts_match(5000, 5000)
    assert service.amounts_match(5000, None)
    assert not service.amounts_match(5000, "4999.00") and not service.amounts_match(5000, "abc")


@pytest.mark.asyncio
async def test_client_sends_bearer_and_unwraps(monkeypatch) -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"], seen["url"] = request.headers["Authorization"], str(request.url)
        return httpx.Response(200, json={"success": True, "data": {"ok": 1}, "code": 200})

    monkeypatch.setattr(service, "_transport", httpx.MockTransport(handler))
    assert await service._call("GET", "/pricing/my-rates/", "sk_test_k") == {"ok": 1}
    assert seen["auth"] == "Bearer sk_test_k"
    assert seen["url"] == "https://sandbox-api.saspay.me/api/v1/pricing/my-rates/"


@pytest.mark.asyncio
async def test_client_maps_errors_without_leaking_key(monkeypatch) -> None:
    monkeypatch.setattr(service, "_transport", httpx.MockTransport(lambda r: httpx.Response(401, json={"x": 1})))
    with pytest.raises(HTTPException) as err:
        await service._call("GET", "/x", "sk_live_TOPSECRET")
    assert err.value.status_code == 502 and "TOPSECRET" not in str(err.value.detail)


@pytest.mark.asyncio
async def test_webhook_answers_200_but_does_nothing_when_unverified(monkeypatch) -> None:
    called = []

    async def rec(limit=50):
        called.append(1)
        return 0
    monkeypatch.setattr(service, "reconcile_pending", rec)

    async def none():
        return {}
    monkeypatch.setattr(service, "_load_secrets", none)
    assert await service.handle_webhook(b"{}", "1", "x") == {"received": True, "verified": False}

    async def has():
        return {"webhook_secret": "whsec"}
    monkeypatch.setattr(service, "_load_secrets", has)
    body = b'{"event":"transaction.success"}'
    assert (await service.handle_webhook(body, str(int(time.time())), "bad"))["verified"] is False
    assert (await service.handle_webhook(body, None, None))["verified"] is False  # ping de verification
    assert called == []


@pytest.mark.asyncio
async def test_webhook_valid_triggers_reconcile(monkeypatch) -> None:
    async def has():
        return {"webhook_secret": "whsec"}
    called = []

    async def rec(limit=50):
        called.append(1)
        return 0
    monkeypatch.setattr(service, "_load_secrets", has)
    monkeypatch.setattr(service, "reconcile_pending", rec)
    body = json.dumps({"event": "transaction.success", "data": {}}).encode()
    ts = str(int(time.time()))
    out = await service.handle_webhook(body, ts, service.compute_signature("whsec", ts, body))
    assert out == {"received": True, "verified": True} and called == [1]


@pytest.mark.asyncio
async def test_save_rejects_bad_key_prefix_and_http_return_url(monkeypatch) -> None:
    async def none():
        return {}
    monkeypatch.setattr(service, "_load_secrets", none)
    with pytest.raises(HTTPException) as e:
        await service.save_settings(PaymentSettingsIn(api_key=SecretStr("pk_nope")), "a")
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e2:
        await service.save_settings(PaymentSettingsIn(return_url="http://x.io"), "a")
    assert e2.value.status_code == 422


@pytest.mark.asyncio
def test_routes_require_authentication(client) -> None:
    for method, path in (("get", "/admin/payment-settings"), ("put", "/admin/payment-settings"),
                         ("post", "/admin/payment-settings/test"), ("get", "/admin/payments"),
                         ("post", "/subscriptions/subscribe"), ("get", "/subscriptions/me")):
        r = getattr(client, method)(path)
        assert r.status_code in (401, 403, 422), path


# --- Frais / Fees -----------------------------------------------------------

from app.modules.payments.fees import FeeRule, compute_fee, country_from_dial, pick_rule


def _r(**kw) -> FeeRule:
    return FeeRule(**kw)


def test_fee_percent_user_pays_rounds_up() -> None:
    out = compute_fee([_r(payer="user", kind="percent", value=2.5)], 1500, "CM")
    assert out["fee"] == 38 and out["total"] == 1538 and out["payer"] == "user"  # 37.5 -> 38


def test_fee_company_pays_total_unchanged() -> None:
    out = compute_fee([_r(payer="company", kind="fixed", value=100)], 5000, "SN")
    assert out["fee"] == 100 and out["total"] == 5000 and out["payer"] == "company"


def test_fee_fixed_with_min_max() -> None:
    rule = _r(kind="percent", value=10, min_fee=200, max_fee=300)
    assert compute_fee([rule], 1000, None)["fee"] == 200
    assert compute_fee([rule], 2500, None)["fee"] == 250
    assert compute_fee([rule], 9000, None)["fee"] == 300


def test_country_rule_beats_global_and_group() -> None:
    global_rule = _r(id="g", payer="company", kind="fixed", value=0)
    cemac = _r(id="c", countries=["cm", "ga"], payer="user", kind="percent", value=3)
    only_ci = _r(id="ci", countries=["CI"], payer="user", kind="fixed", value=150)
    rules = [global_rule, cemac, only_ci]
    assert pick_rule(rules, "CM").id == "c" and pick_rule(rules, "GA").id == "c"
    assert pick_rule(rules, "ci").id == "ci"
    assert pick_rule(rules, "FR").id == "g" and pick_rule(rules, None).id == "g"


def test_disabled_rule_ignored_and_no_rule_means_no_fee() -> None:
    assert pick_rule([_r(enabled=False)], "CM") is None
    out = compute_fee([], 1000, "CM")
    assert out["fee"] == 0 and out["total"] == 1000


def test_rule_validation() -> None:
    with pytest.raises(ValueError):
        _r(kind="percent", value=150)
    with pytest.raises(ValueError):
        _r(countries=["CMR"])
    with pytest.raises(ValueError):
        _r(min_fee=500, max_fee=100)


def test_country_from_dial_longest_prefix() -> None:
    assert country_from_dial("+237") == "CM" and country_from_dial("+221 77") == "SN"
    assert country_from_dial("+1") == "US" and country_from_dial(None) is None


def test_client_breakdown_hides_company_fee() -> None:
    fee_user = compute_fee([_r(payer="user", kind="fixed", value=100)], 1000, None)
    assert service.client_breakdown(1000, fee_user, "XAF") == {"price": 1000, "service_fee": 100, "total": 1100, "currency": "XAF"}
    fee_co = compute_fee([_r(payer="company", kind="fixed", value=100)], 1000, None)
    assert service.client_breakdown(1000, fee_co, "XAF")["service_fee"] == 0


def test_client_facing_payloads_never_name_the_provider() -> None:
    from app.modules.payments.schemas import MyPaymentOut, PaymentStatusOut, QuoteOut, SubscribeOut
    for m in (MyPaymentOut, PaymentStatusOut, QuoteOut, SubscribeOut):
        assert "saspay" not in json.dumps(m.model_json_schema()).lower()


def test_fee_admin_routes_require_auth(client) -> None:
    assert client.get("/admin/payment-fees").status_code in (401, 403)
    assert client.put("/admin/payment-fees", json={"rules": []}).status_code in (401, 403, 422)
    assert client.get("/subscriptions/quote?plan_id=x").status_code in (401, 403)


# --- Pays et moyens de paiement --------------------------------------------

def test_parse_rates_lists_countries_and_networks() -> None:
    rows = [
        {"country_code": "CM", "country_name": "Cameroun", "currency": "XAF", "network_code": "mtn_cm", "network_name": "MTN Cameroun", "payin": {"available": True}},
        {"country_code": "CM", "country_name": "Cameroun", "currency": "XAF", "network_code": "orange_cm", "network_name": "Orange Cameroun", "payin": {"available": True}},
        {"country_code": "CM", "country_name": "Cameroun", "currency": "XAF", "network_code": "mtn_cm", "network_name": "MTN Cameroun", "payin": {"available": True}},
        {"country_code": "SN", "country_name": "Senegal", "currency": "XOF", "network_code": "wave_sn", "network_name": "Wave", "payin": {"available": False}},
        {"country_code": "XC", "country_name": "Card", "currency": "USD", "network_code": "card", "network_name": "Card", "payin": {"available": True}},
    ]
    countries, methods = service.parse_rates(rows)
    assert [c["code"] for c in countries] == ["CM"]
    assert [m["code"] for m in methods["CM"]] == ["mtn_cm", "orange_cm"]
    assert "SN" not in methods


@pytest.mark.asyncio
async def test_international_country_sent_as_no_country(monkeypatch) -> None:
    async def no_phones(**kw):
        return []
    assert await service.detect_country("u", "xx") is None
    assert await service.detect_country("u", "cm") == "CM"


def test_payment_options_route_requires_auth(client) -> None:
    assert client.get("/subscriptions/payment-options?plan_id=x").status_code in (401, 403)
