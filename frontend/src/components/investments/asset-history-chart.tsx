import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { dateTickFormatter } from '@/lib/date-utils'
import { formatCompactCurrency } from '@/lib/format'
import { num } from '@/lib/investments'
import { cn } from '@/lib/utils'
import type { InvestmentAssetAnalytics } from '@/types'

const HISTORY_RANGES = ['6m', '1y', '2y', '5y', 'all'] as const
type HistoryRange = (typeof HISTORY_RANGES)[number]
const RANGE_DAYS: Record<HistoryRange, number | null> = { '6m': 182, '1y': 365, '2y': 730, '5y': 1826, all: null }

/** First date shown for a range ending on `last` (YYYY-MM-DD). */
function rangeStart(range: HistoryRange, last: string): string | null {
  const days = RANGE_DAYS[range]
  if (days === null) return null
  const d = new Date(last + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() - days)
  return d.toISOString().slice(0, 10)
}

interface Props {
  data: InvestmentAssetAnalytics
  fmtNative: (value: number) => string
  locale: string
  privacy: boolean
}

type View = 'price' | 'position'

export function AssetHistoryChart({ data, fmtNative, locale, privacy }: Props) {
  const { t } = useTranslation()
  const hasPrices = data.prices.length > 0
  const [view, setView] = useState<View>(hasPrices ? 'price' : 'position')
  const [range, setRange] = useState<HistoryRange>('1y')

  const points = useMemo(() => {
    if (view === 'price') {
      const buys = new Map<string, number>()
      const sells = new Map<string, number>()
      for (const tr of data.trades) {
        if (tr.price == null) continue
        ;(tr.kind === 'buy' ? buys : sells).set(tr.date, num(tr.price))
      }
      return data.prices.map((p) => ({
        date: p.date,
        close: num(p.close),
        buy: buys.get(p.date) ?? null,
        sell: sells.get(p.date) ?? null,
      }))
    }
    return data.position.map((p) => ({
      date: p.date,
      value: num(p.value),
      invested: p.invested == null ? null : num(p.invested),
    }))
  }, [data, view])

  const last = points.length ? points[points.length - 1].date : null
  const start = last ? rangeStart(range, last) : null
  const shown = start ? points.filter((p) => p.date >= start) : points
  const tickDate = dateTickFormatter(shown.map((p) => p.date), locale)
  const tick = (v: number) => (privacy && view === 'position' ? '•••' : formatCompactCurrency(v, data.currency, locale))
  const average = data.average_price == null ? null : num(data.average_price)

  return (
    <div className="bg-card rounded-xl border border-border p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex rounded-lg bg-muted p-0.5 text-xs" role="tablist">
          {(['price', 'position'] as const).map((v) => (
            <button
              key={v}
              type="button"
              role="tab"
              aria-selected={view === v}
              disabled={v === 'price' && !hasPrices}
              onClick={() => setView(v)}
              className={cn(
                'rounded-md px-2.5 py-1 transition-colors disabled:opacity-40',
                view === v ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {t(`investments.asset.chart.${v}`)}
            </button>
          ))}
        </div>
        <div className="ms-auto flex rounded-lg bg-muted p-0.5 text-xs">
          {HISTORY_RANGES.map((r) => (
            <button
              key={r}
              type="button"
              aria-pressed={range === r}
              onClick={() => setRange(r)}
              className={cn(
                'rounded-md px-2.5 py-1 transition-colors',
                range === r ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {t(`investments.asset.ranges.${r}`)}
            </button>
          ))}
        </div>
      </div>
      <div className="h-80">
        {shown.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-muted-foreground">{t('investments.asset.noHistory')}</div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={shown} margin={{ top: 8, right: 8, left: 8, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
              <XAxis dataKey="date" tickFormatter={tickDate} tick={{ fontSize: 11 }} minTickGap={32} stroke="var(--muted-foreground)" />
              <YAxis
                tickFormatter={tick}
                tick={{ fontSize: 11 }}
                width={72}
                stroke="var(--muted-foreground)"
                domain={view === 'price' ? ['auto', 'auto'] : [0, 'auto']}
              />
              <Tooltip
                labelFormatter={(label) => new Date(String(label) + 'T00:00:00').toLocaleDateString(locale)}
                formatter={(value, name) => [
                  privacy && view === 'position' ? '•••' : fmtNative(Number(value)),
                  t(`investments.asset.chart.series.${String(name)}`),
                ]}
                labelStyle={{ color: 'var(--foreground)' }}
                contentStyle={{ background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }}
              />
              {view === 'price' ? (
                <>
                  <Line dataKey="close" type="monotone" stroke="#6366f1" strokeWidth={2} dot={false} isAnimationActive={false} />
                  {average != null && average > 0 && (
                    <ReferenceLine
                      y={average}
                      stroke="#f59e0b"
                      strokeDasharray="4 4"
                      label={{ value: t('investments.asset.chart.average'), position: 'insideTopLeft', fontSize: 11, fill: '#f59e0b' }}
                    />
                  )}
                  {/* Trades as dots on lines with no stroke: the tooltip skips their empty days, which Scatter does not. */}
                  <Line dataKey="buy" stroke="none" dot={{ r: 4, fill: '#10b981', stroke: '#10b981' }} activeDot={{ r: 5 }} legendType="none" isAnimationActive={false} />
                  <Line dataKey="sell" stroke="none" dot={{ r: 4, fill: '#f43f5e', stroke: '#f43f5e' }} activeDot={{ r: 5 }} legendType="none" isAnimationActive={false} />
                </>
              ) : (
                <>
                  <Area dataKey="invested" type="stepAfter" fill="#6366f1" fillOpacity={0.12} stroke="#6366f1" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  <Line dataKey="value" type="monotone" stroke="#10b981" strokeWidth={2} dot={false} isAnimationActive={false} />
                </>
              )}
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </div>
      {view === 'price' && data.trades.some((tr) => tr.kind !== 'split') && (
        <div className="mt-2 flex flex-wrap gap-4 text-xs text-muted-foreground">
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-emerald-500" /> {t('investments.asset.chart.series.buy')}</span>
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-rose-500" /> {t('investments.asset.chart.series.sell')}</span>
        </div>
      )}
    </div>
  )
}
