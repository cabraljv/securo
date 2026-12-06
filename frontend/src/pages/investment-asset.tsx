/**
 * Asset page (fork): one holding of the Investments tab, as an analysis.
 * Price history with the buys and sells on it, the position over time,
 * returns and risk, proventos and dividend yield, and the fundamentals the
 * daily job stored. Every number comes from `GET /investments/assets/:id`.
 */
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Minus, Plus, RefreshCw } from 'lucide-react'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { investments as investmentsApi } from '@/lib/api'
import { extractApiError } from '@/lib/api-errors'
import { formatCompactCurrency, formatCurrency, formatUnits } from '@/lib/format'
import { CLASS_COLORS, formatPct, num, signClass } from '@/lib/investments'
import { cn } from '@/lib/utils'
import { todayInTimezone } from '@/lib/date-utils'
import { useEffectiveTimezone } from '@/hooks/use-timezone'
import { useWorkspace } from '@/contexts/workspace-context'
import { useDisplayLocale } from '@/hooks/use-display-locale'
import { usePrivacyMode } from '@/hooks/use-privacy-mode'
import type { InvestmentAssetAnalytics } from '@/types'
import { FUNDAMENTAL_SECTIONS, formatFundamental } from '@/lib/asset-fundamentals'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { AssetHistoryChart } from '@/components/investments/asset-history-chart'
import { TradeDialog, type TradeKind } from '@/components/investments/trade-dialog'

