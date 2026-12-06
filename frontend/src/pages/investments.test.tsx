/**
 * The investments page (fork): the summary cards read the snapshot summary,
 * the holdings tab groups positions by class, and the notices explain what is
 * missing (price history off, symbols without history, no dollar rate).
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen } from '@testing-library/react'

import InvestmentsPage from '@/pages/investments'
import { renderWithProviders } from '@/test/utils'
import type { InvestmentsHoldings, InvestmentsSummary } from '@/types'

const api = vi.hoisted(() => ({
  investments: {
    summary: vi.fn(),
    evolution: vi.fn(),
    returns: vi.fn(),
    monthlyReturns: vi.fn(),
    allocation: vi.fn(),
    holdings: vi.fn(),
    income: vi.fn(),
    incomes: vi.fn(),
    rebuild: vi.fn(),
  },
  assetGroups: { list: vi.fn() },
  assets: { list: vi.fn(), allTransactions: vi.fn() },
}))

vi.mock('@/lib/api', () => ({
  investments: api.investments,
  assetGroups: api.assetGroups,
  assets: api.assets,
}))
vi.mock('@/hooks/use-display-locale', () => ({
  useDisplayLocale: () => 'en-US',
  useDateLocale: () => 'en-US',
}))
vi.mock('@/hooks/use-privacy-mode', () => ({
  usePrivacyMode: () => ({ mask: (value: string) => value, privacyMode: false, MASK: '***' }),
}))
vi.mock('@/hooks/use-timezone', () => ({ useEffectiveTimezone: () => 'UTC' }))
vi.mock('@/contexts/workspace-context', () => ({
  useWorkspace: () => ({ canWrite: true }),
}))

function summary(overrides: Partial<InvestmentsSummary> = {}): InvestmentsSummary {
  return {
    currency: 'BRL',
    available_currencies: ['BRL', 'USD'],
    as_of: '2026-12-04',
    first_date: '2025-01-02',
    market_value: '12500.00',
    invested: '10000.00',
    gain: '2500.00',
    gain_pct: 0.25,
    period_start: '2025-12-04',
    period_return: 0.1234,
    period_gain: '1300.00',
    income_12m: '480.00',
    income_period: '480.00',
    market_history_enabled: true,
    fx_ptax_enabled: true,
    missing_history: [],
    ...overrides,
  }
}

const holdings: InvestmentsHoldings = {
  currency: 'BRL',
  total: '12500.00',
  classes: [
    {
      asset_class: 'fiis',
      value: '12500.00',
      invested: '10000.00',
      gain: '2500.00',
      weight: 1,
      holdings: [
        {
          asset_id: 'a1', name: 'HGLG11', ticker: 'HGLG11', symbol: 'HGLG11.SA', logo_url: null,
          asset_class: 'fiis', currency: 'BRL', quantity: '100', average_price: '100.00',
          current_price: '125.00', value_native: '12500.00', value: '12500.00', invested: '10000.00',
          gain: '2500.00', gain_pct: 0.25, day_change_pct: 0.01, weight: 1, weight_in_class: 1,
          income_12m: '480.00', synced: false,
        },
      ],
    },
  ],
}

beforeEach(() => {
  vi.clearAllMocks()
  api.investments.summary.mockResolvedValue(summary())
  api.investments.evolution.mockResolvedValue({ currency: 'BRL', granularity: 'month', points: [] })
  api.investments.returns.mockResolvedValue({
    currency: 'BRL', start: null, end: null, points: [], totals: {}, available_indices: [],
  })
  api.investments.monthlyReturns.mockResolvedValue({ currency: 'BRL', years: [] })
  api.investments.allocation.mockResolvedValue({ currency: 'BRL', total: '0', by_class: [], by_asset: [] })
  api.investments.holdings.mockResolvedValue(holdings)
  api.assetGroups.list.mockResolvedValue([])
})

describe('InvestmentsPage', () => {
  it('shows the summary cards from the snapshot summary', async () => {
    renderWithProviders(<InvestmentsPage />, { route: '/investments' })
    expect(await screen.findByText('Total value')).toBeInTheDocument()
    expect(screen.getByText('Capital gain')).toBeInTheDocument()
    expect(await screen.findByText(/12\.34%/)).toBeInTheDocument()
  })

  it('says when the daily price history is off', async () => {
    api.investments.summary.mockResolvedValue(summary({ market_history_enabled: false }))
    renderWithProviders(<InvestmentsPage />, { route: '/investments' })
    expect(await screen.findByText(/Daily price history is off/)).toBeInTheDocument()
  })

  it('names the symbols still waiting for price history', async () => {
    api.investments.summary.mockResolvedValue(summary({ missing_history: ['PETR4.SA'] }))
    renderWithProviders(<InvestmentsPage />, { route: '/investments' })
    expect(await screen.findByText(/PETR4\.SA/)).toBeInTheDocument()
  })

  it('groups holdings by asset class on the holdings tab', async () => {
    renderWithProviders(<InvestmentsPage />, { route: '/investments?tab=holdings' })
    expect(await screen.findByText('FIIs')).toBeInTheDocument()
    expect(screen.getAllByText('HGLG11').length).toBeGreaterThan(0)
    expect(api.investments.holdings).toHaveBeenCalledWith(expect.objectContaining({ currency: 'BRL' }))
  })
})
