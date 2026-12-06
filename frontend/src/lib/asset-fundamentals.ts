/** Yahoo fundamentals on the asset page (fork): which fields to show and in what unit. */
import { formatCompactCurrency, formatCurrency } from '@/lib/format'
import { formatPct } from '@/lib/investments'

export type FieldKind = 'ratio' | 'pct' | 'pctRaw' | 'money' | 'compact' | 'count' | 'num'

/** Yahoo fields by section, and how each is sent: `pct` as a fraction, `pctRaw` already in percent. */
export const FUNDAMENTAL_SECTIONS: { key: string; fields: [string, FieldKind][] }[] = [
  {
    key: 'valuation',
    fields: [
      ['trailingPE', 'ratio'], ['forwardPE', 'ratio'], ['priceToBook', 'ratio'], ['priceToSalesTrailing12Months', 'ratio'],
      ['enterpriseToEbitda', 'ratio'], ['bookValue', 'money'], ['trailingEps', 'money'], ['forwardEps', 'money'],
    ],
  },
  {
    key: 'profitability',
    fields: [
      ['returnOnEquity', 'pct'], ['returnOnAssets', 'pct'], ['grossMargins', 'pct'], ['operatingMargins', 'pct'],
      ['ebitdaMargins', 'pct'], ['profitMargins', 'pct'], ['revenueGrowth', 'pct'], ['earningsGrowth', 'pct'],
    ],
  },
  {
    key: 'dividends',
    fields: [
      ['trailingAnnualDividendYield', 'pct'], ['fiveYearAvgDividendYield', 'pctRaw'], ['trailingAnnualDividendRate', 'money'],
      ['payoutRatio', 'pct'],
    ],
  },
  {
    key: 'health',
    fields: [['debtToEquity', 'pctRaw'], ['currentRatio', 'ratio'], ['totalRevenue', 'compact'], ['netIncomeToCommon', 'compact']],
  },
  {
    key: 'fund',
    fields: [['netExpenseRatio', 'pctRaw'], ['totalAssets', 'compact'], ['ytdReturn', 'pctRaw'], ['threeYearAverageReturn', 'pct'], ['fiveYearAverageReturn', 'pct']],
  },
  {
    key: 'market',
    fields: [
      ['marketCap', 'compact'], ['enterpriseValue', 'compact'], ['beta', 'num'], ['beta3Year', 'num'],
      ['fiftyTwoWeekHigh', 'money'], ['fiftyTwoWeekLow', 'money'], ['fiftyDayAverage', 'money'], ['twoHundredDayAverage', 'money'],
      ['averageVolume', 'count'], ['sharesOutstanding', 'count'], ['circulatingSupply', 'count'], ['maxSupply', 'count'], ['volume24Hr', 'compact'],
    ],
  },
]

export function formatFundamental(value: number | string, kind: FieldKind, currency: string, locale: string): string {
  if (typeof value === 'string') return value
  switch (kind) {
    case 'pct':
      return formatPct(value, locale, false)
    case 'pctRaw':
      return formatPct(value / 100, locale, false)
    case 'money':
      return formatCurrency(value, currency, locale)
    case 'compact':
      return formatCompactCurrency(value, currency, locale)
    case 'count':
      return new Intl.NumberFormat(locale, { notation: 'compact', maximumFractionDigits: 2 }).format(value)
    case 'ratio':
    case 'num':
      return new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value)
  }
}
