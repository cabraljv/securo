import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ChevronDown, ChevronRight, Landmark, Shapes, SlidersHorizontal } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Switch } from '@/components/ui/switch'
import { CategoryIcon } from '@/components/category-icon'
import { getAccountLabel } from '@/lib/account-utils'
import type { OverviewFilters } from '@/lib/category-overview'
import type { Account, OverviewGroup } from '@/types'

/** Visor's "Filtros": every choice is kept between visits. */
export function FiltersPopover({
  filters,
  onChange,
  accounts,
  groups,
}: {
  filters: OverviewFilters
  onChange: (filters: OverviewFilters) => void
  accounts: Account[]
  groups: OverviewGroup[]
}) {
  const { t } = useTranslation()
  const [section, setSection] = useState<'accounts' | 'categories' | null>(null)
  const toggleSection = (next: 'accounts' | 'categories') => setSection((s) => (s === next ? null : next))
  const active =
    filters.showAll
    || !filters.showBalance
    || filters.accountIds !== null
    || filters.excludedCategoryIds.length > 0

  const selectedAccounts = new Set(filters.accountIds ?? accounts.map((a) => a.id))
  const toggleAccount = (id: string) => {
    const next = new Set(selectedAccounts)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    onChange({ ...filters, accountIds: next.size === accounts.length ? null : [...next] })
  }

  const excluded = new Set(filters.excludedCategoryIds)
  const setExcluded = (ids: Set<string>) => onChange({ ...filters, excludedCategoryIds: [...ids] })
  const toggleCategory = (id: string) => {
    const next = new Set(excluded)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setExcluded(next)
  }
  const toggleGroup = (group: OverviewGroup) => {
    const ids = group.categories.map((c) => c.id)
    const allIn = ids.every((id) => !excluded.has(id))
    const next = new Set(excluded)
    for (const id of ids) {
      if (allIn) next.add(id)
      else next.delete(id)
    }
    setExcluded(next)
  }

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" className="gap-1.5 h-8 relative">
          <SlidersHorizontal size={13} /> {t('categoryOverview.filters')}
          {active && <span className="absolute -top-1 -end-1 h-2 w-2 rounded-full bg-primary" />}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 p-2">
        <label className="flex items-center justify-between gap-3 px-2 py-1.5 text-sm cursor-pointer">
          {t('categoryOverview.showAll')}
          <Switch checked={filters.showAll} onCheckedChange={(v) => onChange({ ...filters, showAll: v })} />
        </label>
        <label className="flex items-center justify-between gap-3 px-2 py-1.5 text-sm cursor-pointer">
          {t('categoryOverview.showBalance')}
          <Switch checked={filters.showBalance} onCheckedChange={(v) => onChange({ ...filters, showBalance: v })} />
        </label>
        <div className="my-1 border-t border-border" />

        <button
          type="button"
          className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-muted"
          onClick={() => toggleSection('accounts')}
        >
          <Landmark size={14} className="text-muted-foreground" />
          <span className="flex-1 text-start">{t('categoryOverview.accounts')}</span>
          {filters.accountIds !== null && (
            <span className="text-xs text-muted-foreground">{filters.accountIds.length}/{accounts.length}</span>
          )}
          {section === 'accounts' ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
        {section === 'accounts' && (
          <div className="max-h-60 overflow-y-auto ps-6 pe-1">
            {accounts.map((account) => (
              <label key={account.id} className="flex items-center gap-2 py-1 text-sm cursor-pointer">
                <input
                  type="checkbox"
                  className="h-3.5 w-3.5 rounded border-border"
                  checked={selectedAccounts.has(account.id)}
                  onChange={() => toggleAccount(account.id)}
                />
                <span className="truncate">{getAccountLabel(account)}</span>
              </label>
            ))}
            {filters.accountIds !== null && (
              <button type="button" className="py-1 text-xs text-primary" onClick={() => onChange({ ...filters, accountIds: null })}>
                {t('categoryOverview.allAccounts')}
              </button>
            )}
          </div>
        )}

        <button
          type="button"
          className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-muted"
          onClick={() => toggleSection('categories')}
        >
          <Shapes size={14} className="text-muted-foreground" />
          <span className="flex-1 text-start">{t('categoryOverview.categoriesInAnalysis')}</span>
          {excluded.size > 0 && (
            <span className="text-xs text-muted-foreground">−{excluded.size}</span>
          )}
          {section === 'categories' ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
        {section === 'categories' && (
          <div className="max-h-72 overflow-y-auto ps-6 pe-1">
            {groups.filter((g) => g.categories.length > 0).map((group) => {
              const ids = group.categories.map((c) => c.id)
              const included = ids.filter((id) => !excluded.has(id)).length
              return (
                <div key={group.id} className="py-0.5">
                  <label className="flex items-center gap-2 py-1 text-sm font-medium cursor-pointer">
                    <input
                      type="checkbox"
                      className="h-3.5 w-3.5 rounded border-border"
                      checked={included === ids.length}
                      ref={(el) => { if (el) el.indeterminate = included > 0 && included < ids.length }}
                      onChange={() => toggleGroup(group)}
                    />
                    <CategoryIcon icon={group.icon} color={group.color} size="xs" />
                    <span className="truncate">{group.name}</span>
                  </label>
                  {group.categories.map((cat) => (
                    <label key={cat.id} className="flex items-center gap-2 py-0.5 ps-5 text-sm cursor-pointer">
                      <input
                        type="checkbox"
                        className="h-3.5 w-3.5 rounded border-border"
                        checked={!excluded.has(cat.id)}
                        onChange={() => toggleCategory(cat.id)}
                      />
                      <span className="truncate text-muted-foreground">{cat.name}</span>
                    </label>
                  ))}
                </div>
              )
            })}
          </div>
        )}
      </PopoverContent>
    </Popover>
  )
}
