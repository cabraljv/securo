/**
 * The asset page (fork): one holding as an analysis — position, returns,
 * proventos with dividend yield, and the stored fundamentals.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import InvestmentAssetPage from '@/pages/investment-asset'
import { formatFundamental } from '@/lib/asset-fundamentals'
import { renderWithProviders } from '@/test/utils'
import type { InvestmentAssetAnalytics } from '@/types'

const api = vi.hoisted(() => ({
  investments: { asset: vi.fn(), rebuild: vi.fn() },
  assets: { addTransaction: vi.fn() },
}))
vi.mock('@/lib/api', () => ({ investments: api.investments, assets: api.assets }))
vi.mock('@/hooks/use-timezone', () => ({ useEffectiveTimezone: () => 'UTC' }))
vi.mock('@/lib/date-utils', async (orig) => ({
  ...(await orig<typeof import('@/lib/date-utils')>()),
  todayInTimezone: () => '2026-12-06',
}))
const workspace = vi.hoisted(() => ({ canWrite: true }))
vi.mock('@/contexts/workspace-context', () => ({ useWorkspace: () => workspace }))
vi.mock('@/hooks/use-display-locale', () => ({
  useDisplayLocale: () => 'en-US',
  useDateLocale: () => 'en-US',
}))
const privacy = vi.hoisted(() => ({ on: false }))
vi.mock('@/hooks/use-privacy-mode', () => ({
  usePrivacyMode: () => ({
    mask: (value: string) => (privacy.on ? '•••' : value),
    privacyMode: privacy.on,
    MASK: '•••',
  }),
}))

function analytics(overrides: Partial<InvestmentAssetAnalytics> = {}): InvestmentAssetAnalytics {
  return {
    asset_id: 'a1', name: 'Petrobras PN', ticker: 'PETR4', symbol: 'PETR4.SA', asset_class: 'stocks_br',
    currency: 'BRL', display_currency: 'BRL', logo_url: null, synced: true, is_archived: false, can_trade: true, closed: false,
    sell_date: null, maturity_date: null, issuer: null, rate: null, wallet: 'XP',
    quantity: '100', average_price: '30.00', current_price: '36.00', price_date: '2026-12-04', day_change_pct: 0.012,
    value: '3600.00', value_display: '3600.00', weight: 0.1, invested: '3000.00', gain: '600.00', gain_pct: 0.2,
    realized_gain: '0', total_bought: '3000.00', total_return: '900.00', total_return_pct: 0.3,
    first_trade_date: '2024-01-10', holding_days: 1059,
    income_received: '300.00', income_received_gross: '320.00', income_12m: '250.00', income_upcoming: '40.00',
    yield_on_cost_12m: 0.0833, dy_12m: 0.0694, dividends_per_share_12m: '2.50',
    dividend_years: [{ year: 2025, per_share: '3.10', yield_pct: 0.09 }, { year: 2026, per_share: '2.50', yield_pct: 0.0694 }],
    dividend_events: [],
    price_returns: { '1m': 0.02, '3m': -0.05, '6m': 0.1, '12m': 0.15, ytd: 0.12, since_first_trade: 0.2 },
    risk: { volatility_12m: 0.28, max_drawdown_12m: -0.18, high_52w: '38.00', low_52w: '29.00' },
    prices: [{ date: '2026-12-03', close: '35.50' }, { date: '2026-12-04', close: '36.00' }],
    position: [{ date: '2026-12-04', value: '3600.00', invested: '3000.00' }],
    trades: [{ date: '2024-01-10', kind: 'buy', quantity: '100', price: '30.00', total: '3000.00', old_units: null, new_units: null, source: 'investidor10', notes: null }],
    incomes: [],
    fundamentals: { trailingPE: 4.2, priceToBook: 1.1, returnOnEquity: 0.25, sector: 'Energy', longName: 'Petróleo Brasileiro S.A.' },
    fundamentals_as_of: '2026-12-05',
    ...overrides,
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  privacy.on = false
  workspace.canWrite = true
  api.investments.rebuild.mockResolvedValue({ rows: 0, dividends_detected: 0 })
  api.assets.addTransaction.mockResolvedValue({})
  api.investments.asset.mockResolvedValue(analytics())
})

const render = () =>
  renderWithProviders(<InvestmentAssetPage />, { route: '/investments/assets/a1', path: '/investments/assets/:assetId' })

describe('InvestmentAssetPage', () => {
  it('loads the asset from the route and shows its position and dividend yield', async () => {
    render()
    expect(await screen.findByRole('heading', { name: 'PETR4' })).toBeInTheDocument()
    expect(api.investments.asset).toHaveBeenCalledWith('a1')
    expect(screen.getByText('Petróleo Brasileiro S.A.')).toBeInTheDocument()
    expect(screen.getByText('DY (12m)')).toBeInTheDocument()
    expect(screen.getByText('6.94%')).toBeInTheDocument()
    expect(screen.getByText('+30.00%')).toBeInTheDocument()
  })

  it('lists only the fundamentals Yahoo sent', async () => {
    render()
    expect(await screen.findByText('P/E')).toBeInTheDocument()
    expect(screen.getByText('ROE')).toBeInTheDocument()
    expect(screen.getByText('25.00%')).toBeInTheDocument()
    expect(screen.queryByText('EV/EBITDA')).not.toBeInTheDocument()
  })

  it('says fundamentals are on the way before the first daily update', async () => {
    api.investments.asset.mockResolvedValue(analytics({ fundamentals: null, fundamentals_as_of: null }))
    render()
    expect(await screen.findByText(/next daily market update/)).toBeInTheDocument()
  })

  it('hides amounts in privacy mode but keeps prices', async () => {
    privacy.on = true
    render()
    await screen.findByRole('heading', { name: 'PETR4' })
    expect(screen.queryByText('R$3,600.00')).not.toBeInTheDocument()
    expect(screen.getAllByText('R$36.00').length).toBeGreaterThan(0)
  })
})

describe('InvestmentAssetPage trades', () => {
  it('records a buy from the asset page and rebuilds the snapshots', async () => {
    const user = userEvent.setup()
    render()
    await user.click(await screen.findByRole('button', { name: /^Buy$/ }))
    await user.type(screen.getByLabelText('Quantity'), '10')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(api.assets.addTransaction).toHaveBeenCalledWith('a1', {
        kind: 'buy', quantity: 10, price: 36, fee: 0, date: '2026-12-06',
      }),
    )
    await waitFor(() => expect(api.investments.rebuild).toHaveBeenCalled())
  })

  it('hides the trade buttons where the API refuses trades by hand', async () => {
    api.investments.asset.mockResolvedValue(analytics({ can_trade: false }))
    render()
    await screen.findByRole('heading', { name: 'PETR4' })
    expect(screen.queryByRole('button', { name: /^Sell$/ })).not.toBeInTheDocument()
  })

  it('hides the trade buttons without write access', async () => {
    workspace.canWrite = false
    render()
    await screen.findByRole('heading', { name: 'PETR4' })
    expect(screen.queryByRole('button', { name: /^Buy$/ })).not.toBeInTheDocument()
  })
})

describe('formatFundamental', () => {
  it('reads Yahoo percent fields in their own unit', () => {
    expect(formatFundamental(0.25, 'pct', 'BRL', 'en-US')).toBe('25.00%')
    expect(formatFundamental(6.5, 'pctRaw', 'BRL', 'en-US')).toBe('6.50%')
    expect(formatFundamental(4.2, 'ratio', 'BRL', 'en-US')).toBe('4.20')
  })
})
