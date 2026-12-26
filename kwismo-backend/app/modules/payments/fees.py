"""Regles de frais de paiement (pures, testables).

FR — Une regle : pays concernes (vide = tous), qui paie (user | company), type
(percent | fixed), valeur, plancher/plafond. Une regle propre a un pays l'emporte
sur une regle « tous pays » ; a specificite egale, l'ordre de la liste decide.
EN — A rule: countries (empty = all), payer (user | company), kind, value, min/max.
A country-specific rule beats an "all countries" rule; ties follow list order.
"""

import math
import uuid
from decimal import ROUND_CEILING, Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# Indicatif telephonique -> ISO2 (pays courants ; le plus long prefixe gagne).
DIAL_TO_ISO = {
    "+237": "CM", "+241": "GA", "+242": "CG", "+235": "TD", "+236": "CF", "+240": "GQ",
    "+229": "BJ", "+226": "BF", "+225": "CI", "+245": "GW", "+223": "ML", "+227": "NE",
    "+221": "SN", "+228": "TG", "+233": "GH", "+234": "NG", "+224": "GN", "+231": "LR",
    "+232": "SL", "+220": "GM", "+238": "CV", "+222": "MR", "+243": "CD", "+244": "AO",
    "+250": "RW", "+257": "BI", "+254": "KE", "+255": "TZ", "+256": "UG", "+251": "ET",
    "+212": "MA", "+213": "DZ", "+216": "TN", "+20": "EG", "+27": "ZA", "+261": "MG",
    "+230": "MU", "+33": "FR", "+32": "BE", "+41": "CH", "+1": "US", "+44": "GB",
}

GROUPS = {
    "CEMAC": ["CM", "GA", "CG", "TD", "CF", "GQ"],
    "UEMOA": ["BJ", "BF", "CI", "GW", "ML", "NE", "SN", "TG"],
}


class FeeRule(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    label: str = Field("", max_length=80)
    enabled: bool = True
    countries: list[str] = Field(default_factory=list, description="ISO2 ; vide = tous les pays.")
    payer: Literal["user", "company"] = "user"
    kind: Literal["percent", "fixed"] = "percent"
    value: float = Field(0, ge=0)
    min_fee: int | None = Field(None, ge=0)
    max_fee: int | None = Field(None, ge=0)

    @field_validator("countries")
    @classmethod
    def _iso(cls, v: list[str]) -> list[str]:
        out = []
        for c in v:
            c = c.strip().upper()
            if len(c) != 2 or not c.isalpha():
                raise ValueError("Code pays ISO2 invalide / Invalid ISO2 country code")
            if c not in out:
                out.append(c)
        return out

    @model_validator(mode="after")
    def _check(self):
        if self.kind == "percent" and self.value > 100:
            raise ValueError("Pourcentage max 100 / Percent max 100")
        if self.min_fee is not None and self.max_fee is not None and self.min_fee > self.max_fee:
            raise ValueError("Minimum > maximum")
        return self


def country_from_dial(dial: str | None) -> str | None:
    if not dial:
        return None
    d = dial.strip()
    if not d.startswith("+"):
        d = "+" + d
    for n in range(len(d), 1, -1):
        if d[:n] in DIAL_TO_ISO:
            return DIAL_TO_ISO[d[:n]]
    return None


def pick_rule(rules: list[FeeRule], country: str | None) -> FeeRule | None:
    live = [r for r in rules if r.enabled]
    c = (country or "").upper()
    if c:
        for r in live:
            if c in r.countries:
                return r
    for r in live:
        if not r.countries:
            return r
    return None


def compute_fee(rules: list[FeeRule], amount: int, country: str | None) -> dict:
    """Retourne le detail : fee, payer, total (debite au client), rule_id."""
    rule = pick_rule(rules, country)
    if rule is None or amount <= 0:
        return {"rule_id": None, "payer": "company", "fee": 0, "total": amount}
    if rule.kind == "percent":
        fee = int((Decimal(amount) * Decimal(str(rule.value)) / Decimal(100)).to_integral_value(ROUND_CEILING))
    else:
        fee = int(math.ceil(rule.value))
    if rule.min_fee is not None:
        fee = max(fee, rule.min_fee)
    if rule.max_fee is not None:
        fee = min(fee, rule.max_fee)
    total = amount + fee if rule.payer == "user" else amount
    return {"rule_id": rule.id, "payer": rule.payer, "fee": fee, "total": total}
