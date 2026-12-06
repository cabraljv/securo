import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { investments as investmentsApi, type InvestmentsQuery } from '@/lib/api'
import { CLASS_COLORS, formatPct, num } from '@/lib/investments'
import { cn } from '@/lib/utils'
import { Skeleton } from '@/components/ui/skeleton'

interface Props {
  query: InvestmentsQuery
  fmt: (value: number) => string
  locale: string
}

const ASSET_PALETTE = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#06b6d4', '#8b5cf6', '#ec4899', '#22c55e', '#f97316', '#64748b']

export function AllocationDonut({ query, fmt, locale }: Props) {
  const { t } = useTranslation()
  const [view, setView] = useState<'class' | 'asset'>('class')
  const { data, isPending } = useQuery({
    queryKey: ['investments', 'allocation', query.currency, query.group_id ?? null],
    queryFn: () => investmentsApi.allocation(query),
  })
  const raw = view === 'class' ? data?.by_class ?? [] : data?.by_asset ?? []
  // Past ten assets the rest becomes "others"
  const slices = raw.slice(0, 10).map((s, i) => ({
    key: s.key,
    name: view === 'class' ? t(`investments.classes.${s.asset_class}`) : s.label,
    value: num(s.value),
    weight: s.weight,
    color: view === 'class' ? CLASS_COLORS[s.asset_class] : ASSET_PALETTE[i % ASSET_PALETTE.length],
  }))
  if (raw.length > 10) {
    const rest = raw.slice(10)
    slices.push({
      key: 'rest',
      name: t('investments.allocation.others'),
      value: rest.reduce((a, s) => a + num(s.value), 0),
      weight: rest.reduce((a, s) => a + s.weight, 0),
      color: '#94a3b8',
    })
  }
  return (
    <div className="bg-card min-w-0 rounded-xl border border-border p-4">
      <div className="mb-3 flex items-center gap-2">
        <h2 className="text-sm font-semibold text-foreground">{t('investments.allocation.title')}</h2>
        <div className="ms-auto flex rounded-lg bg-muted p-0.5 text-xs">
          {(['class', 'asset'] as const).map((v) => (
            <button
              key={v}
              type="button"
              onClick={() => setView(v)}
              className={cn(
                'rounded-md px-2.5 py-1 transition-colors',
                view === v ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {t(`investments.allocation.by_${v}`)}
            </button>
          ))}
        </div>
      </div>
      {isPending ? (
        <Skeleton className="h-56 w-full" />
      ) : slices.length === 0 ? (
        <p className="py-10 text-center text-sm text-muted-foreground">{t('investments.empty')}</p>
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] items-center gap-4 sm:grid-cols-[200px_minmax(0,1fr)]">
          <div className="relative mx-auto aspect-square w-full max-w-[200px]">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={slices}
                  dataKey="value"
                  nameKey="name"
                  innerRadius="68%"
                  outerRadius="100%"
                  stroke="none"
                  isAnimationActive={false}
                  onClick={() => view === 'class' && setView('asset')}
                >
                  {slices.map((s) => <Cell key={s.key} fill={s.color} className="cursor-pointer" />)}
                </Pie>
                <Tooltip
                  formatter={(value, name) => [fmt(Number(value)), String(name)]}
                  contentStyle={{ background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
              <p className="text-[11px] text-muted-foreground">{t('investments.cards.marketValue')}</p>
              <p className="text-base font-semibold tabular-nums text-foreground">{fmt(num(data?.total))}</p>
            </div>
          </div>
          <ul className="space-y-1.5 text-sm">
            {slices.map((s) => (
              <li key={s.key} className="flex min-w-0 items-center gap-2">
                <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: s.color }} />
                <span className="min-w-0 truncate text-foreground">{s.name}</span>
                <span className="ms-auto shrink-0 tabular-nums text-muted-foreground">{fmt(s.value)}</span>
                <span className="w-14 text-end tabular-nums font-medium text-foreground">{formatPct(s.weight, locale, false)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
