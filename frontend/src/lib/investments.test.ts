import { describe, expect, it } from 'vitest'
import { formatPct, num, parseIndices, parsePeriod, periodStart } from './investments'

describe('periodStart', () => {
  it('goes back whole years and starts the day after', () => {
    expect(periodStart('12m', '2026-12-06')).toBe('2025-12-07')
    expect(periodStart('5y', '2026-12-06')).toBe('2021-12-07')
    expect(periodStart('ytd', '2026-12-06')).toBe('2026-01-01')
    expect(periodStart('all', '2026-12-06')).toBeNull()
  })
  it('handles the end of February', () => {
    expect(periodStart('12m', '2028-02-29')).toBe('2027-03-01')
  })
})

describe('parsers', () => {
  it('falls back to 12 months and the default indices', () => {
    expect(parsePeriod('bogus')).toBe('12m')
    expect(parsePeriod('5y')).toBe('5y')
    expect(parseIndices(null)).toEqual(['CDI', 'IPCA', 'IBOV'])
    expect(parseIndices('SPX,NOPE,USD')).toEqual(['SPX', 'USD'])
    expect(parseIndices('')).toEqual([])
  })
  it('reads decimal strings', () => {
    expect(num('12.50')).toBe(12.5)
    expect(num(null)).toBe(0)
    expect(formatPct(0.1234)).toBe('+12.34%')
    expect(formatPct(null)).toBe('—')
  })
})