export default function InvestmentAssetPage() {
  const { t } = useTranslation()
  const { assetId = '' } = useParams()
  const locale = useDisplayLocale()
  const { mask, privacyMode } = usePrivacyMode()
  const { canWrite } = useWorkspace()
  const today = todayInTimezone(useEffectiveTimezone())
  const [trade, setTrade] = useState<TradeKind | null>(null)
  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ['investments', 'asset', assetId],
    queryFn: () => investmentsApi.asset(assetId),
    enabled: Boolean(assetId),
  })

  const back = (
    <Link to="/investments?tab=holdings" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
      <ArrowLeft size={14} /> {t('investments.asset.back')}
    </Link>
  )
  if (isPending) {
    return (
      <div className="space-y-4">
        {back}
        <Skeleton className="h-16 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    )
  }
  if (isError || !data) {
    return (
      <div className="space-y-4">
        {back}
        <div className="bg-card rounded-xl border border-border p-6 text-center text-sm text-muted-foreground">
          {extractApiError(error, t('common.error'))}
          <Button variant="outline" size="sm" className="ms-3" onClick={() => refetch()}>{t('common.retry')}</Button>
        </div>
      </div>
    )
  }

  const money = (value: number | string | null | undefined, currency = data.currency) =>
    value == null ? '—' : mask(formatCurrency(num(value), currency, locale))
  const price = (value: number | string | null | undefined) =>
    value == null ? '—' : formatCurrency(num(value), data.currency, locale)
  const fmtNative = (value: number) => formatCurrency(value, data.currency, locale)
  const date = (value: string | null) => (value ? new Date(value + 'T00:00:00').toLocaleDateString(locale) : '—')
  const title = data.ticker ?? data.name

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {back}
        {canWrite && data.can_trade && (
          <div className="ms-auto flex flex-wrap items-center gap-2">
            <Button size="sm" className="h-8 gap-1.5 bg-emerald-600 text-white hover:bg-emerald-700" onClick={() => setTrade('buy')}>
              <Plus size={14} /> {t('investments.asset.trade.buy')}
            </Button>
            <Button size="sm" variant="outline" className="h-8 gap-1.5" onClick={() => setTrade('sell')} disabled={data.closed}>
              <Minus size={14} /> {t('investments.asset.trade.sell')}
            </Button>
          </div>
        )}
      </div>
      <Header data={data} title={title} locale={locale} price={price} date={date} />
      <TradeDialog
        open={trade !== null}
        assetId={data.asset_id}
        title={title}
        currency={data.currency}
        synced={data.synced}
        initialKind={trade ?? 'buy'}
        defaultPrice={data.current_price == null ? null : num(data.current_price)}
        today={today}
        locale={locale}
        onClose={() => setTrade(null)}
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label={t('investments.asset.kpi.position')} value={data.closed ? t('investments.asset.closed') : money(data.value)}>
          {data.quantity != null && (
            <span>{t('investments.asset.kpi.units', { n: formatUnits(num(data.quantity), locale) })}</span>
          )}
          {data.weight != null && <span>{t('investments.asset.kpi.weight', { pct: formatPct(data.weight, locale, false) })}</span>}
        </Kpi>
        <Kpi label={t('investments.asset.kpi.invested')} value={money(data.invested)}>
          {data.average_price != null && <span>{t('investments.asset.kpi.average', { price: price(data.average_price) })}</span>}
          {data.total_bought != null && <span>{t('investments.asset.kpi.totalBought', { value: money(data.total_bought) })}</span>}
        </Kpi>
        <Kpi
          label={t('investments.asset.kpi.result')}
          value={money(data.gain)}
          valueClass={signClass(data.gain == null ? null : num(data.gain))}
        >
          {data.gain_pct != null && <span className={signClass(data.gain_pct)}>{formatPct(data.gain_pct, locale)}</span>}
          {data.realized_gain != null && num(data.realized_gain) !== 0 && (
            <span>{t('investments.asset.kpi.realized', { value: money(data.realized_gain) })}</span>
          )}
        </Kpi>
        <Kpi
          label={t('investments.asset.kpi.totalReturn')}
          value={money(data.total_return)}
          valueClass={signClass(data.total_return == null ? null : num(data.total_return))}
          hint={t('investments.asset.kpi.totalReturnHint')}
        >
          {data.total_return_pct != null && <span className={signClass(data.total_return_pct)}>{formatPct(data.total_return_pct, locale)}</span>}
          {data.holding_days != null && <span>{t('investments.asset.kpi.since', { date: date(data.first_trade_date), n: data.holding_days })}</span>}
        </Kpi>
      </div>

      <AssetHistoryChart data={data} fmtNative={fmtNative} locale={locale} privacy={privacyMode} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={t('investments.asset.returns.title')}>
          {Object.keys(data.price_returns).length === 0 ? (
            <Empty>{t('investments.asset.returns.none')}</Empty>
          ) : (
            <div className="grid grid-cols-3 gap-3 sm:grid-cols-6">
              {(['1m', '3m', '6m', '12m', 'ytd', 'since_first_trade'] as const).map((k) => (
                <Stat key={k} label={t(`investments.asset.returns.${k}`)} value={formatPct(data.price_returns[k], locale)} valueClass={signClass(data.price_returns[k])} />
              ))}
            </div>
          )}
          <p className="mt-3 text-xs text-muted-foreground">{t('investments.asset.returns.hint')}</p>
        </Card>
        <Card title={t('investments.asset.risk.title')}>
          {data.risk.volatility_12m == null && data.risk.high_52w == null ? (
            <Empty>{t('investments.asset.returns.none')}</Empty>
          ) : (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Stat label={t('investments.asset.risk.volatility')} value={formatPct(data.risk.volatility_12m, locale, false)} />
              <Stat label={t('investments.asset.risk.drawdown')} value={formatPct(data.risk.max_drawdown_12m, locale)} valueClass={signClass(data.risk.max_drawdown_12m)} />
              <Stat label={t('investments.asset.risk.high')} value={price(data.risk.high_52w)} />
              <Stat label={t('investments.asset.risk.low')} value={price(data.risk.low_52w)} />
            </div>
          )}
        </Card>
      </div>

      <Dividends data={data} locale={locale} money={money} date={date} />
      <Fundamentals data={data} locale={locale} date={date} />
      <Trades data={data} locale={locale} money={money} price={price} date={date} />
    </div>
  )
}

