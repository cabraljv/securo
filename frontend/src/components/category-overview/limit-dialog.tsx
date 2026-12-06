import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { CategoryIcon } from '@/components/category-icon'
import { formatAmountInput } from '@/lib/format'

export interface LimitTarget {
  title: string
  icon?: string
  color?: string
  /** The limit set for this row, if any */
  current: number | null
  /** Shown greyed when there is no limit of its own (a group's categories' sum) */
  fallback?: number | null
  prev: number | null
}

/** "Definir limite": a limit from the shown month on, like Visor's. */
export function LimitDialog({
  target,
  pending,
  fmt,
  onClose,
  onSave,
}: {
  target: LimitTarget | null
  pending: boolean
  fmt: (amount: number) => string
  onClose: () => void
  onSave: (amount: number | null) => void
}) {
  const { t } = useTranslation()
  return (
    <Dialog open={!!target} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-sm">
        {target && (
          <LimitForm key={target.title} target={target} pending={pending} fmt={fmt} onClose={onClose} onSave={onSave} t={t} />
        )}
      </DialogContent>
    </Dialog>
  )
}

function parseAmount(raw: string): number | null {
  const cleaned = raw.replace(/[^\d,.-]/g, '')
  if (!cleaned) return null
  // "1.234,56" and "1,234.56": the last separator is the decimal one
  const lastComma = cleaned.lastIndexOf(',')
  const lastDot = cleaned.lastIndexOf('.')
  const decimal = lastComma > lastDot ? ',' : '.'
  const normalized = decimal === ','
    ? cleaned.replace(/\./g, '').replace(',', '.')
    : cleaned.replace(/,/g, '')
  const value = Number(normalized)
  return Number.isFinite(value) && value > 0 ? Math.round(value * 100) / 100 : null
}

function LimitForm({
  target, pending, fmt, onClose, onSave, t,
}: {
  target: LimitTarget
  pending: boolean
  fmt: (amount: number) => string
  onClose: () => void
  onSave: (amount: number | null) => void
  t: ReturnType<typeof useTranslation>['t']
}) {
  const [value, setValue] = useState(target.current != null ? formatAmountInput(target.current) : '')
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        onSave(parseAmount(value))
      }}
      className="space-y-4"
    >
      <DialogHeader>
        <DialogTitle className="flex items-center gap-2">
          {target.icon && <CategoryIcon icon={target.icon} color={target.color} size="sm" />}
          {target.title}
        </DialogTitle>
      </DialogHeader>
      <div className="space-y-2">
        <Label htmlFor="limit-amount">{t('categoryOverview.spendingLimit')}</Label>
        <Input
          id="limit-amount"
          inputMode="decimal"
          autoFocus
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder={target.fallback != null ? formatAmountInput(target.fallback) : '0'}
        />
        {target.prev != null && (
          <p className="text-xs text-muted-foreground">
            {t('categoryOverview.prevLimit')} <span className="font-semibold text-foreground">{fmt(target.prev)}</span>
          </p>
        )}
        {target.current == null && target.fallback != null && (
          <p className="text-xs text-muted-foreground">{t('categoryOverview.groupLimitFallback', { amount: fmt(target.fallback) })}</p>
        )}
        <p className="text-xs text-muted-foreground">{t('categoryOverview.limitFromThisMonth')}</p>
      </div>
      <DialogFooter className="gap-2">
        {target.current != null && (
          <Button type="button" variant="ghost" className="sm:me-auto" disabled={pending} onClick={() => onSave(null)}>
            {t('categoryOverview.removeLimit')}
          </Button>
        )}
        <Button type="button" variant="outline" onClick={onClose} disabled={pending}>
          {t('common.cancel')}
        </Button>
        <Button type="submit" disabled={pending}>{t('common.save')}</Button>
      </DialogFooter>
    </form>
  )
}
