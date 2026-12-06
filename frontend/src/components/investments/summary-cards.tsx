import { useTranslation } from 'react-i18next'
import type { InvestmentsSummary } from '@/types'
import { formatPct, num, signClass } from '@/lib/investments'
import { cn } from '@/lib/utils'
import { Skeleton } from '@/components/ui/skeleton'

interface Props {
  summary: InvestmentsSummary | undefined
  fmt: (value: number) => string
  locale: string
}

export function SummaryCards({ summary, fmt, locale }: Props) {
  const { t } = useTranslation()
  if (!summary) {
    return (
      <div className="grid gap-3 grid-cols-2 lg:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-24 rounded-xl" />)}
      </div>
    )
  }
  const gain = num(summary.gain)
  const cards = [
    { key: 'marketValue', value: fmt(num(summary.market_value)), sub: summary.as_of ? t('investments.asOf', { date: summary.as_of }) : null },
    { key: 'invested', value: fmt(num(summary.invested)), sub: null },
    {
      key: 'capitalGain',
      value: fmt(gain),
      sub: formatPct(summary.gain_pct, locale),
      tone: signClass(gain),
    },
    {
      key: 'periodReturn',
      value: formatPct(summary.period_return, locale),
      sub: summary.period_gain != null ? fmt(num(summary.period_gain)) : null,
      tone: signClass(summary.period_return),
    },
    { key: 'income12m', value: fmt(num(summary.income_12m)), sub: t('investments.incomePeriod', { value: fmt(num(summary.income_period)) }) },
  ]
  return (
    <div className="grid gap-3 grid-cols-2 lg:grid-cols-5">
      {cards.map((card) => (
        <div key={card.key} className="bg-card min-w-0 rounded-xl border border-border p-3 sm:p-4 last:col-span-2 lg:last:col-span-1">
          <p className="text-xs text-muted-foreground">{t(`investments.cards.${card.key}`)}</p>
          <p className={cn('mt-1 whitespace-nowrap text-[clamp(0.95rem,4.2vw,1.25rem)] font-semibold tabular-nums text-foreground', card.tone)}>{card.value}</p>
          {card.sub && <p className={cn('mt-0.5 text-xs tabular-nums text-muted-foreground', card.key === 'capitalGain' && card.tone)}>{card.sub}</p>}
        </div>
      ))}
    </div>
  )
}
