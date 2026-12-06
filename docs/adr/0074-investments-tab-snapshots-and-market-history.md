# 0074. The Investments tab reads persisted daily snapshots built from shared market history

- Status: Accepted
- Date: 2026-12-06
- Extends: [0008](0008-money-and-currencies.md), [0016](0016-outbound-calls-and-no-telemetry.md), [0025](0025-performance-benchmark-sources.md)
- Origin: `docs/rfc-investments-tab.md`

## Context

The Investments tab shows wealth evolution (invested against market value), returns against CDI, IPCA, Ibovespa and others, month-by-month returns, allocation, holdings by class and proventos, in BRL or in USD. A return that ignores deposits and withdrawals is wrong, and recomputing a multi-year daily series on every request for every holding is slow. Most real portfolios arrive from a bank connection (Pluggy) with no buy or sell ledger: only a balance per sync and a quantity. Proventos were nowhere: an asset transaction is a trade, and a dividend is income, not a change in position.

## Decision

- **Shared market history.** `market_prices` (daily closes), `market_dividends` (per-share dividends by ex date) and `index_values` (CDI, Selic, IPCA, Ibovespa, IFIX, S&P 500 and PTAX) carry no `workspace_id`: they are public data, fetched once per symbol however many workspaces hold it, and listed as global in `backend/tests/test_workspace_boundary_schema.py`. `backend/app/services/market_history_service.py` fills them from Yahoo Finance (stocks, FIIs, ETFs, BDRs, US stocks, crypto; a synced B3 holding gets `CODE.SA` from its code) and from the Tesouro Direto CSV, with a backfill the first time a symbol appears; `backend/app/services/index_service.py` fills the indices from the BCB SGS series and Yahoo. Screens never call a source.
- **Quotas, persisted.** `backend/app/services/portfolio_snapshot_service.py` writes `portfolio_snapshots`: per workspace, per scope (the whole portfolio or one asset group), per day and per currency (BRL and USD), the market value, the invested amount, the day's net flow, the proventos and a quota. The quota moves by `(V − F) / V₋₁` each day, so deposits and withdrawals don't count as return and proventos (counted as outflows) do. Holdings with a ledger are replayed from their buys, sells and splits at the stored close; synced holdings are valued from `asset_values`, moved daily by the close times the quantity between syncs, with quantity changes (or a fixed-income balance falling) as the flows. Snapshots are derived data: rebuilt by `rebuild_portfolio_snapshots` four times a day, by `ensure_fresh` when stale under a row lock on the workspace, and by `POST /api/investments/rebuild`; the backup leaves them out.
- **Proventos have their own table.** `asset_incomes` holds dividends, JCP, FII distributions and amortizations with gross, tax and net amounts, ex and pay dates. `backend/app/services/income_service.py` detects them from `market_dividends` (units held the day before the ex date times the amount per share), and a deleted detected row stays as dismissed so the next detection doesn't bring it back. Keeping them out of `asset_transactions` keeps the quantity replay and the average price untouched by income.
- **The dollar is the daily PTAX.** With `FX_PTAX_ENABLED`, the BCB's PTAX selling rate goes to `index_values` and fills `fx_rates` for days that have no rate; a value and a flow are converted at their own day's rate. The USD view is offered only when every currency held has a rate.
- **Switches.** `MARKET_HISTORY_ENABLED` turns on the daily `refresh_market_history` job and the backfills; `FX_PTAX_ENABLED` turns on PTAX; the benchmark indices also need `PERFORMANCE_BENCHMARKS_ENABLED` (ADR 0025). All are off by default. With them off the tab still works on the prices already stored. The routes live in `backend/app/api/investments.py`, inside the assets module, reads on `current_workspace` and writes on `current_writable_workspace`, mapped to the `assets` access-token scope.

## Consequences

- New outbound calls, all behind the switches above: Yahoo Finance daily history and dividends of held symbols (`backend/app/providers/market_history.py`, throttled through `market_data_guard`), the Tesouro Direto price CSV, and the BCB SGS series for CDI, Selic, IPCA and PTAX.
- The tab reads one row per day; a change to a holding's history shows after the next rebuild (at most ten minutes later on a read, or at once with Recalculate).
- A symbol Yahoo doesn't know has no history: its value stays at the stored prices and the page names it.
- Price and index tables grow with the number of distinct symbols, not workspaces.

## Enforced by

`backend/tests/test_investments.py`: quotas don't move with a deposit, proventos count as return, synced holdings get a symbol and daily values, dividends are detected once and a dismissed one stays dismissed, the routes answer per workspace and a viewer cannot write. `backend/tests/test_workspace_boundary_schema.py` lists the three global tables. `backend/tests/test_schema_matches_migrations_postgres.py` checks migration `h002`. `frontend/src/pages/investments.test.tsx` and `frontend/src/lib/investments.test.ts` cover the page.

## Addendum: asset page (2026-12-06)

Each holding has a page (`/investments/assets/:id`, `GET /api/investments/assets/{id}`) with its price history, buys and sells, returns, volatility and drawdown, proventos, dividend yield and Yahoo's fundamentals. Fundamentals are stored per symbol in the global `market_fundamentals` table by the daily market-history job (one row per symbol, replaced once a day), so the page, like the rest of the tab, only reads stored data.
