import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { investments as investmentsApi, type InvestmentsQuery } from '@/lib/api'
import { formatCurrency, formatUnits } from '@/lib/format'
import { CLASS_COLORS, formatPct, num, signClass } from '@/lib/investments'
import { cn } from '@/lib/utils'
import { Skeleton } from '@/components/ui/skeleton'

interface Props {
  query: InvestmentsQuery
  fmt: (value: number) => string
  mask: (value: string) => string
  locale: string
}

export function HoldingsByClass({ query, fmt, mask, locale }: Props) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { data, isPending } = useQuery({
    queryKey: ['investments', 'holdings', query.currency, query.group_id ?? null],
    queryFn: () => investmentsApi.holdings(query),
  })
  if (isPending) return <Skeleton className="h-64 w-full rounded-xl" />
  if (!data || data.classes.length === 0) {
    return <div className="bg-card rounded-xl border border-border p-10 text-center text-sm text-muted-foreground">{t('investments.holdings.empty')}</div>
  }
  const native = (value: number | string | null, currency: string) =>
    value == null ? '—' : mask(formatCurrency(num(value), currency, locale))
  return (
    <div className="space-y-4">
      {data.classes.map((cls) => (
        <div key={cls.asset_class} className="bg-card rounded-xl border border-border">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-border px-4 py-3">
            <span className="h-3 w-3 rounded-full" style={{ background: CLASS_COLORS[cls.asset_class] }} />
            <h3 className="text-sm font-semibold text-foreground">{t(`investments.classes.${cls.asset_class}`)}</h3>
            <span className="text-xs text-muted-foreground">{t('investments.holdings.count', { n: cls.holdings.length })}</span>
            <span className="ms-auto text-sm font-semibold tabular-nums text-foreground">{fmt(num(cls.value))}</span>
            {cls.gain != null && (
              <span className={cn('text-xs tabular-nums', signClass(num(cls.gain)))}>{fmt(num(cls.gain))}</span>
            )}
            <span className="text-xs tabular-nums text-muted-foreground">{formatPct(cls.weight, locale, false)}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-sm">
              <thead>
                <tr className="text-xs text-muted-foreground">
                  <th className="px-4 py-2 text-start font-medium">{t('investments.holdings.asset')}</th>
                  <th className="px-2 py-2 text-end font-medium">{t('investments.holdings.quantity')}</th>
                  <th className="px-2 py-2 text-end font-medium">{t('investments.holdings.averagePrice')}</th>
                  <th className="px-2 py-2 text-end font-medium">{t('investments.holdings.currentPrice')}</th>
                  <th className="px-2 py-2 text-end font-medium">{t('investments.holdings.change')}</th>
                  <th className="px-2 py-2 text-end font-medium">{t('investments.holdings.balance')}</th>
                  <th className="px-2 py-2 text-end font-medium">{t('investments.holdings.result')}</th>
                  <th className="px-2 py-2 text-end font-medium">{t('investments.holdings.weight')}</th>
                  <th className="px-4 py-2 text-end font-medium">{t('investments.holdings.weightInClass')}</th>
                </tr>
              </thead>
              <tbody>
                {cls.holdings.map((h) => (
                  <tr
                    key={h.asset_id}
                    className="cursor-pointer border-t border-border/60 hover:bg-muted/40"
                    onClick={() => navigate(`/investments/assets/${h.asset_id}`)}
                  >
                    <td className="px-4 py-2">
                      <div className="flex items-center gap-2 min-w-0">
                        {h.logo_url ? (
                          <img src={h.logo_url} alt="" className="h-6 w-6 rounded-full bg-muted object-contain" onError={(e) => { e.currentTarget.style.display = 'none' }} />
                        ) : (
                          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold text-white" style={{ background: CLASS_COLORS[h.asset_class] }}>
                            {(h.ticker ?? h.name).slice(0, 2).toUpperCase()}
                          </span>
                        )}
                        <div className="min-w-0">
                          <Link
                            to={`/investments/assets/${h.asset_id}`}
                            onClick={(e) => e.stopPropagation()}
                            className="block truncate font-medium text-foreground hover:underline"
                          >
                            {h.ticker ?? h.name}
                          </Link>
                          {h.ticker && h.ticker !== h.name && <p className="truncate text-xs text-muted-foreground">{h.name}</p>}
                        </div>
                        {h.synced && (
                          <span title={t('investments.holdings.synced')} aria-label={t('investments.holdings.synced')}>
                            <RefreshCw size={12} className="shrink-0 text-muted-foreground" />
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-2 py-2 text-end tabular-nums">{h.quantity != null ? formatUnits(num(h.quantity), locale) : '—'}</td>
                    <td className="px-2 py-2 text-end tabular-nums">{native(h.average_price, h.currency)}</td>
                    <td className="px-2 py-2 text-end tabular-nums">{native(h.current_price, h.currency)}</td>
                    <td className={cn('px-2 py-2 text-end tabular-nums', signClass(h.day_change_pct))}>{formatPct(h.day_change_pct, locale)}</td>
                    <td className="px-2 py-2 text-end tabular-nums font-medium text-foreground">{fmt(num(h.value))}</td>
                    <td className={cn('px-2 py-2 text-end tabular-nums', signClass(h.gain == null ? null : num(h.gain)))}>
                      {h.gain == null ? '—' : (
                        <>
                          {fmt(num(h.gain))}
                          <span className="block text-xs">{formatPct(h.gain_pct, locale)}</span>
                        </>
                      )}
                    </td>
                    <td className="px-2 py-2 text-end tabular-nums">{formatPct(h.weight, locale, false)}</td>
                    <td className="px-4 py-2 text-end tabular-nums text-muted-foreground">{formatPct(h.weight_in_class, locale, false)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  )
}
