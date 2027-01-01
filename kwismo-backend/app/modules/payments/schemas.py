"""Schemas du module de paiement SasPay. Les secrets ne sortent JAMAIS en clair."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, SecretStr

from app.modules.payments.fees import FeeRule


class PaymentSettingsIn(BaseModel):
    """Saisie admin. Les secrets sont des SecretStr : champ « password » dans Swagger (writeOnly)."""

    api_key: SecretStr | None = Field(
        None, description="Cle secrete SasPay (sk_live_... ou sk_test_...). Vide = conserver l'existante.",
    )
    webhook_secret: SecretStr | None = Field(
        None, description="Signing secret du webhook SasPay. Vide = conserver l'existant.",
    )
    currency: str = Field("XAF", min_length=3, max_length=3, description="Devise ISO (les prix des formules sont en FCFA : XAF).")
    return_url: str | None = Field(None, max_length=500, description="Page de retour apres paiement (https).")


class PaymentSettingsOut(BaseModel):
    """Reponse admin : uniquement des valeurs masquees."""

    configured: bool
    environment: str | None = Field(None, description="live | sandbox")
    api_key_masked: str | None = Field(None, examples=["sk_live_••••••••a1b2"])
    webhook_secret_masked: str | None = Field(None, examples=["••••••••9f3c"])
    currency: str
    return_url: str | None
    webhook_url: str
    updated_at: datetime | None = None


class TestResult(BaseModel):
    ok: bool
    environment: str | None = None
    message: str


class SubscribeIn(BaseModel):
    plan_id: str
    country: str | None = Field(None, min_length=2, max_length=2, description="ISO2 optionnel ; sinon deduit du numero.")


class StoreVerifyIn(BaseModel):
    platform: Literal["ios", "android"]
    product_id: str = Field(..., min_length=3, max_length=120)
    purchase_token: str = Field(..., min_length=10, max_length=20000, description="iOS : JWS de la transaction ; Android : purchaseToken.")
    package_name: str | None = Field(None, max_length=120)


class StoreVerifyOut(BaseModel):
    plan_code: str
    expires_at: datetime | None = None


class QuoteOut(BaseModel):
    price: int
    service_fee: int
    total: int
    currency: str


class MyPaymentOut(BaseModel):
    payment_id: str
    plan_code: str
    price: int
    service_fee: int
    total: int
    currency: str
    statut: str
    date_creation: datetime
    date_paiement: datetime | None = None


class FeeRulesIn(BaseModel):
    rules: list[FeeRule]


class FeeRulesOut(BaseModel):
    rules: list[FeeRule]
    groups: dict[str, list[str]]


class FeePreviewOut(BaseModel):
    rule_id: str | None
    payer: str
    fee: int
    total: int


class SubscribeOut(BaseModel):
    payment_id: str
    checkout_url: str


class PaymentOut(BaseModel):
    id: str
    user_id: str
    plan_code: str
    montant: int
    frais: int = 0
    frais_payeur: str | None = None
    total: int | None = None
    pays: str | None = None
    devise: str
    statut: str
    environnement: str | None = None
    date_creation: datetime
    date_paiement: datetime | None = None


class PaymentStatusOut(BaseModel):
    payment_id: str
    statut: str = Field(..., description="pending | success | failed | cancelled | expired")
    plan_code: str
    date_fin: datetime | None = None


class MySubscriptionOut(BaseModel):
    active: bool
    plan_code: str | None = None
    date_fin: datetime | None = None


class CountryOpt(BaseModel):
    code: str
    name: str
    currency: str | None = None


class MethodOpt(BaseModel):
    code: str
    name: str


class PaymentOptionsOut(BaseModel):
    default_country: str | None = Field(None, description="Pays deduit du numero de telephone du compte.")
    selected_country: str | None
    countries: list[CountryOpt]
    methods: list[MethodOpt]
    quote: QuoteOut