function Header({
  data, title, locale, price, date,
}: {
  data: InvestmentAssetAnalytics
  title: string
  locale: string
  price: (v: number | string | null) => string
  date: (v: string | null) => string
}) {
  const { t } = useTranslation()
  const longName = typeof data.fundamentals?.longName === 'string' ? data.fundamentals.longName : null
  const subtitle = [longName ?? (data.name !== title ? data.name : null), data.issuer, data.rate].filter(Boolean).join(' · ')
  const sector = [data.fundamentals?.sector, data.fundamentals?.industry, data.fundamentals?.category].filter((v) => typeof v === 'string')
  return (
    <div className="bg-card flex flex-wrap items-center gap-4 rounded-xl border border-border p-4">
      {data.logo_url ? (
        <img src={data.logo_url} alt="" className="h-12 w-12 rounded-full bg-muted object-contain" onError={(e) => { e.currentTarget.style.display = 'none' }} />
      ) : (
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-sm font-semibold text-white" style={{ background: CLASS_COLORS[data.asset_class] }}>
          {title.slice(0, 2).toUpperCase()}
        </span>
      )}
      <div className="min-w-0 flex-1 basis-48">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="max-w-full truncate text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
          <span className="rounded-full px-2 py-0.5 text-xs font-medium text-white" style={{ background: CLASS_COLORS[data.asset_class] }}>
            {t(`investments.classes.${data.asset_class}`)}
          </span>
          {data.wallet && <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">{data.wallet}</span>}
          {data.synced && (
            <span className="flex items-center gap-1 text-xs text-muted-foreground" title={t('investments.holdings.synced')}>
              <RefreshCw size={12} /> {t('investments.holdings.synced')}
            </span>
          )}
          {data.closed && <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">{t('investments.asset.closed')}</span>}
        </div>
        {subtitle && <p className="truncate text-sm text-muted-foreground">{subtitle}</p>}
        {(sector.length > 0 || data.maturity_date) && (
          <p className="text-xs text-muted-foreground">
            {sector.join(' · ')}
            {data.maturity_date && <> {sector.length > 0 && '· '}{t('investments.asset.maturity', { date: date(data.maturity_date) })}</>}
          </p>
        )}
      </div>
      <div className="w-full text-start sm:w-auto sm:text-end">
        <p className="whitespace-nowrap text-2xl font-semibold tabular-nums text-foreground">{price(data.current_price)}</p>
        <p className="text-xs text-muted-foreground">
          {data.day_change_pct != null && (
            <span className={cn('me-2 tabular-nums', signClass(data.day_change_pct))}>{formatPct(data.day_change_pct, locale)}</span>
          )}
          {data.price_date && t('investments.asset.priceDate', { date: date(data.price_date) })}
        </p>
      </div>
    </div>
  )
}

function Dividends({
  data, locale, money, date,
}: {
  data: InvestmentAssetAnalytics
  locale: string
  money: (v: number | string | null | undefined, currency?: string) => string
  date: (v: string | null) => string
}) {
  const { t } = useTranslation()
  const years = data.dividend_years.map((y) => ({ year: String(y.year), perShare: num(y.per_share), yield: y.yield_pct }))
  const hasAny = years.length > 0 || data.incomes.length > 0
  return (
    <Card title={t('investments.asset.dividends.title')}>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <Stat label={t('investments.asset.dividends.dy12m')} value={formatPct(data.dy_12m, locale, false)} hint={t('investments.asset.dividends.dyHint')} />
        <Stat
          label={t('investments.asset.dividends.perShare12m')}
          value={data.dividends_per_share_12m == null ? '—' : formatCurrency(num(data.dividends_per_share_12m), data.currency, locale)}
        />
        <Stat label={t('investments.asset.dividends.yieldOnCost')} value={formatPct(data.yield_on_cost_12m, locale, false)} hint={t('investments.asset.dividends.yieldOnCostHint')} />
        <Stat label={t('investments.asset.dividends.received12m')} value={money(data.income_12m)} />
        <Stat label={t('investments.asset.dividends.receivedTotal')} value={money(data.income_received)} />
        <Stat label={t('investments.asset.dividends.upcoming')} value={money(data.income_upcoming)} />
      </div>
      {!hasAny ? (
        <Empty>{t('investments.asset.dividends.none')}</Empty>
      ) : (
        <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
          {years.length > 0 && (
            <div className="h-56">
              <p className="mb-1 text-xs font-medium text-muted-foreground">{t('investments.asset.dividends.byYear')}</p>
              <ResponsiveContainer width="100%" height="90%">
                <ComposedChart data={years} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
                  <XAxis dataKey="year" tick={{ fontSize: 11 }} stroke="var(--muted-foreground)" />
                  <YAxis yAxisId="ps" tickFormatter={(v: number) => formatCompactCurrency(v, data.currency, locale)} tick={{ fontSize: 11 }} width={60} stroke="var(--muted-foreground)" />
                  <YAxis yAxisId="dy" orientation="right" tickFormatter={(v: number) => formatPct(v, locale, false)} tick={{ fontSize: 11 }} width={56} stroke="var(--muted-foreground)" />
                  <Tooltip
                    formatter={(value, name) =>
                      name === 'yield'
                        ? [formatPct(Number(value), locale, false), t('investments.asset.dividends.yield')]
                        : [formatCurrency(Number(value), data.currency, locale), t('investments.asset.dividends.perShare')]
                    }
                    contentStyle={{ background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }}
                  />
                  <Bar yAxisId="ps" dataKey="perShare" fill="#10b981" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Line yAxisId="dy" dataKey="yield" stroke="#f59e0b" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
          {data.incomes.length > 0 && (
            <div className="max-h-64 overflow-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-card">
                  <tr className="text-xs text-muted-foreground">
                    <th className="py-1.5 text-start font-medium">{t('investments.ledger.payDate')}</th>
                    <th className="py-1.5 text-start font-medium">{t('investments.ledger.kind')}</th>
                    <th className="py-1.5 text-end font-medium">{t('investments.ledger.exDate')}</th>
                    <th className="py-1.5 text-end font-medium">{t('investments.ledger.perUnit')}</th>
                    <th className="py-1.5 text-end font-medium">{t('investments.asset.dividends.net')}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.incomes.map((inc) => {
                    const upcoming = inc.pay_date > new Date().toISOString().slice(0, 10)
                    return (
                      <tr key={inc.id} className="border-t border-border/60">
                        <td className="py-1.5 tabular-nums">
                          {date(inc.pay_date)}
                          {upcoming && <span className="ms-1.5 rounded bg-amber-500/15 px-1 text-[10px] text-amber-700 dark:text-amber-300">{t('investments.income.upcoming')}</span>}
                        </td>
                        <td className="py-1.5">{t(`investments.incomeKinds.${inc.kind}`)}</td>
                        <td className="py-1.5 text-end tabular-nums text-muted-foreground">{date(inc.ex_date)}</td>
                        <td className="py-1.5 text-end tabular-nums">
                          {inc.amount_per_unit == null ? '—' : formatCurrency(num(inc.amount_per_unit), inc.currency, locale)}
                        </td>
                        <td className="py-1.5 text-end tabular-nums font-medium">{money(inc.amount, inc.currency)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}

function Fundamentals({ data, locale, date }: { data: InvestmentAssetAnalytics; locale: string; date: (v: string | null) => string }) {
  const { t } = useTranslation()
  if (!data.symbol || data.asset_class === 'treasury') return null
  const f = data.fundamentals ?? {}
  const currency = typeof f.currency === 'string' ? f.currency : data.currency
  const sections = FUNDAMENTAL_SECTIONS.map((s) => ({ ...s, fields: s.fields.filter(([k]) => f[k] != null && f[k] !== 0) })).filter((s) => s.fields.length > 0)
  const summary = typeof f.longBusinessSummary === 'string' ? f.longBusinessSummary : null
  return (
    <Card
      title={t('investments.asset.fundamentals.title')}
      aside={data.fundamentals_as_of ? t('investments.asset.fundamentals.asOf', { date: date(data.fundamentals_as_of) }) : undefined}
    >
      {sections.length === 0 ? (
        <Empty>{data.fundamentals_as_of ? t('investments.asset.fundamentals.none') : t('investments.asset.fundamentals.pending')}</Empty>
      ) : (
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {sections.map((s) => (
            <div key={s.key}>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t(`investments.asset.fundamentals.sections.${s.key}`)}</p>
              <dl className="space-y-1.5">
                {s.fields.map(([k, kind]) => (
                  <div key={k} className="flex items-baseline justify-between gap-3 text-sm">
                    <dt className="text-muted-foreground">{t(`investments.asset.fundamentals.fields.${k}`)}</dt>
                    <dd className="tabular-nums font-medium text-foreground">{formatFundamental(f[k], kind, currency, locale)}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>
      )}
      {summary && (
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer text-muted-foreground">{t('investments.asset.fundamentals.about')}</summary>
          <p className="mt-2 text-muted-foreground">{summary}</p>
        </details>
      )}
      <p className="mt-3 text-xs text-muted-foreground">{t('investments.asset.fundamentals.source')}</p>
    </Card>
  )
}

function Trades({
  data, locale, money, price, date,
}: {
  data: InvestmentAssetAnalytics
  locale: string
  money: (v: number | string | null | undefined) => string
  price: (v: number | string | null) => string
  date: (v: string | null) => string
}) {
  const { t } = useTranslation()
  if (data.trades.length === 0) return null
  const rows = [...data.trades].reverse()
  return (
    <Card title={t('investments.asset.trades.title', { n: data.trades.length })}>
      <div className="max-h-80 overflow-auto">
        <table className="w-full min-w-[560px] text-sm">
          <thead className="sticky top-0 bg-card">
            <tr className="text-xs text-muted-foreground">
              <th className="py-1.5 text-start font-medium">{t('investments.ledger.date')}</th>
              <th className="py-1.5 text-start font-medium">{t('investments.ledger.kind')}</th>
              <th className="py-1.5 text-end font-medium">{t('investments.holdings.quantity')}</th>
              <th className="py-1.5 text-end font-medium">{t('investments.asset.trades.price')}</th>
              <th className="py-1.5 text-end font-medium">{t('investments.asset.trades.total')}</th>
              <th className="py-1.5 ps-3 text-start font-medium">{t('investments.asset.trades.notes')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((tr, i) => (
              <tr key={`${tr.date}-${i}`} className="border-t border-border/60">
                <td className="py-1.5 tabular-nums">{date(tr.date)}</td>
                <td className={cn('py-1.5', tr.kind === 'buy' ? 'text-emerald-600 dark:text-emerald-400' : tr.kind === 'sell' ? 'text-rose-600 dark:text-rose-400' : '')}>
                  {t(`investments.tradeKinds.${tr.kind}`)}
                </td>
                <td className="py-1.5 text-end tabular-nums">
                  {tr.kind === 'split' ? `${tr.old_units}:${tr.new_units}` : tr.quantity == null ? '—' : formatUnits(num(tr.quantity), locale)}
                </td>
                <td className="py-1.5 text-end tabular-nums">{price(tr.price)}</td>
                <td className="py-1.5 text-end tabular-nums">{money(tr.total)}</td>
                <td className="max-w-[18rem] truncate py-1.5 ps-3 text-xs text-muted-foreground" title={tr.notes ?? undefined}>{tr.notes ?? ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Card({ title, aside, children }: { title: string; aside?: string; children: ReactNode }) {
  return (
    <section className="bg-card rounded-xl border border-border p-4">
      <div className="mb-3 flex items-baseline gap-2">
        <h2 className="text-sm font-semibold text-foreground">{title}</h2>
        {aside && <span className="ms-auto text-xs text-muted-foreground">{aside}</span>}
      </div>
      {children}
    </section>
  )
}

function Kpi({ label, value, valueClass, hint, children }: { label: string; value: string; valueClass?: string; hint?: string; children?: ReactNode }) {
  return (
    <div className="bg-card rounded-xl border border-border p-4" title={hint}>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className={cn('mt-1 whitespace-nowrap text-xl font-semibold tabular-nums text-foreground', valueClass)}>{value}</p>
      <div className="mt-1 flex flex-wrap gap-x-3 text-xs tabular-nums text-muted-foreground">{children}</div>
    </div>
  )
}

function Stat({ label, value, valueClass, hint }: { label: string; value: string; valueClass?: string; hint?: string }) {
  return (
    <div title={hint}>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className={cn('text-base font-semibold tabular-nums text-foreground', valueClass)}>{value}</p>
    </div>
  )
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-muted-foreground">{children}</p>
}
