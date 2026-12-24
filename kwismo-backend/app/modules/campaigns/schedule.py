"""Calcul des prochaines executions d'une campagne. / Next-run computation for a campaign.

FR — Les heures saisies par l'admin sont en heure du Cameroun (UTC+1, sans heure d'ete).
EN — Admin-entered times are Cameroon time (UTC+1, no DST).
"""

import calendar
from datetime import datetime, timedelta, timezone

LOCAL = timezone(timedelta(hours=1))
UTC = timezone.utc


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_days(raw: str | None) -> list[int]:
    out: list[int] = []
    for part in (raw or "").split(","):
        part = part.strip()
        if part.isdigit() and 1 <= int(part) <= 7:
            out.append(int(part))
    return out


def compute_next(
    declencheur: str,
    after: datetime,
    date_programmee: datetime | None = None,
    recurrence: str | None = None,
    heure_envoi: str | None = None,
    jours_semaine: str | None = None,
    jour_du_mois: int | None = None,
    date_debut: datetime | None = None,
    date_fin: datetime | None = None,
) -> datetime | None:
    """Prochaine execution strictement apres `after` (UTC), ou None si plus rien a planifier."""
    after = as_utc(after) or datetime.now(UTC)
    fin = as_utc(date_fin)
    debut = as_utc(date_debut)

    if declencheur == "programme":
        when = as_utc(date_programmee)
        if when and when > after and (fin is None or when <= fin):
            return when
        return None

    if declencheur != "recurrent" or not recurrence or not heure_envoi:
        return None

    hh, mm = (int(x) for x in heure_envoi.split(":"))
    days = _parse_days(jours_semaine)
    start_local = max(after, debut) if debut else after
    day = start_local.astimezone(LOCAL).date()

    for offset in range(0, 800):
        d = day + timedelta(days=offset)
        if recurrence == "weekly" and d.isoweekday() not in (days or [d.isoweekday()]):
            continue
        if recurrence == "monthly":
            last = calendar.monthrange(d.year, d.month)[1]
            target = min(jour_du_mois or 1, last)
            if d.day != target:
                continue
        candidate = datetime(d.year, d.month, d.day, hh, mm, tzinfo=LOCAL).astimezone(UTC)
        if candidate <= after or (debut and candidate < debut):
            continue
        if fin and candidate > fin:
            return None
        return candidate
    return None
