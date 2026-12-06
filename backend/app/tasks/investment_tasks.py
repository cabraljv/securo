"""Daily jobs of the investments tab (fork).

* ``refresh_market_history``: closes and dividends of every held symbol into
  ``market_prices`` / ``market_dividends``, then the dividend detection
  (``MARKET_HISTORY_ENABLED``);
* ``sync_indices``: CDI, Selic, IPCA, Ibovespa, IFIX, S&P 500 and the PTAX
  dollar into ``index_values`` (``MARKET_HISTORY_ENABLED``,
  ``FX_PTAX_ENABLED``);
* ``rebuild_snapshots``: every workspace's ``portfolio_snapshots``, after
  the prices and indices of the day.

Only scheduled when their switch is on (``app.worker``).
"""

import asyncio
import logging
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.app_clock import use_timezone
from app.core.config import get_settings
from app.core.row_security import workspace_makers
from app.worker import celery_app

logger = logging.getLogger(__name__)


def _make_session_maker():
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _refresh_market_history() -> dict:
    from sqlalchemy import select

    from app.models.workspace import Workspace
    from app.services import income_service, market_history_service

    engine, session_maker = _make_session_maker()
    try:
        makers = await workspace_makers(session_maker)
        symbols: dict[str, date] = {}
        for maker in makers:
            async with maker() as session, use_timezone(session, fresh=True):
                for symbol, since in (await market_history_service.held_symbols(session)).items():
                    symbols[symbol] = min(since, symbols.get(symbol, since))
        async with session_maker() as session, use_timezone(session, fresh=True):
            stats = await market_history_service.refresh_symbols(session, symbols)
            stats["fundamentals"] = (await market_history_service.refresh_fundamentals(session, symbols))["symbols"]
        detected = 0
        for maker in makers:
            async with maker() as session, use_timezone(session, fresh=True):
                for workspace_id in (await session.execute(select(Workspace.id))).scalars().all():
                    try:
                        detected += await income_service.detect_dividends(session, workspace_id)
                    except Exception:  # noqa: BLE001
                        await session.rollback()
                        logger.exception("Dividend detection failed for workspace %s", workspace_id)
        stats["dividends_detected"] = detected
        return stats
    finally:
        await engine.dispose()


@celery_app.task(name="app.tasks.investment_tasks.refresh_market_history")
def refresh_market_history() -> dict:
    if not get_settings().market_history_enabled:
        return {"skipped": True}
    try:
        result = asyncio.run(_refresh_market_history())
    except Exception:
        logger.exception("Market history refresh failed")
        return {"error": True}
    logger.info("Market history refresh: %s", result)
    return result


async def _sync_indices() -> dict:
    from app.services import index_service

    engine, session_maker = _make_session_maker()
    try:
        async with session_maker() as session, use_timezone(session, fresh=True):
            return await index_service.sync_all(session)
    finally:
        await engine.dispose()


@celery_app.task(name="app.tasks.investment_tasks.sync_indices")
def sync_indices() -> dict:
    settings = get_settings()
    if not (settings.market_history_enabled or settings.fx_ptax_enabled):
        return {"skipped": True}
    try:
        result = asyncio.run(_sync_indices())
    except Exception:
        logger.exception("Index sync failed")
        return {"error": True}
    logger.info("Index sync: %s", result)
    return result


async def _rebuild_snapshots() -> dict:
    from app.services import portfolio_snapshot_service

    engine, session_maker = _make_session_maker()
    try:
        total = {"workspaces": 0, "rows": 0, "failed": 0}
        for maker in await workspace_makers(session_maker):
            async with maker() as session, use_timezone(session, fresh=True):
                done = await portfolio_snapshot_service.rebuild_all(session)
            for key, count in done.items():
                total[key] = total.get(key, 0) + count
        return total
    finally:
        await engine.dispose()


@celery_app.task(name="app.tasks.investment_tasks.rebuild_snapshots")
def rebuild_snapshots() -> dict:
    try:
        result = asyncio.run(_rebuild_snapshots())
    except Exception:
        logger.exception("Snapshot rebuild failed")
        return {"error": True}
    logger.info("Snapshot rebuild: %s", result)
    return result
