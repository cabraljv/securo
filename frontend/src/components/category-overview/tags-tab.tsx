/**
 * Tags tab (fork): spending per tag in the month. A tag is a #hashtag in a
 * transaction's notes, so tagging happens on the transactions screen (notes,
 * or the bulk "add tags" action); here tags get a colour and an icon, and
 * can be created ahead, renamed or deleted everywhere at once.
 */
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Cell, Pie, PieChart, ResponsiveContainer } from 'recharts'
import { ChevronLeft, ChevronRight, MoreVertical, Pencil, Plus, Trash2 } from 'lucide-react'
import { tagsApi } from '@/lib/api'
import { extractApiError } from '@/lib/api-errors'
import { formatCurrency } from '@/lib/format'
import { monthLabel, monthRange, shiftMonth } from '@/lib/month-utils'
import { cn } from '@/lib/utils'
import { useDisplayLocale } from '@/hooks/use-display-locale'
import { usePrivacyMode } from '@/hooks/use-privacy-mode'
import { useWorkspace } from '@/contexts/workspace-context'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { DeleteConfirmationDialog } from '@/components/delete-confirmation-dialog'
import { CategoryIcon } from '@/components/category-icon'
import { IconPicker } from '@/components/icon-picker'
import type { TagOverviewRow } from '@/types'

type Editing = { mode: 'new' } | { mode: 'edit'; tag: TagOverviewRow }

export function TagsTab({
  month,
  onMonthChange,
  accountIds,
}: {
  month: string
  onMonthChange: (month: string) => void
  accountIds?: string[] | null
}) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { canWrite } = useWorkspace()
  const { mask } = usePrivacyMode()
  const locale = useDisplayLocale()
  const [editing, setEditing] = useState<Editing | null>(null)
  const [deleting, setDeleting] = useState<TagOverviewRow | null>(null)

  const { data, isPending } = useQuery({
    queryKey: ['tag-overview', month, accountIds ?? null],
    queryFn: () => tagsApi.overview(`${month}-01`, accountIds ?? undefined),
    placeholderData: (prev) => prev,
  })
  const fmt = (amount: number) => mask(formatCurrency(amount, data?.currency ?? 'BRL', locale))
  const uiLocale = i18n.resolvedLanguage ?? i18n.language
  const monthTitle = monthLabel(month, uiLocale).replace(/^\p{L}/u, (l) => l.toLocaleUpperCase(uiLocale))

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['tag-overview'] })
    queryClient.invalidateQueries({ queryKey: ['transactions'] })
  }
  const onError = (err: unknown) => toast.error(extractApiError(err, t('common.error')))
  const saveMutation = useMutation({
    mutationFn: (body: { name: string; color: string; icon: string }) =>
      editing?.mode === 'edit'
        ? tagsApi.update(editing.tag.name, body)
        : tagsApi.create(body),
    onSuccess: () => { refresh(); setEditing(null); toast.success(t('tagsTab.saved')) },
    onError,
  })
  const deleteMutation = useMutation({
    mutationFn: (name: string) => tagsApi.delete(name),
    onSuccess: () => { refresh(); setDeleting(null); toast.success(t('tagsTab.deleted')) },
    onError,
  })

  const slices = (data?.tags ?? [])
    .filter((tag) => tag.amount > 0)
    .map((tag) => ({ key: tag.name, value: tag.amount, color: tag.color }))
  const openTransactions = (name: string) => {
    const { from, to } = monthRange(month)
    navigate(`/transactions?${new URLSearchParams({ tags: name, from, to }).toString()}`)
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[260px_1fr] items-start">
      <div className="bg-card rounded-xl border border-border p-3 lg:sticky lg:top-4">
        <div className="flex items-center justify-between rounded-lg bg-muted/60 px-1 py-1">
          <button type="button" className="p-1.5 text-muted-foreground hover:text-foreground" onClick={() => onMonthChange(shiftMonth(month, -1))} aria-label={t('categoryOverview.prevMonth')}>
            <ChevronLeft size={16} />
          </button>
          <div className="text-center leading-tight">
            <p className="text-[10px] text-muted-foreground">{t('categoryOverview.yourMonth')}</p>
            <p className="text-sm font-semibold text-foreground">{monthTitle}</p>
          </div>
          <button type="button" className="p-1.5 text-muted-foreground hover:text-foreground" onClick={() => onMonthChange(shiftMonth(month, 1))} aria-label={t('categoryOverview.nextMonth')}>
            <ChevronRight size={16} />
          </button>
        </div>
        <div className="relative mx-auto mt-3 aspect-square w-full max-w-[220px] text-muted">
          {data ? (
            <>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={slices.length > 0 ? slices : [{ key: 'none', value: 1, color: 'currentColor' }]}
                    dataKey="value"
                    nameKey="key"
                    innerRadius="76%"
                    outerRadius="100%"
                    startAngle={90}
                    endAngle={-270}
                    stroke="none"
                    isAnimationActive={false}
                  >
                    {(slices.length > 0 ? slices : [{ key: 'none', color: 'currentColor' }]).map((s) => (
                      <Cell key={s.key} fill={s.color} />
                    ))}
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
              <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
                <p className="text-xs text-muted-foreground">{t('tagsTab.spentWithTags')}</p>
                <p className="text-2xl font-semibold tabular-nums text-foreground">{fmt(data.total)}</p>
              </div>
            </>
          ) : (
            <Skeleton className="h-full w-full rounded-full" />
          )}
        </div>
      </div>

      <div className="bg-card rounded-xl border border-border p-2">
        {canWrite && (
          <div className="flex justify-end px-1 pb-1">
            <Button size="sm" variant="outline" className="h-8 gap-1.5" onClick={() => setEditing({ mode: 'new' })}>
              <Plus size={13} /> {t('tagsTab.newTag')}
            </Button>
          </div>
        )}
        {isPending && !data ? (
          <div className="space-y-2 p-2">
            {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-8 w-full" />)}
          </div>
        ) : (data?.tags.length ?? 0) === 0 ? (
          <p className="p-10 text-center text-sm text-muted-foreground">{t('tagsTab.empty')}</p>
        ) : (
          data?.tags.map((tag) => (
            <div key={tag.name} className={cn('flex items-center gap-3 rounded-md px-2 py-2 hover:bg-muted/60', tag.count === 0 && 'opacity-50')}>
              <button
                type="button"
                className="flex flex-1 min-w-0 items-center gap-3 text-start"
                onClick={() => tag.count > 0 && openTransactions(tag.name)}
              >
                <CategoryIcon icon={tag.icon} color={tag.color} size="sm" />
                <span className="truncate text-sm text-foreground">{tag.name}</span>
              </button>
              <span className="text-xs text-muted-foreground whitespace-nowrap">
                {t('tagsTab.transactions', { count: tag.count })}
              </span>
              <span className="w-24 text-end text-sm font-medium tabular-nums text-foreground">{fmt(tag.amount)}</span>
              {canWrite ? (
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <button type="button" className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground" aria-label={t('categoryOverview.actions')}>
                      <MoreVertical size={15} />
                    </button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem onClick={() => setEditing({ mode: 'edit', tag })}>
                      <Pencil size={14} /> {t('tagsTab.editTag')}
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem variant="destructive" onClick={() => setDeleting(tag)}>
                      <Trash2 size={14} /> {t('common.delete')}
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              ) : <span className="w-7" />}
            </div>
          ))
        )}
        <p className="px-2 pt-2 text-xs text-muted-foreground">{t('tagsTab.howToTag')}</p>
      </div>

      <TagDialog
        editing={editing}
        pending={saveMutation.isPending}
        onClose={() => setEditing(null)}
        onSave={(body) => saveMutation.mutate(body)}
      />
      <DeleteConfirmationDialog
        open={!!deleting}
        title={t('tagsTab.deleteTitle', { name: deleting?.name })}
        description={t('tagsTab.deleteDescription', { count: deleting?.count ?? 0 })}
        isPending={deleteMutation.isPending}
        onClose={() => setDeleting(null)}
        onConfirm={() => deleting && deleteMutation.mutate(deleting.name)}
      />
    </div>
  )
}

