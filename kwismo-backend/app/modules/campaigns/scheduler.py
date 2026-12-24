"""Planificateur interne : verifie toutes les 30 s les campagnes echues. / Internal scheduler."""

import asyncio
import logging

from app.modules.campaigns.service import run_due_campaigns

logger = logging.getLogger("kwismo.backend")
INTERVAL_SECONDS = 30


async def _loop() -> None:
    while True:
        try:
            await run_due_campaigns()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Planificateur de campagnes : %s", exc)
        await asyncio.sleep(INTERVAL_SECONDS)


def start() -> asyncio.Task:
    return asyncio.create_task(_loop(), name="kwismo-campaign-scheduler")
