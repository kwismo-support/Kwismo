"""Tests du calcul de planification des campagnes. / Campaign schedule computation tests."""

from datetime import datetime, timedelta, timezone

from app.modules.campaigns.schedule import compute_next

UTC = timezone.utc


def test_programme_future_and_past() -> None:
    now = datetime(2026, 1, 10, 8, 0, tzinfo=UTC)
    assert compute_next("programme", now, date_programmee=now + timedelta(hours=2)) == now + timedelta(hours=2)
    assert compute_next("programme", now, date_programmee=now - timedelta(hours=1)) is None


def test_daily_uses_cameroon_time() -> None:
    now = datetime(2026, 1, 10, 6, 30, tzinfo=UTC)  # 07:30 a Douala
    nxt = compute_next("recurrent", now, recurrence="daily", heure_envoi="08:00")
    assert nxt == datetime(2026, 1, 10, 7, 0, tzinfo=UTC)  # 08:00 UTC+1
    after = compute_next("recurrent", nxt, recurrence="daily", heure_envoi="08:00")
    assert after == datetime(2026, 1, 11, 7, 0, tzinfo=UTC)


def test_weekly_picks_requested_weekdays() -> None:
    now = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)  # samedi
    nxt = compute_next("recurrent", now, recurrence="weekly", heure_envoi="09:00", jours_semaine="1,3")
    assert nxt is not None and nxt.astimezone(timezone(timedelta(hours=1))).isoweekday() == 1


def test_monthly_clamps_to_short_months() -> None:
    now = datetime(2026, 2, 1, 0, 0, tzinfo=UTC)
    nxt = compute_next("recurrent", now, recurrence="monthly", heure_envoi="10:00", jour_du_mois=31)
    assert nxt is not None and nxt.month == 2 and nxt.day == 28


def test_end_date_stops_recurrence() -> None:
    now = datetime(2026, 1, 10, 6, 30, tzinfo=UTC)
    assert compute_next("recurrent", now, recurrence="daily", heure_envoi="08:00", date_fin=now) is None
