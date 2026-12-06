import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { addMonths, format, getDay, getDaysInMonth, startOfMonth } from 'date-fns'
import { ChevronLeft, ChevronRight, SlidersHorizontal } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { usePrivacyMode } from '@/hooks/use-privacy-mode'
import { useDisplayLocale, useDateLocale } from '@/hooks/use-display-locale'
import { formatCurrency } from '@/lib/format'
import { weekdayShortLabels } from '@/lib/date-utils'
import { getAccountName } from '@/lib/account-utils'
import { recurring } from '@/lib/api'
import type { Category, Commitment, RecurringTransaction } from '@/types'

function totals(items: Commitment[], currency: string) {
  const sums = new Map<string, number>()
  for (const item of items) {
    const converted = item.currency !== currency ? item.amount_primary : null
    const code = converted == null ? item.currency : currency
    const amount = Math.round(Math.abs(Number(converted ?? item.amount)) * 100)
    sums.set(code, (sums.get(code) ?? 0) + amount)
  }
  return sums
}

function groupBy(items: Commitment[], key: (item: Commitment) => string) {
  const groups = new Map<string, Commitment[]>()
  for (const item of items) {
    const label = key(item)
    const group = groups.get(label)
    if (group) group.push(item)
    else groups.set(label, [item])
  }
  return groups
}

const card = 'rounded-xl border border-border bg-card p-4 sm:p-5'

