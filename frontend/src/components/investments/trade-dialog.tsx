/**
 * Buy or sell of one holding, from its asset page (fork). Same endpoint as
 * the Assets screen (`POST /assets/:id/transactions`); afterwards the
 * snapshots are rebuilt so the Investments tab counts the trade right away.
 */
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { assets as assetsApi, investments as investmentsApi } from '@/lib/api'
import { extractApiError } from '@/lib/api-errors'
import { formatCurrency, parseAmountInput } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'

export type TradeKind = 'buy' | 'sell'

interface Props {
  open: boolean
  assetId: string
  title: string
  currency: string
  synced: boolean
  initialKind: TradeKind
  defaultPrice: number | null
  today: string
  locale: string
  onClose: () => void
}

export function TradeDialog({ open, onClose, ...rest }: Props) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">
        {open && <TradeForm {...rest} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

/** "1,5" and "1.5" both read as one and a half; empty or invalid is null. */
function parseUnits(value: string): number | null {
  const n = Number(value.trim().replace(',', '.'))
  return value.trim() && Number.isFinite(n) && n > 0 ? n : null
}

function TradeForm({
  assetId, title, currency, synced, initialKind, defaultPrice, today, locale, onClose,
}: Omit<Props, 'open'>) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [kind, setKind] = useState<TradeKind>(initialKind)
  const [date, setDate] = useState(today)
  const [quantity, setQuantity] = useState('')
  const [price, setPrice] = useState(
    defaultPrice != null
      ? new Intl.NumberFormat(locale, { maximumFractionDigits: Math.abs(defaultPrice) < 1 ? 8 : 2, useGrouping: false }).format(defaultPrice)
      : '',
  )
  const [fee, setFee] = useState('')
  const [notes, setNotes] = useState('')

  const qty = parseUnits(quantity)
  const unit = price.trim() ? parseAmountInput(price, locale) : null
  const feeValue = fee.trim() ? parseAmountInput(fee, locale) ?? 0 : 0
  const total = qty != null && unit != null ? qty * unit + (kind === 'buy' ? feeValue : -feeValue) : null
  const valid = qty != null && unit != null && unit >= 0 && Boolean(date)

  const mutation = useMutation({
    mutationFn: () =>
      assetsApi.addTransaction(assetId, {
        kind,
        quantity: qty!,
        price: unit!,
        fee: feeValue,
        date,
        ...(notes.trim() ? { notes: notes.trim() } : {}),
      }),
    onSuccess: async () => {
      await investmentsApi.rebuild().catch(() => undefined)
      queryClient.invalidateQueries({ queryKey: ['investments'] })
      queryClient.invalidateQueries({ queryKey: ['assets'] })
      queryClient.invalidateQueries({ queryKey: ['asset-transactions'] })
      toast.success(t('assets.txSaved'))
      onClose()
    },
    onError: (err) => toast.error(extractApiError(err, t('common.error'))),
  })

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        if (valid) mutation.mutate()
      }}
    >
      <DialogHeader>
        <DialogTitle>{t('investments.asset.trade.title', { asset: title })}</DialogTitle>
        {synced && <DialogDescription>{t('investments.asset.trade.syncedHint')}</DialogDescription>}
      </DialogHeader>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <div className="col-span-2 flex rounded-lg bg-muted p-0.5 text-sm" role="radiogroup">
          {(['buy', 'sell'] as const).map((k) => (
            <button
              key={k}
              type="button"
              role="radio"
              aria-checked={kind === k}
              onClick={() => setKind(k)}
              className={cn(
                'flex-1 rounded-md px-3 py-1.5 font-medium transition-colors',
                kind === k
                  ? k === 'buy' ? 'bg-emerald-600 text-white shadow-sm' : 'bg-rose-600 text-white shadow-sm'
                  : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {t(`investments.tradeKinds.${k}`)}
            </button>
          ))}
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="trade-date">{t('investments.ledger.date')}</Label>
          <Input id="trade-date" type="date" value={date} max={today} onChange={(e) => setDate(e.target.value)} required />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="trade-qty">{t('investments.holdings.quantity')}</Label>
          <Input id="trade-qty" inputMode="decimal" value={quantity} onChange={(e) => setQuantity(e.target.value)} required autoFocus />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="trade-price">{t('investments.ledger.unitPrice')}</Label>
          <Input id="trade-price" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} required />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="trade-fee">{t('assets.txFee')}</Label>
          <Input id="trade-fee" inputMode="decimal" value={fee} placeholder="0" onChange={(e) => setFee(e.target.value)} />
        </div>
        <div className="col-span-2 space-y-1.5">
          <Label htmlFor="trade-notes">{t('investments.ledger.notes')}</Label>
          <Input id="trade-notes" value={notes} maxLength={500} onChange={(e) => setNotes(e.target.value)} />
        </div>
        <p className="col-span-2 text-sm text-muted-foreground">
          {t('assets.txTotal')}: <span className="font-semibold tabular-nums text-foreground">{total == null ? '—' : formatCurrency(total, currency, locale)}</span>
        </p>
      </div>
      <DialogFooter className="mt-5 gap-2">
        <Button type="button" variant="outline" onClick={onClose}>{t('common.cancel')}</Button>
        <Button type="submit" disabled={mutation.isPending || !valid}>{t('common.save')}</Button>
      </DialogFooter>
    </form>
  )
}
