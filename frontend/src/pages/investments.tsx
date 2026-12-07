/**
 * Investments (fork): the portfolio as a wallet tracker. Wealth evolution
 * (invested vs market value), returns against indices, month-by-month
 * returns, allocation, holdings by asset class, proventos and the ledger,
 * in BRL or USD. Currency, period, wallet and tab live in the URL.
 */
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { AlertTriangle, ListOrdered, PieChart, RefreshCw, Wallet, Coins } from 'lucide-react'
import { assetGroups as assetGroupsApi, investments as investmentsApi, type InvestmentsQuery } from '@/lib/api'
import { extractApiError } from '@/lib/api-errors'
import { formatCurrency } from '@/lib/format'
import { todayInTimezone } from '@/lib/date-utils'
import { PERIODS, parseIndices, parsePeriod, periodStart } from '@/lib/investments'
import { cn } from '@/lib/utils'
import { useDisplayLocale } from '@/hooks/use-display-locale'
import { usePrivacyMode } from '@/hooks/use-privacy-mode'
import { useEffectiveTimezone } from '@/hooks/use-timezone'
import { useWorkspace } from '@/contexts/workspace-context'
import type { InvestmentCurrency, InvestmentIndexCode } from '@/types'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { SummaryCards } from '@/components/investments/summary-cards'
import { WealthEvolutionChart } from '@/components/investments/wealth-evolution-chart'
import { ReturnsVsIndices } from '@/components/investments/returns-vs-indices'
import { MonthlyReturnsTable } from '@/components/investments/monthly-returns-table'
import { AllocationDonut } from '@/components/investments/allocation-donut'
import { HoldingsByClass } from '@/components/investments/holdings-by-class'
import { IncomeTab } from '@/components/investments/income-tab'
import { LedgerTab } from '@/components/investments/ledger-tab'

const TABS = ['summary', 'holdings', 'income', 'ledger'] as const
type Tab = (typeof TABS)[number]
const TAB_ICONS = { summary: PieChart, holdings: Wallet, income: Coins, ledger: ListOrdered }
const ALL_WALLETS = '__all__'

