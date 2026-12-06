/**
 * Investments tab (fork): pure helpers shared by the page and its components.
 */
import type { IncomeKind, InvestmentAssetClass, InvestmentIndexCode } from '../types'

export type InvestmentPeriod = '12m' | 'ytd' | '2y' | '5y' | 'all'
export const PERIODS: InvestmentPeriod[] = ['12m', 'ytd', '2y', '5y', 'all']

export const INDEX_CODES: InvestmentIndexCode[] = ['CDI', 'SELIC', 'IPCA', 'IBOV', 'IFIX', 'SPX', 'USD']
export const DEFAULT_INDICES: InvestmentIndexCode[] = ['CDI', 'IPCA', 'IBOV']

export const CLASS_ORDER: InvestmentAssetClass[] = [
  'stocks_br', 'fiis', 'etfs', 'bdrs', 'stocks_us', 'treasury', 'fixed_income', 'funds', 'crypto', 'other',
]

export const CLASS_COLORS: Record<InvestmentAssetClass, string> = {
  stocks_br: '#6366f1',
  fiis: '#f59e0b',
  etfs: '#06b6d4',
  bdrs: '#8b5cf6',
  stocks_us: '#ec4899',
  treasury: '#10b981',
  fixed_income: '#22c55e',
  funds: '#64748b',
  crypto: '#f97316',
  other: '#94a3b8',
}

export const INDEX_COLORS: Record<InvestmentIndexCode | 'portfolio', string> = {
  portfolio: '#6366f1',
  CDI: '#10b981',
  SELIC: '#14b8a6',
  IPCA: '#f59e0b',
  IBOV: '#ef4444',
  IFIX: '#a855f7',
  SPX: '#3b82f6',
  USD: '#64748b',
}

/** First day of a period ending on `today` (YYYY-MM-DD), or null for "all". */
export function periodStart(period: InvestmentPeriod, today: string): string | null {
  const [y, m, d] = today.split('-').map(Number)
  if (period === 'all') return null
  if (period === 'ytd') return `${y}-01-01`
  const years = period === '12m' ? 1 : period === '2y' ? 2 : 5
  const year = y - years
  // Feb 29 in a year without one falls back to Feb 28
  const last = new Date(Date.UTC(year, m, 0)).getUTCDate()
  const day = Math.min(d, last)
  const next = new Date(Date.UTC(year, m - 1, day + 1))
  return next.toISOString().slice(0, 10)
}

export function parsePeriod(value: string | null): InvestmentPeriod {
  return (PERIODS as string[]).includes(value ?? '') ? (value as InvestmentPeriod) : '12m'
}

export function parseIndices(value: string | null): InvestmentIndexCode[] {
  if (value === null) return DEFAULT_INDICES
  return value.split(',').filter((c): c is InvestmentIndexCode => (INDEX_CODES as string[]).includes(c))
}

/** Decimal strings from the API as numbers for display. */
export function num(value: number | string | null | undefined): number {
  if (value == null) return 0
  const n = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(n) ? n : 0
}

export function formatPct(value: number | null | undefined, locale = 'en-US', signed = true): string {
  if (value == null || !Number.isFinite(value)) return '—'
  const text = new Intl.NumberFormat(locale, {
    style: 'percent',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
    signDisplay: signed ? 'exceptZero' : 'auto',
  }).format(value)
  return text
}

export function signClass(value: number | null | undefined): string {
  if (value == null || value === 0) return 'text-muted-foreground'
  return value > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
}

export const INCOME_KINDS: IncomeKind[] = ['dividend', 'jcp', 'income', 'amortization']
