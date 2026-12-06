import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { investments as investmentsApi, type InvestmentsQuery } from '@/lib/api'
import { formatCompactCurrency } from '@/lib/format'
import { num } from '@/lib/investments'
import { cn } from '@/lib/utils'
import { Skeleton } from '@/components/ui/skeleton'

interface Props {
  query: InvestmentsQuery
  fmt: (value: number) => string
  locale: string
  privacy: boolean
}

export function WealthEvolutionChart({ query, fmt, locale, privacy }: Props) {
  const { t } = useTranslation()
  const [granularity, setGranularity] = useState<'month' | 'day'>('month')
  const { data, isPending } = useQuery({
    queryKey: ['investments', 'evolution', query, granularity],
    queryFn: () => investmentsApi.evolution(query, granularity),
    placeholderData: (prev) => prev,
  })
  const points = (data?.points ?? []).map((p) => {
    const invested = num(p.invested)
    const value = num(p.market_value)
    return {
      date: p.date,
      label: granularity === 'month' ? p.date.slice(0, 7) : p.date,
      invested,
      gain: Math.max(value - invested, 0),
      loss: Math.min(value - invested, 0),
      value,
    }
  })
  const tick = (v: number) => (privacy ? '•••' : formatCompactCurrency(v, query.currency, locale))
  return (
    <div className="bg-card rounded-xl border border-border p-4">
      <div className="mb-3 flex items-center gap-2">
        <h2 className="text-sm font-semibold text-foreground">{t('investments.evolution.title')}</h2>
        <div className="ms-auto flex rounded-lg bg-muted p-0.5 text-xs">
          {(['month', 'day'] as const).map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => setGranularity(g)}
              className={cn(
                'rounded-md px-2.5 py-1 transition-colors',
                granularity === g ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {t(`investments.evolution.${g}`)}
            </button>
          ))}
        </div>
      </div>
      <div className="h-72">
        {isPending ? (
          <Skeleton className="h-full w-full" />
        ) : points.length === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-muted-foreground">{t('investments.empty')}</div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={points} margin={{ top: 4, right: 8, left: 8, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} minTickGap={24} stroke="var(--muted-foreground)" />
              <YAxis tickFormatter={tick} tick={{ fontSize: 11 }} width={72} stroke="var(--muted-foreground)" />
              <Tooltip
                formatter={(value, name) => [fmt(Number(value)), t(`investments.evolution.${String(name)}`)]}
                labelStyle={{ color: 'var(--foreground)' }}
                contentStyle={{ background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }}
              />
              <Legend formatter={(name) => t(`investments.evolution.${String(name)}`)} wrapperStyle={{ fontSize: 12 }} />
              {granularity === 'month' ? (
                <>
                  <Bar dataKey="invested" stackId="w" fill="#6366f1" radius={[0, 0, 0, 0]} />
                  <Bar dataKey="gain" stackId="w" fill="#10b981" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="loss" stackId="w" fill="#f43f5e" />
                </>
              ) : (
                <>
                  <Area dataKey="invested" type="stepAfter" fill="#6366f1" fillOpacity={0.15} stroke="#6366f1" strokeWidth={1.5} dot={false} />
                  <Line dataKey="value" type="monotone" stroke="#10b981" strokeWidth={2} dot={false} />
                </>
              )}
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  )
}
