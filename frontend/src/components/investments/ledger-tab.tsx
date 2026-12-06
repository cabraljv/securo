import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { ExternalLink, Pencil, Plus, Trash2 } from 'lucide-react'
import { assets as assetsApi, investments as investmentsApi, type InvestmentsQuery } from '@/lib/api'
import { extractApiError } from '@/lib/api-errors'
import { formatCurrency, formatUnits } from '@/lib/format'
import { num } from '@/lib/investments'
import type { AssetIncome } from '@/types'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { IncomeDialog } from './income-dialog'

interface Props {
  query: InvestmentsQuery
  canWrite: boolean
  mask: (value: string) => string
  locale: string
  today: string
}

type Row =
  | { type: 'trade'; id: string; date: string; asset: string; kind: string; quantity: number | null; price: number | null; amount: number; currency: string; source: string }
  | { type: 'income'; id: string; date: string; asset: string; kind: string; quantity: number | null; price: number | null; amount: number; currency: string; source: string; income: AssetIncome }

export function LedgerTab({ query, canWrite, mask, locale, today }: Props) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState<AssetIncome | null>(null)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [filter, setFilter] = useState<'all' | 'trades' | 'incomes'>('all')

  const { data: trades, isPending: tradesPending } = useQuery({
    queryKey: ['asset-transactions', 'investments-ledger'],
    queryFn: () => assetsApi.allTransactions(),
  })
  const { data: incomes, isPending: incomesPending } = useQuery({
    queryKey: ['investments', 'incomes', query.group_id ?? null],
    queryFn: () => investmentsApi.incomes({ group_id: query.group_id }),
  })
  const { data: holdings } = useQuery({
    queryKey: ['investments', 'holdings', query.currency, query.group_id ?? null],
    queryFn: () => investmentsApi.holdings(query),
  })
  const assetOptions = useMemo(
    () => (holdings?.classes ?? []).flatMap((c) => c.holdings).map((h) => ({ id: h.asset_id, label: h.ticker ?? h.name })),
    [holdings],
  )
  const remove = useMutation({
    mutationFn: async (id: string) => {
      await investmentsApi.deleteIncome(id)
      await investmentsApi.rebuild().catch(() => undefined)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['investments'] })
      toast.success(t('investments.ledger.deleted'))
    },
    onError: (err) => toast.error(extractApiError(err, t('common.error'))),
  })

  const rows: Row[] = useMemo(() => {
    const out: Row[] = []
    if (filter !== 'incomes') {
      for (const tx of trades ?? []) {
        out.push({
          type: 'trade',
          id: tx.id,
          date: tx.date,
          asset: tx.ticker ?? tx.asset_name ?? '',
          kind: tx.kind,
          quantity: tx.kind === 'split' ? null : tx.quantity,
          price: tx.kind === 'split' ? null : tx.price,
          amount: tx.kind === 'split' ? 0 : tx.quantity * tx.price + (tx.kind === 'buy' ? tx.fee : -tx.fee),
          currency: tx.currency ?? 'BRL',
          source: tx.source,
        })
      }
    }
    if (filter !== 'trades') {
      for (const inc of incomes ?? []) {
        out.push({
          type: 'income',
          id: inc.id,
          date: inc.pay_date,
          asset: inc.ticker ?? inc.asset_name ?? '',
          kind: inc.kind,
          quantity: inc.quantity != null ? num(inc.quantity) : null,
          price: inc.amount_per_unit != null ? num(inc.amount_per_unit) : null,
          amount: num(inc.amount),
          currency: inc.currency,
          source: inc.source,
          income: inc,
        })
      }
    }
    return out.sort((a, b) => b.date.localeCompare(a.date))
  }, [trades, incomes, filter])

  const kindLabel = (row: Row) =>
    row.type === 'income' ? t(`investments.incomeKinds.${row.kind}`) : t(`investments.tradeKinds.${row.kind}`)

  return (
    <div className="bg-card rounded-xl border border-border">
      <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
        <div className="flex rounded-lg bg-muted p-0.5 text-xs">
          {(['all', 'trades', 'incomes'] as const).map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setFilter(f)}
              className={cn(
                'rounded-md px-2.5 py-1 transition-colors',
                filter === f ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {t(`investments.ledger.filter_${f}`)}
            </button>
          ))}
        </div>
        <Button asChild variant="ghost" size="sm" className="ms-auto h-8 gap-1.5">
          <Link to="/assets"><ExternalLink size={13} /> {t('investments.ledger.tradesOnAssets')}</Link>
        </Button>
        {canWrite && (
          <Button size="sm" className="h-8 gap-1.5" onClick={() => { setEditing(null); setDialogOpen(true) }} disabled={assetOptions.length === 0}>
            <Plus size={13} /> {t('investments.ledger.newIncome')}
          </Button>
        )}
      </div>
      {tradesPending || incomesPending ? (
        <div className="space-y-2 p-4">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-8 w-full" />)}</div>
      ) : rows.length === 0 ? (
        <p className="p-10 text-center text-sm text-muted-foreground">{t('investments.ledger.empty')}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="text-xs text-muted-foreground">
                <th className="px-4 py-2 text-start font-medium">{t('investments.ledger.date')}</th>
                <th className="px-2 py-2 text-start font-medium">{t('investments.holdings.asset')}</th>
                <th className="px-2 py-2 text-start font-medium">{t('investments.ledger.kind')}</th>
                <th className="px-2 py-2 text-end font-medium">{t('investments.holdings.quantity')}</th>
                <th className="px-2 py-2 text-end font-medium">{t('investments.ledger.unitPrice')}</th>
                <th className="px-2 py-2 text-end font-medium">{t('investments.ledger.amount')}</th>
                <th className="px-4 py-2" aria-hidden="true" />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={`${row.type}-${row.id}`} className="border-t border-border/60 hover:bg-muted/40">
                  <td className="px-4 py-2 tabular-nums text-muted-foreground">{row.date}</td>
                  <td className="px-2 py-2 font-medium text-foreground">{row.asset}</td>
                  <td className="px-2 py-2">
                    <span
                      className={cn(
                        'rounded-full px-2 py-0.5 text-xs',
                        row.type === 'income' ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
                          : row.kind === 'sell' ? 'bg-rose-500/15 text-rose-700 dark:text-rose-300'
                          : 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300',
                      )}
                    >
                      {kindLabel(row)}
                    </span>
                    {row.source === 'market' && <span className="ms-1.5 text-[10px] text-muted-foreground">{t('investments.ledger.automatic')}</span>}
                  </td>
                  <td className="px-2 py-2 text-end tabular-nums">{row.quantity != null ? formatUnits(row.quantity, locale) : '—'}</td>
                  <td className="px-2 py-2 text-end tabular-nums">{row.price != null ? mask(formatCurrency(row.price, row.currency, locale)) : '—'}</td>
                  <td className="px-2 py-2 text-end tabular-nums font-medium">{mask(formatCurrency(row.amount, row.currency, locale))}</td>
                  <td className="px-4 py-2 text-end whitespace-nowrap">
                    {row.type === 'income' && canWrite && (
                      <>
                        <button type="button" className="p-1 text-muted-foreground hover:text-foreground" aria-label={t('common.edit')} onClick={() => { setEditing(row.income); setDialogOpen(true) }}>
                          <Pencil size={14} />
                        </button>
                        <button type="button" className="p-1 text-muted-foreground hover:text-rose-500" aria-label={t('common.delete')} onClick={() => remove.mutate(row.id)}>
                          <Trash2 size={14} />
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <IncomeDialog
        open={dialogOpen}
        income={editing}
        assets={assetOptions}
        today={today}
        locale={locale}
        onClose={() => setDialogOpen(false)}
      />
    </div>
  )
}