function TagDialog({
  editing, pending, onClose, onSave,
}: {
  editing: Editing | null
  pending: boolean
  onClose: () => void
  onSave: (body: { name: string; color: string; icon: string }) => void
}) {
  const tag = editing?.mode === 'edit' ? editing.tag : null
  return (
    <Dialog open={!!editing} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        {editing && <TagForm key={tag?.name ?? 'new'} tag={tag} pending={pending} onClose={onClose} onSave={onSave} />}
      </DialogContent>
    </Dialog>
  )
}

function TagForm({
  tag, pending, onClose, onSave,
}: {
  tag: TagOverviewRow | null
  pending: boolean
  onClose: () => void
  onSave: (body: { name: string; color: string; icon: string }) => void
}) {
  const { t } = useTranslation()
  const [name, setName] = useState(tag?.name ?? '')
  const [color, setColor] = useState(tag?.color ?? '#3B82F6')
  const [icon, setIcon] = useState(tag?.icon ?? 'tag')
  const renaming = !!tag && tag.count > 0 && !!name.trim() && name.trim().replace(/^#/, '') !== tag.name
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        onSave({ name: name.trim(), color, icon })
      }}
    >
      <DialogHeader>
        <DialogTitle>{tag ? t('tagsTab.editTag') : t('tagsTab.newTag')}</DialogTitle>
      </DialogHeader>
      <div className="space-y-2">
        <Label htmlFor="tag-name">{t('groups.name')}</Label>
        <Input id="tag-name" value={name} onChange={(e) => setName(e.target.value)} required autoFocus />
        {renaming && <p className="text-xs text-muted-foreground">{t('tagsTab.renameHint', { count: tag.count })}</p>}
      </div>
      <div className="space-y-2">
        <Label>{t('groups.color')}</Label>
        <Input type="color" value={color} onChange={(e) => setColor(e.target.value)} className="h-9 px-2 py-1" />
      </div>
      <div className="space-y-2">
        <Label>{t('groups.icon')}</Label>
        <IconPicker value={icon} color={color} onChange={setIcon} />
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose} disabled={pending}>{t('common.cancel')}</Button>
        <Button type="submit" disabled={pending || !name.trim()}>{t('common.save')}</Button>
      </DialogFooter>
    </form>
  )
}
