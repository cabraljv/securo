/**
 * Creating, editing, hiding and deleting categories and category groups.
 *
 * Fork: these dialogs used to live in the categories page itself. The page is
 * now the Visor-style overview, which opens them from its row menus, so they
 * are a hook that returns the actions and the dialogs to render.
 */
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import axios from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Trash2 } from 'lucide-react'
import { categories as categoriesApi, categoryGroups as groupsApi } from '@/lib/api'
import { extractApiError } from '@/lib/api-errors'
import { invalidateCategoryQueries } from '@/lib/invalidate-queries'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { DeleteConfirmationDialog } from '@/components/delete-confirmation-dialog'
import { CategorySelect } from '@/components/category-select'
import { IconPicker } from '@/components/icon-picker'
import type { Category, CategoryGroup, CategoryUsage } from '@/types'

/** The fields the dialogs need; an overview row has them too. */
export type CategoryLike = Pick<
  Category,
  'id' | 'name' | 'icon' | 'color' | 'group_id' | 'is_hidden' | 'treat_as_transfer' | 'is_ignored'
>
export type GroupLike = Pick<CategoryGroup, 'id' | 'name' | 'icon' | 'color' | 'is_hidden'> & {
  is_income?: boolean
}

export function useCategoryManagement({ onChanged }: { onChanged?: () => void } = {}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()

  const [catDialogOpen, setCatDialogOpen] = useState(false)
  const [editingCat, setEditingCat] = useState<CategoryLike | null>(null)
  const [presetGroupId, setPresetGroupId] = useState<string | null>(null)
  const [formIcon, setFormIcon] = useState('circle-help')
  const [formColor, setFormColor] = useState('#6366f1')
  const [formTreatAsTransfer, setFormTreatAsTransfer] = useState(false)
  const [formIgnoreTransfer, setFormIgnoreTransfer] = useState(false)
  const [groupDialogOpen, setGroupDialogOpen] = useState(false)
  const [editingGroup, setEditingGroup] = useState<GroupLike | null>(null)
  const [groupFormIcon, setGroupFormIcon] = useState('folder')
  const [groupFormColor, setGroupFormColor] = useState('#6B7280')
  const [groupFormIncome, setGroupFormIncome] = useState(false)
  const [deletingCategory, setDeletingCategory] = useState<CategoryLike | null>(null)
  const [deletingGroup, setDeletingGroup] = useState<GroupLike | null>(null)
  const [hidingCategory, setHidingCategory] = useState<
    { category: CategoryLike; rules: { id: string; name: string }[] } | null
  >(null)
  // Set when the category being deleted still holds something. The deletion
  // then waits for a destination instead of going through.
  const [transferringCategory, setTransferringCategory] = useState<
    { category: CategoryLike; usage: CategoryUsage } | null
  >(null)
  const [transferTargetId, setTransferTargetId] = useState('')

  const { data: groups } = useQuery({
    queryKey: ['category-groups', 'management'],
    queryFn: groupsApi.listIncludingHidden,
  })
  const { data: categoriesList } = useQuery({
    queryKey: ['categories', 'management'],
    queryFn: categoriesApi.listIncludingHidden,
  })

  const invalidateAll = () => {
    invalidateCategoryQueries(queryClient)
    queryClient.invalidateQueries({ queryKey: ['category-overview'] })
    onChanged?.()
  }
  const onError = (err: unknown) => toast.error(extractApiError(err, t('common.error')))

  const createCatMutation = useMutation({
    mutationFn: (cat: Partial<Category>) => categoriesApi.create(cat),
    onSuccess: () => { invalidateAll(); setCatDialogOpen(false); toast.success(t('categories.created')) },
    onError,
  })
  const updateCatMutation = useMutation({
    mutationFn: ({ id, ...data }: Partial<Category> & { id: string }) => categoriesApi.update(id, data),
    onSuccess: () => { invalidateAll(); setCatDialogOpen(false); setEditingCat(null); toast.success(t('categories.updated')) },
    onError,
  })

  // Hiding is its own mutation: it can also retire the rules that assign the
  // category, and it must refresh the rule list rather than the category form.
  const hideCatMutation = useMutation({
    mutationFn: ({ id, deactivateRules }: { id: string; deactivateRules: boolean }) =>
      categoriesApi.update(id, { is_hidden: true }, { deactivateRules }),
    onSuccess: (_data, variables) => {
      invalidateAll()
      if (variables.deactivateRules) queryClient.invalidateQueries({ queryKey: ['rules'] })
      setHidingCategory(null)
      toast.success(t('categories.updated'))
    },
    onError,
  })

  // Rules that still file transactions into a category outlive hiding it, so
  // check for them first and only interrupt the user when there are any.
  async function toggleCategoryHidden(cat: CategoryLike) {
    if (cat.is_hidden) {
      updateCatMutation.mutate({ id: cat.id, is_hidden: false })
      return
    }
    try {
      const usage = await queryClient.fetchQuery({
        queryKey: ['category-rule-usage', cat.id],
        queryFn: () => categoriesApi.ruleUsage(cat.id),
        staleTime: 0,
      })
      if (usage.rules.length === 0) {
        hideCatMutation.mutate({ id: cat.id, deactivateRules: false })
        return
      }
      setHidingCategory({ category: cat, rules: usage.rules })
    } catch (err) {
      onError(err)
    }
  }

  const deleteCatMutation = useMutation({
    mutationFn: ({ id, transferToId }: { id: string; transferToId?: string }) =>
      categoriesApi.delete(id, transferToId),
    onSuccess: (_data, variables) => {
      invalidateAll()
      setDeletingCategory(null)
      setTransferringCategory(null)
      // A transfer rewrites transactions, budgets, recurring entries and
      // rules, so the screens built on them are all stale now.
      if (variables.transferToId) {
        for (const key of ['transactions', 'budgets', 'recurring-transactions', 'rules']) {
          queryClient.invalidateQueries({ queryKey: [key] })
        }
      }
      toast.success(t('categories.deleted'))
    },
    onError: (err: unknown) => {
      // The API answers 409 with an English sentence; show the translated one instead.
      if (axios.isAxiosError(err) && err.response?.status === 409) {
        toast.error(t('categories.deleteInUse'))
        return
      }
      onError(err)
    },
  })

  // The references are counted first, and the user is only interrupted when
  // there is something to decide.
  async function deleteCategory(cat: CategoryLike) {
    try {
      const usage = await queryClient.fetchQuery({
        queryKey: ['category-usage', cat.id],
        queryFn: () => categoriesApi.usage(cat.id),
        staleTime: 0,
      })
      const isUsed =
        usage.transactions > 0
        || usage.budgets > 0
        || usage.recurring_transactions > 0
        || usage.rules.length > 0
      if (!isUsed) {
        setDeletingCategory(cat)
        return
      }
      setTransferTargetId('')
      setTransferringCategory({ category: cat, usage })
    } catch (err) {
      onError(err)
    }
  }

  // What the destination picker offers: every visible category except the one
  // on its way out, kept in its groups so it reads like the pickers elsewhere.
  const transferOptions = useMemo(() => {
    const sourceId = transferringCategory?.category.id
    const available = (categoriesList ?? []).filter(
      (cat) => !cat.is_hidden && cat.id !== sourceId,
    )
    const availableIds = new Set(available.map((cat) => cat.id))
    return {
      categories: available,
      groups: (groups ?? [])
        .filter((group) => !group.is_hidden)
        .map((group) => ({
          ...group,
          categories: (group.categories ?? []).filter((cat) => availableIds.has(cat.id)),
        }))
        .filter((group) => group.categories.length > 0),
    }
  }, [categoriesList, groups, transferringCategory])

  const createGroupMutation = useMutation({
    mutationFn: (g: Partial<CategoryGroup>) => groupsApi.create(g),
    onSuccess: () => { invalidateAll(); setGroupDialogOpen(false); toast.success(t('groups.created')) },
    onError,
  })
  const updateGroupMutation = useMutation({
    mutationFn: ({ id, ...data }: Partial<CategoryGroup> & { id: string }) => groupsApi.update(id, data),
    onSuccess: () => { invalidateAll(); setGroupDialogOpen(false); setEditingGroup(null); toast.success(t('groups.updated')) },
    onError,
  })
  const deleteGroupMutation = useMutation({
    mutationFn: (id: string) => groupsApi.delete(id),
    onSuccess: () => { invalidateAll(); setDeletingGroup(null); toast.success(t('groups.deleted')) },
    onError,
  })

  const openCategoryDialog = (cat: CategoryLike | null, groupId: string | null = null) => {
    setEditingCat(cat)
    setPresetGroupId(groupId)
    setFormIcon(cat?.icon ?? 'circle-help')
    setFormColor(cat?.color ?? '#6366f1')
    setFormTreatAsTransfer(cat?.treat_as_transfer ?? false)
    setFormIgnoreTransfer(cat?.is_ignored ?? false)
    setCatDialogOpen(true)
  }

  const openGroupDialog = (group: GroupLike | null, income = false) => {
    setEditingGroup(group)
    setGroupFormIcon(group?.icon ?? 'folder')
    setGroupFormColor(group?.color ?? '#6B7280')
    setGroupFormIncome(group?.is_income ?? income)
    setGroupDialogOpen(true)
  }

  const toggleGroupHidden = (group: GroupLike) =>
    updateGroupMutation.mutate({ id: group.id, is_hidden: !group.is_hidden })

  const closeCatDialog = () => { setCatDialogOpen(false); setEditingCat(null) }
  const closeGroupDialog = () => { setGroupDialogOpen(false); setEditingGroup(null) }

  const dialogs = (
    <>
      <Dialog open={catDialogOpen} onOpenChange={closeCatDialog}>
        <DialogContent className="flex max-h-[calc(100dvh-2rem)] flex-col overflow-hidden">
          <DialogHeader>
            <DialogTitle>{editingCat ? t('categories.editCategory') : t('categories.newCategory')}</DialogTitle>
          </DialogHeader>
          <form
            key={editingCat?.id ?? `new-${presetGroupId ?? ''}`}
            onSubmit={(e) => {
              e.preventDefault()
              const formData = new FormData(e.currentTarget)
              const data = {
                name: formData.get('name') as string,
                icon: formData.get('icon') as string,
                color: formData.get('color') as string,
                group_id: (formData.get('group_id') as string) || null,
                treat_as_transfer: formTreatAsTransfer,
                is_ignored: formIgnoreTransfer,
              }
              if (editingCat) {
                updateCatMutation.mutate({ id: editingCat.id, ...data })
              } else {
                createCatMutation.mutate(data)
              }
            }}
            className="flex min-h-0 flex-1 flex-col"
          >
            <div className="min-h-0 flex-1 space-y-4 overflow-y-auto pe-3">
              <div className="space-y-2">
                <Label>{t('groups.name')}</Label>
                <Input name="name" defaultValue={editingCat?.name ?? ''} required autoFocus />
              </div>
              <div className="space-y-2">
                <Label>{t('categories.group')}</Label>
                <select
                  name="group_id"
                  defaultValue={editingCat?.group_id ?? presetGroupId ?? ''}
                  className="w-full border border-border rounded-lg px-3 py-2 text-sm bg-card text-foreground focus:outline-none focus:ring-2 focus:ring-primary"
                >
                  <option value="">{t('categories.noGroup')}</option>
                  {groups?.filter((g) => !g.is_hidden || g.id === editingCat?.group_id).map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name}{g.is_hidden ? ` (${t('groups.hiddenBadge')})` : ''}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-2">
                <Label>{t('groups.color')}</Label>
                <Input name="color" type="color" value={formColor} onChange={(e) => setFormColor(e.target.value)} required className="h-9 px-2 py-1" />
              </div>
              <div className="space-y-2">
                <Label>{t('groups.icon')}</Label>
                <IconPicker value={formIcon} color={formColor} onChange={setFormIcon} />
                <input type="hidden" name="icon" value={formIcon} />
              </div>
              <div className="pt-2 border-t border-border">
                <label className="flex items-start gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={formTreatAsTransfer}
                    onChange={(e) => setFormTreatAsTransfer(e.target.checked)}
                    className="h-4 w-4 mt-0.5 rounded border-border shrink-0"
                  />
                  <div className="flex-1 min-w-0">
                    <span className="text-sm font-medium text-foreground">{t('categories.treatAsTransfer')}</span>
                    <p className="text-xs text-muted-foreground mt-0.5">{t('categories.treatAsTransferDesc')}</p>
                  </div>
                </label>
                <label className="flex items-start gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={formIgnoreTransfer}
                    onChange={(e) => setFormIgnoreTransfer(e.target.checked)}
                    className="h-4 w-4 mt-0.5 rounded border-border shrink-0"
                  />
                  <div className="flex-1 min-w-0">
                    <span className="text-sm font-medium text-foreground">{t('categories.ignoreTransfer')}</span>
                    <p className="text-xs text-muted-foreground mt-0.5">{t('categories.ignoreTransferDesc')}</p>
                  </div>
                </label>
              </div>
            </div>
            <DialogFooter className="mt-2 shrink-0 border-t pt-4">
              <Button type="button" variant="outline" onClick={closeCatDialog}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" disabled={createCatMutation.isPending || updateCatMutation.isPending}>
                {t('common.save')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={groupDialogOpen} onOpenChange={closeGroupDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editingGroup ? t('groups.edit') : t('groups.new')}</DialogTitle>
          </DialogHeader>
          <form
            key={editingGroup?.id ?? 'new-group'}
            onSubmit={(e) => {
              e.preventDefault()
              const formData = new FormData(e.currentTarget)
              const data = {
                name: formData.get('name') as string,
                icon: formData.get('icon') as string,
                color: formData.get('color') as string,
                is_income: groupFormIncome,
              }
              if (editingGroup) {
                updateGroupMutation.mutate({ id: editingGroup.id, ...data })
              } else {
                createGroupMutation.mutate({ ...data, position: groups?.length ?? 0 })
              }
            }}
            className="space-y-4"
          >
            <div className="space-y-2">
              <Label>{t('groups.name')}</Label>
              <Input name="name" defaultValue={editingGroup?.name ?? ''} required autoFocus />
            </div>
            <div className="space-y-2">
              <Label>{t('groups.color')}</Label>
              <Input name="color" type="color" value={groupFormColor} onChange={(e) => setGroupFormColor(e.target.value)} required className="h-9 px-2 py-1" />
            </div>
            <div className="space-y-2">
              <Label>{t('groups.icon')}</Label>
              <IconPicker value={groupFormIcon} color={groupFormColor} onChange={setGroupFormIcon} />
              <input type="hidden" name="icon" value={groupFormIcon} />
            </div>
            <label className="flex items-start justify-between gap-3 pt-2 border-t border-border cursor-pointer">
              <div className="min-w-0">
                <span className="text-sm font-medium text-foreground">{t('categoryOverview.groupIsIncome')}</span>
                <p className="text-xs text-muted-foreground mt-0.5">{t('categoryOverview.groupIsIncomeDesc')}</p>
              </div>
              <Switch checked={groupFormIncome} onCheckedChange={setGroupFormIncome} />
            </label>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={closeGroupDialog}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" disabled={createGroupMutation.isPending || updateGroupMutation.isPending}>
                {t('common.save')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <DeleteConfirmationDialog
        open={!!deletingCategory}
        title={t('categories.confirmDeleteTitle')}
        description={t('categories.confirmDeleteDescription', { name: deletingCategory?.name })}
        isPending={deleteCatMutation.isPending}
        onClose={() => setDeletingCategory(null)}
        onConfirm={() => deletingCategory && deleteCatMutation.mutate({ id: deletingCategory.id })}
      />

      <DeleteConfirmationDialog
        open={!!deletingGroup}
        title={t('groups.confirmDeleteTitle')}
        description={t('groups.confirmDeleteDescription', { name: deletingGroup?.name })}
        isPending={deleteGroupMutation.isPending}
        onClose={() => setDeletingGroup(null)}
        onConfirm={() => deletingGroup && deleteGroupMutation.mutate(deletingGroup.id)}
      />

      <Dialog
        open={!!transferringCategory}
        onOpenChange={(open) => {
          if (!open && !deleteCatMutation.isPending) setTransferringCategory(null)
        }}
      >
        <DialogContent className="sm:max-w-md" showCloseButton={!deleteCatMutation.isPending}>
          <DialogHeader>
            <DialogTitle>
              {t('categories.deleteInUseTitle', { name: transferringCategory?.category.name })}
            </DialogTitle>
            <DialogDescription>{t('categories.deleteInUseDescription')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <ul className="rounded-lg border border-border divide-y divide-border">
              {([
                ['nav.transactions', transferringCategory?.usage.transactions ?? 0],
                ['nav.budgets', transferringCategory?.usage.budgets ?? 0],
                ['nav.recurring', transferringCategory?.usage.recurring_transactions ?? 0],
                ['nav.rules', transferringCategory?.usage.rules.length ?? 0],
              ] as const)
                .filter(([, count]) => count > 0)
                .map(([label, count]) => (
                  <li key={label} className="flex items-center justify-between px-3 py-2 text-sm">
                    <span className="text-muted-foreground">{t(label)}</span>
                    <span className="font-medium text-foreground tabular-nums">{count}</span>
                  </li>
                ))}
            </ul>
            <div className="space-y-2">
              <Label>{t('categories.deleteTransferLabel')}</Label>
              <CategorySelect
                value={transferTargetId}
                onChange={setTransferTargetId}
                categories={transferOptions.categories}
                groups={transferOptions.groups}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setTransferringCategory(null)} disabled={deleteCatMutation.isPending}>
              {t('common.cancel')}
            </Button>
            <Button
              variant="destructive"
              disabled={!transferTargetId || deleteCatMutation.isPending}
              onClick={() =>
                transferringCategory
                && deleteCatMutation.mutate({ id: transferringCategory.category.id, transferToId: transferTargetId })
              }
            >
              <Trash2 size={14} className="me-1" />
              {t('categories.deleteAndTransfer')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!hidingCategory} onOpenChange={(open) => !open && setHidingCategory(null)}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>
              {t('categories.hideWithRulesTitle', { name: hidingCategory?.category.name })}
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">
              {t('categories.hideWithRulesDescription', { count: hidingCategory?.rules.length ?? 0 })}
            </p>
            <ul className="max-h-40 overflow-y-auto rounded-lg border border-border divide-y divide-border">
              {hidingCategory?.rules.map((rule) => (
                <li key={rule.id} className="px-3 py-2 text-sm text-foreground truncate">{rule.name}</li>
              ))}
            </ul>
          </div>
          <DialogFooter className="gap-2 sm:justify-between">
            <Button variant="ghost" onClick={() => setHidingCategory(null)} disabled={hideCatMutation.isPending}>
              {t('common.cancel')}
            </Button>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                onClick={() => hidingCategory && hideCatMutation.mutate({ id: hidingCategory.category.id, deactivateRules: false })}
                disabled={hideCatMutation.isPending}
              >
                {t('categories.hideKeepRules')}
              </Button>
              <Button
                onClick={() => hidingCategory && hideCatMutation.mutate({ id: hidingCategory.category.id, deactivateRules: true })}
                disabled={hideCatMutation.isPending}
              >
                {t('categories.hideAndTurnOffRules')}
              </Button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )

  return {
    openCategoryDialog,
    openGroupDialog,
    deleteCategory,
    deleteGroup: (group: GroupLike) => setDeletingGroup(group),
    toggleCategoryHidden,
    toggleGroupHidden,
    dialogs,
  }
}
