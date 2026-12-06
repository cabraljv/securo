import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { investments as investmentsApi } from '@/lib/api'
import { extractApiError } from '@/lib/api-errors'
import { parseAmountInput, formatAmountInput } from '@/lib/format'
import { INCOME_KINDS, num } from '@/lib/investments'
import type { AssetIncome, IncomeKind } from '@/types'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'


interface Props {
  open: boolean
  income: AssetIncome | null
  assets: { id: string; label: string }[]
  today: string
  locale: string
  onClose: () => void
}

export function IncomeDialog({ open, income, assets, today, locale, onClose }: Props) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">
        {open && <IncomeForm income={income} assets={assets} today={today} locale={locale} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function IncomeForm({ income, assets, today, locale, onClose }: Omit<Props, 'open'>) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [assetId, setAssetId] = useState(income?.asset_id ?? assets[0]?.id ?? '')
  const [kind, setKind] = useState<IncomeKind>(income?.kind ?? 'dividend')
  const [payDate, setPayDate] = useState(income?.pay_date ?? today)
  const [exDate, setExDate] = useState(income?.ex_date ?? '')
  const [quantity, setQuantity] = useState(income?.quantity != null ? String(num(income.quantity)) : '')
  const [perUnit, setPerUnit] = useState(income?.amount_per_unit != null ? String(num(income.amount_per_unit)) : '')
  const [gross, setGross] = useState(income ? formatAmountInput(num(income.gross_amount), locale) : '')
  const [tax, setTax] = useState(income && num(income.tax_withheld) ? formatAmountInput(num(income.tax_withheld), locale) : '')
  const [notes, setNotes] = useState(income?.notes ?? '')

  const mutation = useMutation({
    mutationFn: async () => {
      const qty = quantity ? Number(quantity.replace(',', '.')) : null
      const unit = perUnit ? Number(perUnit.replace(',', '.')) : null
      const body = {
        kind,
        pay_date: payDate,
        ex_date: exDate || null,
        quantity: qty,
        amount_per_unit: unit,
        gross_amount: gross ? parseAmountInput(gross, locale) : null,
        tax_withheld: tax ? parseAmountInput(tax, locale) : 0,
        notes: notes || null,
      }
      if (income) return investmentsApi.updateIncome(income.id, body)
      return investmentsApi.createIncome({ asset_id: assetId, ...body })
    },
    onSuccess: async () => {
      await investmentsApi.rebuild().catch(() => undefined)
      queryClient.invalidateQueries({ queryKey: ['investments'] })
      toast.success(t('investments.ledger.saved'))
      onClose()
    },
    onError: (err) => toast.error(extractApiError(err, t('common.error'))),
  })

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        mutation.mutate()
      }}
    >
      <DialogHeader>
        <DialogTitle>{income ? t('investments.ledger.editIncome') : t('investments.ledger.newIncome')}</DialogTitle>
      </DialogHeader>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <div className="col-span-2 space-y-1.5">
          <Label>{t('investments.holdings.asset')}</Label>
          <Select value={assetId} onValueChange={setAssetId} disabled={!!income}>
            <SelectTrigger><SelectValue placeholder={t('investments.ledger.pickAsset')} /></SelectTrigger>
            <SelectContent>
              {assets.map((a) => <SelectItem key={a.id} value={a.id}>{a.label}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="col-span-2 space-y-1.5">
          <Label>{t('investments.ledger.kind')}</Label>
          <Select value={kind} onValueChange={(v) => setKind(v as IncomeKind)}>
            <SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent>
              {INCOME_KINDS.map((k) => <SelectItem key={k} value={k}>{t(`investments.incomeKinds.${k}`)}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="income-pay">{t('investments.ledger.payDate')}</Label>
          <Input id="income-pay" type="date" value={payDate} onChange={(e) => setPayDate(e.target.value)} required />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="income-ex">{t('investments.ledger.exDate')}</Label>
          <Input id="income-ex" type="date" value={exDate} onChange={(e) => setExDate(e.target.value)} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="income-qty">{t('investments.holdings.quantity')}</Label>
          <Input id="income-qty" inputMode="decimal" value={quantity} onChange={(e) => setQuantity(e.target.value)} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="income-unit">{t('investments.ledger.perUnit')}</Label>
          <Input id="income-unit" inputMode="decimal" value={perUnit} onChange={(e) => setPerUnit(e.target.value)} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="income-gross">{t('investments.ledger.gross')}</Label>
          <Input
            id="income-gross"
            inputMode="decimal"
            value={gross}
            placeholder={quantity && perUnit ? t('investments.ledger.grossFromUnits') : ''}
            onChange={(e) => setGross(e.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="income-tax">{t('investments.ledger.tax')}</Label>
          <Input id="income-tax" inputMode="decimal" value={tax} onChange={(e) => setTax(e.target.value)} />
        </div>
        <div className="col-span-2 space-y-1.5">
          <Label htmlFor="income-notes">{t('investments.ledger.notes')}</Label>
          <Input id="income-notes" value={notes} maxLength={500} onChange={(e) => setNotes(e.target.value)} />
        </div>
      </div>
      <DialogFooter className="mt-5 gap-2">
        <Button type="button" variant="outline" onClick={onClose}>{t('common.cancel')}</Button>
        <Button type="submit" disabled={mutation.isPending || !assetId || (!gross && !(quantity && perUnit))}>
          {t('common.save')}
        </Button>
      </DialogFooter>
    </form>
  )
}
