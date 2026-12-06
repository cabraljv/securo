import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { investments as investmentsApi, type InvestmentsQuery } from '@/lib/api'
import { INDEX_CODES, INDEX_COLORS, formatPct, signClass } from '@/lib/investments'
import type { InvestmentIndexCode } from '@/types'
import { cn } from '@/lib/utils'
import { Skeleton } from '@/components/ui/skeleton'

interface Props {
  query: InvestmentsQuery
  indices: InvestmentIndexCode[]
  onIndicesChange: (codes: InvestmentIndexCode[]) => void
  locale: string
}

export function ReturnsVsIndices({ query, indices, onIndicesChange, locale }: Props) {
  const { t } = useTranslation()
  const { data, isPending } = useQuery({
    queryKey: ['investments', 'returns', query],
    // Every index is asked for once; the chips only show or hide them
    queryFn: () => investmentsApi.returns(query, INDEX_CODES),
    placeholderData: (prev) => prev,
  })
  const available = new Set(data?.available_indices ?? [])
  const shown = indices.filter((c) => available.has(c))
  const points = (data?.points ?? []).map((p) => ({ date: p.date, portfolio: p.portfolio, ...p.indices }))
  const toggle = (code: InvestmentIndexCode) =>
    onIndicesChange(indices.includes(code) ? indices.filter((c) => c !== code) : [...indices, code])
  const label = (key: string) => (key === 'portfolio' ? t('investments.returns.portfolio') : t(`investments.indices.${key}`))

  return (
    <div className="bg-card rounded-xl border border-border p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="me-2 text-sm font-semibold text-foreground">{t('investments.returns.title')}</h2>
        <span className="flex items-center gap-1.5 rounded-full border border-border px-2.5 py-0.5 text-xs">
          <span className="h-2 w-2 rounded-full" style={{ background: INDEX_COLORS.portfolio }} />
          {label('portfolio')}
          <span className={cn('tabular-nums font-medium', signClass(data?.totals.portfolio))}>
            {formatPct(data?.totals.portfolio, locale)}
          </span>
        </span>
        {INDEX_CODES.map((code) => {
          const on = shown.includes(code)
          const disabled = !!data && !available.has(code)
          return (
            <button
              key={code}
              type="button"
              disabled={disabled}
              onClick={() => toggle(code)}
              aria-pressed={on}
              title={disabled ? t('investments.returns.noData') : undefined}
              className={cn(
                'flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs transition-colors',
                on ? 'border-foreground/30 bg-muted text-foreground' : 'border-border text-muted-foreground hover:text-foreground',
                disabled && 'opacity-40',
              )}
            >
              <span className="h-2 w-2 rounded-full" style={{ background: on ? INDEX_COLORS[code] : 'var(--muted-foreground)' }} />
              {label(code)}
              {on && <span className="tabular-nums">{formatPct(data?.totals[code], locale)}</span>}
            </button>
          )
        })}
      </div>
      <div className="h-72">
        {isPending ? (
          <Skeleton className="h-full w-full" />
        ) : points.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-muted-foreground">{t('investments.empty')}</div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ top: 4, right: 8, left: 8, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={32} stroke="var(--muted-foreground)" />
              <YAxis
                tickFormatter={(v: number) => formatPct(v, locale, false)}
                tick={{ fontSize: 11 }}
                width={64}
                stroke="var(--muted-foreground)"
              />
              <ReferenceLine y={0} stroke="var(--muted-foreground)" strokeOpacity={0.4} />
              <Tooltip
                formatter={(value, name) => [formatPct(Number(value), locale), label(String(name))]}
                contentStyle={{ background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }}
                labelStyle={{ color: 'var(--foreground)' }}
              />
              <Line dataKey="portfolio" stroke={INDEX_COLORS.portfolio} strokeWidth={2.5} dot={false} connectNulls />
              {shown.map((code) => (
                <Line key={code} dataKey={code} stroke={INDEX_COLORS[code]} strokeWidth={1.5} dot={false} connectNulls />
              ))}
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  )
}