export default function InvestmentsPage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { canWrite } = useWorkspace()
  const { mask, privacyMode } = usePrivacyMode()
  const locale = useDisplayLocale()
  const timeZone = useEffectiveTimezone()
  const today = todayInTimezone(timeZone)
  const [searchParams, setSearchParams] = useSearchParams()

  const tab: Tab = (TABS as readonly string[]).includes(searchParams.get('tab') ?? '') ? (searchParams.get('tab') as Tab) : 'summary'
  const currency: InvestmentCurrency = searchParams.get('currency') === 'USD' ? 'USD' : 'BRL'
  const period = parsePeriod(searchParams.get('period'))
  const groupId = searchParams.get('wallet')
  const indices = parseIndices(searchParams.get('indices'))
  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(searchParams)
    if (value === null) next.delete(key)
    else next.set(key, value)
    setSearchParams(next, { replace: true })
  }

  const query: InvestmentsQuery = {
    currency,
    start: periodStart(period, today),
    end: null,
    group_id: groupId,
  }
  const fmt = (value: number) => mask(formatCurrency(value, currency, locale))

  const { data: summary, isError, error, refetch } = useQuery({
    queryKey: ['investments', 'summary', query],
    queryFn: () => investmentsApi.summary(query),
    placeholderData: (prev) => prev,
  })
  const { data: wallets = [] } = useQuery({
    queryKey: ['asset-groups'],
    queryFn: () => assetGroupsApi.list(),
  })
  const rebuild = useMutation({
    mutationFn: () => investmentsApi.rebuild(),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['investments'] })
      toast.success(t('investments.rebuilt', { n: res.dividends_detected }))
    },
    onError: (err) => toast.error(extractApiError(err, t('common.error'))),
  })

  const usdAvailable = !summary || summary.available_currencies.includes('USD') || summary.as_of === null
  const showUsdWarning = currency === 'USD' && summary && summary.as_of !== null && !summary.available_currencies.includes('USD')

  return (
    <div className="min-w-0 space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="me-3 text-2xl font-semibold tracking-tight text-foreground">{t('investments.title')}</h1>
        <div className="flex rounded-lg bg-muted p-0.5">
          {TABS.map((key) => {
            const Icon = TAB_ICONS[key]
            return (
              <button
                key={key}
                type="button"
                onClick={() => setParam('tab', key === 'summary' ? null : key)}
                className={cn(
                  'flex items-center gap-1.5 rounded-md px-3 py-1 text-sm transition-colors',
                  tab === key ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                <Icon size={14} /> {t(`investments.tabs.${key}`)}
              </button>
            )
          })}
        </div>
        <div className="ms-auto flex flex-wrap items-center gap-2">
          {wallets.length > 0 && (
            <Select value={groupId ?? ALL_WALLETS} onValueChange={(v) => setParam('wallet', v === ALL_WALLETS ? null : v)}>
              <SelectTrigger className="h-8 w-44 text-sm" aria-label={t('investments.wallet')}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL_WALLETS}>{t('investments.allWallets')}</SelectItem>
                {wallets.map((w) => <SelectItem key={w.id} value={w.id}>{w.name}</SelectItem>)}
              </SelectContent>
            </Select>
          )}
          <Select value={period} onValueChange={(v) => setParam('period', v === '12m' ? null : v)}>
            <SelectTrigger className="h-8 w-36 text-sm" aria-label={t('investments.period')}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {PERIODS.map((p) => <SelectItem key={p} value={p}>{t(`investments.periods.${p}`)}</SelectItem>)}
            </SelectContent>
          </Select>
          <div className="flex rounded-lg bg-muted p-0.5 text-sm" role="group" aria-label={t('investments.currency')}>
            {(['BRL', 'USD'] as const).map((c) => (
              <button
                key={c}
                type="button"
                disabled={c === 'USD' && !usdAvailable}
                title={c === 'USD' && !usdAvailable ? t('investments.usdUnavailable') : undefined}
                onClick={() => setParam('currency', c === 'BRL' ? null : c)}
                aria-pressed={currency === c}
                className={cn(
                  'rounded-md px-3 py-1 transition-colors disabled:opacity-40',
                  currency === c ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                {c === 'BRL' ? 'R$' : 'US$'}
              </button>
            ))}
          </div>
          {canWrite && (
            <Button
              variant="outline"
              size="sm"
              className="h-8 gap-1.5"
              onClick={() => rebuild.mutate()}
              disabled={rebuild.isPending}
              title={t('investments.rebuildHint')}
            >
              <RefreshCw size={13} className={cn(rebuild.isPending && 'animate-spin')} /> {t('investments.rebuild')}
            </Button>
          )}
        </div>
      </div>

      {summary && !summary.market_history_enabled && (
        <Notice>{t('investments.historyOff')}</Notice>
      )}
      {summary && summary.market_history_enabled && summary.missing_history.length > 0 && (
        <Notice>{t('investments.historyMissing', { symbols: summary.missing_history.join(', ') })}</Notice>
      )}
      {showUsdWarning && <Notice>{t('investments.usdUnavailable')}</Notice>}

      {isError ? (
        <div className="bg-card rounded-xl border border-border p-6 text-center text-sm text-muted-foreground">
          {extractApiError(error, t('common.error'))}
          <Button variant="outline" size="sm" className="ms-3" onClick={() => refetch()}>{t('common.retry')}</Button>
        </div>
      ) : tab === 'summary' ? (
        <>
          <SummaryCards summary={summary} fmt={fmt} locale={locale} />
          <WealthEvolutionChart query={query} fmt={fmt} locale={locale} privacy={privacyMode} />
          <ReturnsVsIndices
            query={query}
            indices={indices}
            onIndicesChange={(codes: InvestmentIndexCode[]) => setParam('indices', codes.join(','))}
            locale={locale}
          />
          {/* minmax(0,…) on every track: a bare `1fr`/implicit auto track grows to the
              table's min-width and stretches the whole page on mobile */}
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
            <AllocationDonut query={query} fmt={fmt} locale={locale} />
            <MonthlyReturnsTable query={query} locale={locale} />
          </div>
        </>
      ) : tab === 'holdings' ? (
        <HoldingsByClass query={query} fmt={fmt} mask={mask} locale={locale} />
      ) : tab === 'income' ? (
        <IncomeTab query={query} fmt={fmt} locale={locale} privacy={privacyMode} />
      ) : (
        <LedgerTab query={query} canWrite={canWrite} mask={mask} locale={locale} today={today} />
      )}
    </div>
  )
}

function Notice({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-800 dark:text-amber-200">
      <AlertTriangle size={16} className="mt-0.5 shrink-0" />
      <p>{children}</p>
    </div>
  )
}
