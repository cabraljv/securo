import { Fragment } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { investments as investmentsApi, type InvestmentsQuery } from '@/lib/api'
import { formatPct } from '@/lib/investments'
import { cn } from '@/lib/utils'
import { Skeleton } from '@/components/ui/skeleton'

interface Props {
  query: InvestmentsQuery
  locale: string
}

function tone(value: number | null) {
  if (value == null) return 'text-muted-foreground/50'
  if (value > 0) return 'text-emerald-700 dark:text-emerald-400 bg-emerald-500/10'
  if (value < 0) return 'text-rose-700 dark:text-rose-400 bg-rose-500/10'
  return 'text-muted-foreground'
}

export function MonthlyReturnsTable({ query, locale }: Props) {
  const { t } = useTranslation()
  const { data, isPending } = useQuery({
    queryKey: ['investments', 'monthly', query.currency, query.group_id ?? null],
    queryFn: () => investmentsApi.monthlyReturns(query),
  })
  const monthNames = Array.from({ length: 12 }, (_, m) =>
    new Intl.DateTimeFormat(locale, { month: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(2020, m, 1))),
  )
  const pct = (v: number | null) => (v == null ? '—' : formatPct(v, locale).replace('%', ''))
  return (
    <div className="bg-card min-w-0 rounded-xl border border-border p-4">
      <h2 className="mb-3 text-sm font-semibold text-foreground">{t('investments.monthly.title')}</h2>
      {isPending ? (
        <Skeleton className="h-32 w-full" />
      ) : !data || data.years.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted-foreground">{t('investments.empty')}</p>
      ) : (
        <div
          className="-mx-4 overflow-x-auto px-4 [background:linear-gradient(to_right,var(--card)_30%,transparent)_left_center/2rem_100%_no-repeat_local,linear-gradient(to_left,var(--card)_30%,transparent)_right_center/2rem_100%_no-repeat_local,radial-gradient(farthest-side_at_0_50%,rgb(0_0_0/0.28),transparent)_left_center/0.6rem_100%_no-repeat_scroll,radial-gradient(farthest-side_at_100%_50%,rgb(0_0_0/0.28),transparent)_right_center/0.6rem_100%_no-repeat_scroll]"
        >
          <table className="w-full min-w-[760px] text-xs tabular-nums">
            <thead>
              <tr className="text-muted-foreground">
                <th className="py-1.5 pe-2 text-start font-medium">{t('investments.monthly.year')}</th>
                <th className="py-1.5 pe-2 text-start font-medium" aria-hidden="true" />
                {monthNames.map((m) => <th key={m} className="py-1.5 px-1 text-end font-medium capitalize">{m}</th>)}
                <th className="py-1.5 px-1 text-end font-medium">{t('investments.monthly.yearTotal')}</th>
                <th className="py-1.5 ps-1 text-end font-medium">{t('investments.monthly.accumulated')}</th>
              </tr>
            </thead>
            <tbody>
              {data.years.map((y) => (
                <Fragment key={y.year}>
                  <tr className="border-t border-border">
                    <td rowSpan={2} className="py-1.5 pe-2 font-semibold text-foreground">{y.year}</td>
                    <td className="py-1 pe-2 text-muted-foreground">{t('investments.returns.portfolio')}</td>
                    {y.months.map((v, i) => (
                      <td key={i} className="px-0.5 py-0.5 text-end">
                        <span className={cn('inline-block min-w-[3.2rem] rounded px-1 py-0.5', tone(v))}>{pct(v)}</span>
                      </td>
                    ))}
                    <td className="px-0.5 text-end"><span className={cn('inline-block rounded px-1 py-0.5 font-semibold', tone(y.year_return))}>{pct(y.year_return)}</span></td>
                    <td className="ps-0.5 text-end"><span className={cn('inline-block rounded px-1 py-0.5', tone(y.accumulated))}>{pct(y.accumulated)}</span></td>
                  </tr>
                  <tr>
                    <td className="py-1 pe-2 text-muted-foreground">{t('investments.indices.CDI')}</td>
                    {y.cdi_months.map((v, i) => (
                      <td key={i} className="px-1 py-0.5 text-end text-muted-foreground">{pct(v)}</td>
                    ))}
                    <td className="px-1 text-end text-muted-foreground">{pct(y.cdi_year)}</td>
                    <td aria-hidden="true" />
                  </tr>
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