export function CommitmentSchedule({
  type, accounts, categories, schedules, currency, onEdit, today,
}: {
  type: 'debit' | 'credit'
  accounts: { id: string; name: string; display_name?: string | null }[]
  categories: Category[]
  schedules: RecurringTransaction[]
  currency: string
  onEdit?: (schedule: RecurringTransaction) => void
  today: string
}) {
  const { t } = useTranslation()
  const locale = useDisplayLocale()
  const dateLocale = useDateLocale()
  const { mask, privacyMode } = usePrivacyMode()
  const thisMonth = startOfMonth(new Date(today + 'T00:00:00'))
  const [chosenMonth, setMonth] = useState<Date | null>(null)
  const month = chosenMonth ?? thisMonth
  const [accountIds, setAccountIds] = useState<string[]>([])
  const [view, setView] = useState('list')
  const start = format(month, 'yyyy-MM-dd')
  const end = format(addMonths(month, 6), 'yyyy-MM-dd')
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ['recurring', 'commitments', start, end],
    queryFn: () => recurring.commitments(start, end),
  })
  const monthFormat = new Intl.DateTimeFormat(dateLocale, { month: 'long', year: 'numeric' })
  const dayFormat = new Intl.DateTimeFormat(dateLocale, { weekday: 'short', day: 'numeric', month: 'short' })
  const money = (amount: number, code: string) =>
    mask(formatCurrency(amount, code, locale))
  const totalLabel = (items: Commitment[]) =>
    [...totals(items, currency)].map(([code, amount]) => money(amount / 100, code)).join(' + ') || money(0, currency)
  const accountNames = new Map(accounts.map(account => [account.id, getAccountName(account)]))
  const typed = (data ?? []).filter(item => item.type === type)
  const selected = typed.filter(item => !accountIds.length || (item.account_id && accountIds.includes(item.account_id)))
  const monthKey = start.slice(0, 7)
  const current = selected.filter(item => item.date.startsWith(monthKey))
  const dates = groupBy(current, item => item.date)
  const byCategory = groupBy(current, item => item.category_id ?? '')
  const byAccount = groupBy(typed.filter(item => item.date.startsWith(monthKey)), item => item.account_id ?? '')
  const earlier = [...dates].filter(([day]) => day < today)
  const upcoming = [...dates].filter(([day]) => day >= today)
  const forecast = Array.from({ length: 6 }, (_, index) => {
    const date = addMonths(month, index)
    const items = selected.filter(item => item.date.startsWith(format(date, 'yyyy-MM')))
    const fixed = items.filter(item => (item.total_installments ?? 0) <= 1)
    const installments = items.filter(item => (item.total_installments ?? 0) > 1)
    return {
      date, items,
      fixedTotal: totals(fixed, currency).get(currency) ?? 0,
      installmentTotal: totals(installments, currency).get(currency) ?? 0,
    }
  })
  const monthLabel = monthFormat.format(month)
  const peak = Math.max(...forecast.map(period => period.fixedTotal + period.installmentTotal))
  const showChart = !privacyMode && peak > 0 && selected.every(item => item.currency === currency || item.amount_primary != null)

  function rows(items: Commitment[]) {
    return (
      <ul className="divide-y divide-border">
        {items.map(item => {
          const schedule = schedules.find(candidate => candidate.id === item.recurring_id)
          const description = <span className="break-words font-medium">{item.description}</span>
          return (
            <li key={item.transaction_id ?? `${item.recurring_id}-${item.date}`} className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1 py-2.5 text-sm">
              <div className="min-w-0 flex-1">
                {schedule && onEdit ? <button type="button" className="text-left hover:underline" onClick={() => onEdit(schedule)}>{description}</button> : description}
                <div className="text-xs text-muted-foreground">
                  {[
                    accountNames.get(item.account_id ?? ''),
                    categories.find(category => category.id === item.category_id)?.name,
                    item.total_installments && item.installment_number ? `${item.installment_number}/${item.total_installments}` : null,
                    t(`recurring.${item.status}`),
                  ].filter(Boolean).join(' · ')}
                </div>
              </div>
              <span className="tabular-nums">{money(Math.abs(Number(item.amount)), item.currency)}</span>
            </li>
          )
        })}
      </ul>
    )
  }

  function dateGroups(groups: [string, Commitment[]][]) {
    return groups.map(([day, items]) => (
      <section key={day} className="mt-3">
        <h3 className="text-xs font-semibold text-muted-foreground">
          {day === today ? t('recurring.today') : dayFormat.format(new Date(day + 'T00:00:00'))}
        </h3>
        {rows(items)}
      </section>
    ))
  }

  return (
    <div className="mb-5 space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="outline" size="icon" aria-label={t('recurring.previousMonth')} onClick={() => setMonth(addMonths(month, -1))}><ChevronLeft /></Button>
        <span className="min-w-36 text-center text-sm font-medium capitalize" aria-live="polite">{monthLabel}</span>
        <Button type="button" variant="outline" size="icon" aria-label={t('recurring.nextMonth')} onClick={() => setMonth(addMonths(month, 1))}><ChevronRight /></Button>
        <Button type="button" variant="ghost" onClick={() => setMonth(null)}>{t('recurring.currentMonth')}</Button>
        <Popover>
          <PopoverTrigger asChild>
            <Button type="button" variant="outline"><SlidersHorizontal />{accountIds.length ? t('recurring.selectedAccounts', { count: accountIds.length }) : t('recurring.allAccounts')}</Button>
          </PopoverTrigger>
          <PopoverContent align="end" className="space-y-2">
            <Button type="button" variant="ghost" size="sm" onClick={() => setAccountIds([])}>{t('recurring.allAccounts')}</Button>
            <div className="max-h-72 space-y-2 overflow-auto">
              {accounts.map(account => (
                <label key={account.id} className="flex cursor-pointer items-center gap-2 text-sm">
                  <input type="checkbox" checked={accountIds.includes(account.id)}
                    onChange={event => setAccountIds(event.target.checked ? [...accountIds, account.id] : accountIds.filter(id => id !== account.id))} />
                  {getAccountName(account)}
                </label>
              ))}
            </div>
          </PopoverContent>
        </Popover>
      </div>
      {isPending ? <p role="status" className={card}>{t('common.loading')}</p> : isError ? (
        <div role="alert" className={card}>
          {t('common.error')} <Button type="button" variant="outline" onClick={() => refetch()}>{t('recurring.retry')}</Button>
        </div>
      ) : (
        <>
          <section className={card}>
            <h2 className="mb-3 text-sm font-semibold">{t('recurring.forecast')}</h2>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
              {forecast.map(({ date, items, fixedTotal, installmentTotal }) => (
                <button type="button" key={format(date, 'yyyy-MM')} title={monthFormat.format(date)}
                  aria-pressed={date.getTime() === month.getTime()} onClick={() => setMonth(date)}
                  className="rounded-lg border border-border px-3 py-2 text-left hover:bg-muted aria-pressed:border-primary">
                  {showChart && (
                    <span aria-hidden="true" className="mb-2 flex h-20 flex-col justify-end overflow-hidden rounded bg-muted/40">
                      <span className="block bg-amber-500" style={{ height: `${(installmentTotal / peak) * 100}%` }} />
                      <span className="block bg-primary" style={{ height: `${(fixedTotal / peak) * 100}%` }} />
                    </span>
                  )}
                  <span className="block text-xs capitalize text-muted-foreground">{monthFormat.format(date)}</span>
                  <span className="text-sm font-semibold tabular-nums">{totalLabel(items)}</span>
                </button>
              ))}
            </div>
            {showChart && type === 'debit' && (
              <div className="mt-3 flex flex-wrap gap-3 text-xs text-muted-foreground">
                <span><span aria-hidden="true" className="mr-1 inline-block size-2 rounded-sm bg-primary" />{t('recurring.fixed')}</span>
                <span><span aria-hidden="true" className="mr-1 inline-block size-2 rounded-sm bg-amber-500" />{t('recurring.installments')}</span>
              </div>
            )}
          </section>
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(220px,1fr)_minmax(0,2fr)]">
            <section className={card}>
              <h2 className="mb-3 text-sm font-semibold capitalize">{monthLabel}</h2>
              <dl className="space-y-2 text-sm">
                {type === 'debit' && (
                  <>
                    <div className="flex justify-between gap-2"><dt>{t('recurring.fixed')}</dt><dd>{totalLabel(current.filter(item => !item.total_installments || item.total_installments <= 1))}</dd></div>
                    <div className="flex justify-between gap-2"><dt>{t('recurring.installments')}</dt><dd>{totalLabel(current.filter(item => item.total_installments && item.total_installments > 1))}</dd></div>
                  </>
                )}
                <div className="flex justify-between gap-2 font-semibold"><dt>{t('recurring.total')}</dt><dd>{totalLabel(current)}</dd></div>
                <div className="flex justify-between gap-2"><dt>{t('recurring.outstanding')}</dt><dd>{totalLabel(current.filter(item => item.status !== 'posted'))}</dd></div>
              </dl>
              <h3 className="mb-2 mt-4 border-t border-border pt-3 text-sm font-semibold">{t('recurring.byAccount')}</h3>
              {[...byAccount].map(([id, items]) => {
                const name = accountNames.get(id) ?? t('recurring.noAccount')
                return id ? (
                  <button key={id} type="button" aria-pressed={accountIds.includes(id)}
                    onClick={() => setAccountIds(accountIds.length === 1 && accountIds[0] === id ? [] : [id])}
                    className="flex w-full justify-between gap-2 rounded-md px-2 py-1 text-left text-sm hover:bg-muted aria-pressed:bg-muted">
                    <span>{name}</span><span>{totalLabel(items)}</span>
                  </button>
                ) : <div key={id} className="flex justify-between gap-2 px-2 py-1 text-sm"><span>{name}</span><span>{totalLabel(items)}</span></div>
              })}
            </section>
            <section className={card}>
              <Tabs value={view} onValueChange={setView}>
                <TabsList aria-label={t('recurring.view')}>
                  <TabsTrigger value="list">{t('recurring.listView')}</TabsTrigger>
                  <TabsTrigger value="calendar">{t('recurring.calendarView')}</TabsTrigger>
                  <TabsTrigger value="category">{t('recurring.categoryView')}</TabsTrigger>
                </TabsList>
              </Tabs>
              {!current.length && <p className="mt-4 text-sm text-muted-foreground">{t('recurring.noCommitments')}</p>}
              {view === 'list' && (
                <>
                  {earlier.length > 0 && (
                    <details className="mt-3" open={monthKey < today.slice(0, 7) || undefined} key={monthKey}>
                      <summary className="cursor-pointer text-sm font-medium">{t('recurring.earlier', { count: earlier.reduce((count, [, items]) => count + items.length, 0) })}</summary>
                      {dateGroups(earlier)}
                    </details>
                  )}
                  {dateGroups(upcoming)}
                </>
              )}
              {view === 'category' && [...byCategory].map(([id, items]) => (
                <details key={id} className="mt-3 rounded-md border border-border px-3 py-2">
                  <summary className="cursor-pointer text-sm font-semibold">
                    {categories.find(category => category.id === id)?.name ?? t('transactions.noCategory')} · {totalLabel(items)}
                  </summary>
                  {rows(items)}
                </details>
              ))}
              {view === 'calendar' && (
                <div className="mt-3 grid grid-cols-7 gap-1 text-center">
                  {weekdayShortLabels(dateLocale).map((label, day) => <span key={day} className="py-1 text-xs text-muted-foreground">{label}</span>)}
                  {Array.from({ length: getDay(month) }, (_, index) => <div key={`blank-${index}`} />)}
                  {Array.from({ length: getDaysInMonth(month) }, (_, index) => {
                    const day = index + 1
                    const key = `${monthKey}-${String(day).padStart(2, '0')}`
                    const items = dates.get(key)
                    return items ? (
                      <DialogDay key={key} date={dayFormat.format(new Date(key + 'T00:00:00'))} day={day} count={items.length} today={key === today}>{rows(items)}</DialogDay>
                    ) : <span key={key} className="rounded border border-border px-1 py-2 text-xs" aria-current={key === today ? 'date' : undefined}>{day}</span>
                  })}
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  )
}

function DialogDay({ date, day, count, today, children }: {
  date: string; day: number; count: number; today: boolean; children: React.ReactNode
}) {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" aria-label={`${date} (${count})`} aria-current={today ? 'date' : undefined} className="rounded border border-primary/40 bg-primary/10 px-1 py-2 text-xs hover:bg-primary/20">
          {day} <span className="font-semibold text-primary">({count})</span>
        </button>
      </PopoverTrigger>
      <PopoverContent className="max-h-80 w-72 max-w-[90vw] overflow-auto text-left">
        <p className="text-sm font-semibold">{date}</p>
        {children}
      </PopoverContent>
    </Popover>
  )
}

export default CommitmentSchedule
