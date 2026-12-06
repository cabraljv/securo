import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { investments as investmentsApi, type InvestmentsQuery } from '@/lib/api'
import { formatCompactCurrency } from '@/lib/format'
import { formatPct, num } from '@/lib/investments'
import { Skeleton } from '@/components/ui/skeleton'

interface Props {
  query: InvestmentsQuery
  fmt: (value: number) => string
  locale: string
  privacy: boolean
}

const KIND_COLORS: Record<string, string> = {
  dividend: '#6366f1',
  jcp: '#8b5cf6',
  income: '#f59e0b',
  amortization: '#64748b',
}

export function IncomeTab({ query, fmt, locale, privacy }: Props) {
  const { t } = useTranslation()
  const { data, isPending } = useQuery({
    queryKey: ['investments', 'income', query],
    queryFn: () => investmentsApi.income(query),
    placeholderData: (prev) => prev,
  })
  if (isPending || !data) return <Skeleton className="h-72 w-full rounded-xl" />
  const kinds = Array.from(new Set(data.months.flatMap((m) => Object.keys(m.by_kind))))
  const bars = data.months.map((m) => ({
    month: m.month,
    upcoming: num(m.upcoming),
    ...Object.fromEntries(
      kinds.map((k) => [k, num(m.by_kind[k as keyof typeof m.by_kind]) - (num(m.upcoming) > 0 && num(m.received) === 0 ? num(m.by_kind[k as keyof typeof m.by_kind]) : 0)]),
    ),
  }))
  const cards = [
    ['total12m', fmt(num(data.total_12m))],
    ['totalPeriod', fmt(num(data.total_period))],
    ['upcoming', fmt(num(data.upcoming_total))],
    ['monthlyAverage', fmt(num(data.total_12m) / 12)],
  ] as const
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {cards.map(([key, value]) => (
          <div key={key} className="bg-card rounded-xl border border-border p-4">
            <p className="text-xs text-muted-foreground">{t(`investments.income.${key}`)}</p>
            <p className="mt-1 text-xl font-semibold tabular-nums text-foreground">{value}</p>
          </div>
        ))}
      </div>
      <div className="bg-card rounded-xl border border-border p-4">
        <h2 className="mb-3 text-sm font-semibold text-foreground">{t('investments.income.byMonth')}</h2>
        <div className="h-64">
          {bars.length === 0 ? (
            <div className="flex h-full items-center justify-center text-sm text-muted-foreground">{t('investments.income.empty')}</div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bars} margin={{ top: 4, right: 8, left: 8, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} stroke="var(--muted-foreground)" />
                <YAxis
                  tickFormatter={(v: number) => (privacy ? '•••' : formatCompactCurrency(v, query.currency, locale))}
                  tick={{ fontSize: 11 }}
                  width={64}
                  stroke="var(--muted-foreground)"
                />
                <Tooltip
                  formatter={(value, name) => [fmt(Number(value)), name === 'upcoming' ? t('investments.income.upcoming') : t(`investments.incomeKinds.${String(name)}`)]}
                  contentStyle={{ background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }}
                />
                <Legend
                  formatter={(name) => (name === 'upcoming' ? t('investments.income.upcoming') : t(`investments.incomeKinds.${String(name)}`))}
                  wrapperStyle={{ fontSize: 12 }}
                />
                {kinds.map((k) => <Bar key={k} dataKey={k} stackId="i" fill={KIND_COLORS[k] ?? '#94a3b8'} />)}
                <Bar dataKey="upcoming" stackId="i" fill="#94a3b8" fillOpacity={0.5} radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
      <div className="bg-card rounded-xl border border-border">
        <h2 className="border-b border-border px-4 py-3 text-sm font-semibold text-foreground">{t('investments.income.byAsset')}</h2>
        {data.by_asset.length === 0 ? (
          <p className="p-8 text-center text-sm text-muted-foreground">{t('investments.income.empty')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-sm">
              <thead>
                <tr className="text-xs text-muted-foreground">
                  <th className="px-4 py-2 text-start font-medium">{t('investments.holdings.asset')}</th>
                  <th className="px-2 py-2 text-start font-medium">{t('investments.income.class')}</th>
                  <th className="px-2 py-2 text-end font-medium">{t('investments.income.totalPeriod')}</th>
                  <th className="px-2 py-2 text-end font-medium">{t('investments.income.total12m')}</th>
                  <th className="px-4 py-2 text-end font-medium">{t('investments.income.yieldOnCost')}</th>
                </tr>
              </thead>
              <tbody>
                {data.by_asset.map((row) => (
                  <tr key={row.asset_id} className="border-t border-border/60">
                    <td className="px-4 py-2 font-medium text-foreground">{row.ticker ?? row.name}</td>
                    <td className="px-2 py-2 text-muted-foreground">{t(`investments.classes.${row.asset_class}`)}</td>
                    <td className="px-2 py-2 text-end tabular-nums">{fmt(num(row.total))}</td>
                    <td className="px-2 py-2 text-end tabular-nums">{fmt(num(row.last_12m))}</td>
                    <td className="px-4 py-2 text-end tabular-nums">{formatPct(row.yield_on_cost, locale, false)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
