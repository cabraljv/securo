/**
 * Categories (fork): Visor-style screen. A donut of the month's spending (or
 * income) against the limit, and every group with its categories, what went
 * into each and their limits. Clicking a row opens its transactions.
 */
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Cell, Pie, PieChart, ResponsiveContainer } from 'recharts'
import {
  ArrowDownUp,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
  FolderPlus,
  MoreVertical,
  Pencil,
  Plus,
  Shapes,
  Tag,
  Target,
  Trash2,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'
import { accounts as accountsApi, categoryOverview as overviewApi } from '@/lib/api'
import { extractApiError } from '@/lib/api-errors'
import { formatCurrency } from '@/lib/format'
import { monthLabel, shiftMonth } from '@/lib/month-utils'
import { todayInTimezone } from '@/lib/date-utils'
import {
  buildOverviewView,
  donutSlices,
  loadFilters,
  saveFilters,
  transactionsLink,
  type CategoryRow,
  type GroupRow,
  type OverviewFilters,
  type OverviewKind,
} from '@/lib/category-overview'
import { cn } from '@/lib/utils'
import { useDisplayLocale } from '@/hooks/use-display-locale'
import { usePrivacyMode } from '@/hooks/use-privacy-mode'
import { useEffectiveTimezone } from '@/hooks/use-timezone'
import { useWorkspace } from '@/contexts/workspace-context'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { CategoryIcon } from '@/components/category-icon'
import { useCategoryManagement } from '@/components/category-management'
import { LimitDialog, type LimitTarget } from '@/components/category-overview/limit-dialog'
import { OrganizeDialog, type OrganizeResult } from '@/components/category-overview/organize-dialog'
import { FiltersPopover } from '@/components/category-overview/filters-popover'
import { TagsTab } from '@/components/category-overview/tags-tab'

type LimitEdit = LimitTarget & { scope: 'category' | 'group' | 'total'; id: string | null }

export default function CategoriesPage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { canWrite } = useWorkspace()
  const { mask } = usePrivacyMode()
  const locale = useDisplayLocale()
  const timeZone = useEffectiveTimezone()
  const today = todayInTimezone(timeZone)
  const [searchParams, setSearchParams] = useSearchParams()

  const tab = searchParams.get('tab') === 'tags' ? 'tags' : 'categories'
  const requested = searchParams.get('month')
  const month = requested && /^\d{4}-(0[1-9]|1[0-2])$/.test(requested) ? requested : today.slice(0, 7)
  const kind: OverviewKind = searchParams.get('kind') === 'income' ? 'income' : 'expense'
  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(searchParams)
    if (value === null) next.delete(key)
    else next.set(key, value)
    setSearchParams(next, { replace: true })
  }

  const [filters, setFilters] = useState<OverviewFilters>(loadFilters)
  useEffect(() => saveFilters(filters), [filters])
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const [limitEdit, setLimitEdit] = useState<LimitEdit | null>(null)
  const [organizeOpen, setOrganizeOpen] = useState(false)

  const { data: overview, isPending, isError, error, refetch } = useQuery({
    queryKey: ['category-overview', month, filters.accountIds],
    queryFn: () => overviewApi.get(`${month}-01`, filters.accountIds ?? undefined),
    placeholderData: (prev) => prev,
  })
  const { data: accounts = [] } = useQuery({
    queryKey: ['accounts', 'category-overview'],
    queryFn: () => accountsApi.list(false),
  })

  const management = useCategoryManagement()
  const currency = overview?.currency ?? 'BRL'
  const fmt = (amount: number) => mask(formatCurrency(amount, currency, locale))
  const view = useMemo(
    () => (overview ? buildOverviewView(overview, kind, filters) : null),
    [overview, kind, filters],
  )

  const limitMutation = useMutation({
    mutationFn: (body: { scope: LimitEdit['scope']; id: string | null; amount: number | null }) =>
      overviewApi.setLimit({ ...body, month: `${month}-01` }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['category-overview'] })
      queryClient.invalidateQueries({ queryKey: ['budgets'] })
      setLimitEdit(null)
      toast.success(t('categoryOverview.limitSaved'))
    },
    onError: (err) => toast.error(extractApiError(err, t('common.error'))),
  })
  const orderMutation = useMutation({
    mutationFn: (body: OrganizeResult) => overviewApi.setOrder(body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['category-overview'] })
      queryClient.invalidateQueries({ queryKey: ['category-groups'] })
      queryClient.invalidateQueries({ queryKey: ['categories'] })
      setOrganizeOpen(false)
    },
    onError: (err) => toast.error(extractApiError(err, t('common.error'))),
  })

  const uiLocale = i18n.resolvedLanguage ?? i18n.language
  const monthTitle = monthLabel(month, uiLocale).replace(/^\p{L}/u, (l) => l.toLocaleUpperCase(uiLocale))
  const toggleCollapsed = (id: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  const groupName = (g: GroupRow) => (g.isUngrouped ? t('groups.noGroup') : g.name)

  const editGroupLimit = (g: GroupRow) =>
    setLimitEdit({
      scope: 'group', id: g.id, title: g.name, icon: g.icon, color: g.color,
      current: g.limit, prev: g.prev_limit,
      fallback: g.limitIsOwn ? null : g.effectiveLimit,
    })
  const editCategoryLimit = (c: CategoryRow) =>
    setLimitEdit({
      scope: 'category', id: c.id, title: c.name, icon: c.icon, color: c.color,
      current: c.limit, prev: c.prev_limit,
    })
  const editTotalLimit = () =>
    view && overview && setLimitEdit({
      scope: 'total', id: null, title: t('categoryOverview.monthLimit', { month: monthTitle }),
      current: overview.total_limit, prev: overview.prev_total_limit,
      fallback: view.limitIsOwn ? null : view.limit,
    })

  const organizeSections = useMemo(() => {
    if (!overview) return []
    const toItems = (income: boolean) =>
      [...overview.groups]
        .filter((g) => g.is_income === income)
        .sort((a, b) => a.position - b.position || a.name.localeCompare(b.name))
        .map((g) => ({
          id: g.id, name: g.name, icon: g.icon, color: g.color,
          children: [...g.categories]
            .sort((a, b) => a.position - b.position || a.name.localeCompare(b.name))
            .map((c) => ({ id: c.id, name: c.name, icon: c.icon, color: c.color })),
        }))
    return [
      { title: t('categoryOverview.expenses'), items: toItems(false) },
      { title: t('categoryOverview.income'), items: toItems(true) },
    ].filter((s) => s.items.length > 0)
  }, [overview, t])

  const amountCell = (amount: number, limit: number | null, over: boolean, bold: boolean) => (
    <span className="tabular-nums whitespace-nowrap text-sm">
      <span className={cn(bold ? 'font-semibold' : 'font-medium', over ? 'text-rose-500' : 'text-foreground')}>
        {fmt(amount)}
      </span>
      {limit != null && <span className="text-xs text-muted-foreground"> / {fmt(limit)}</span>}
    </span>
  )

  const renderCategory = (c: CategoryRow) => {
    const empty = c.amount === 0
    return (
      <div
        key={c.id}
        className={cn(
          'group/row flex items-center gap-3 ps-10 pe-2 py-2 hover:bg-muted/60 rounded-md',
          (empty || c.excluded) && 'opacity-50',
          c.is_hidden && 'opacity-40',
        )}
      >
        <button
          type="button"
          className="flex flex-1 min-w-0 items-center gap-3 text-start"
          onClick={() => navigate(transactionsLink([c.id], month))}
        >
          <CategoryIcon icon={c.icon} color={c.color} size="sm" />
          <span className="truncate text-sm text-foreground">{c.name}</span>
          {c.is_hidden && <Badge>{t('categories.hiddenBadge')}</Badge>}
          {c.excluded && <Badge>{t('categoryOverview.outOfAnalysis')}</Badge>}
        </button>
        {amountCell(c.amount, c.limit, c.overLimit, false)}
        {canWrite ? (
          <RowMenu>
            {kind === 'expense' && (
              <DropdownMenuItem onClick={() => editCategoryLimit(c)}>
                <Target size={14} /> {c.limit != null ? t('categoryOverview.editLimit') : t('categoryOverview.setLimit')}
              </DropdownMenuItem>
            )}
            <DropdownMenuItem onClick={() => management.openCategoryDialog(c)}>
              <Pencil size={14} /> {t('common.edit')}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => management.toggleCategoryHidden(c)}>
              {c.is_hidden ? <Eye size={14} /> : <EyeOff size={14} />}
              {c.is_hidden ? t('categoryOverview.unhide') : t('categoryOverview.hide')}
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem variant="destructive" onClick={() => management.deleteCategory(c)}>
              <Trash2 size={14} /> {t('common.delete')}
            </DropdownMenuItem>
          </RowMenu>
        ) : <span className="w-7" />}
      </div>
    )
  }

  const renderGroup = (g: GroupRow) => {
    const isCollapsed = collapsed.has(g.id)
    return (
      <div key={g.id} className={cn('py-1', g.is_hidden && 'opacity-50')}>
        <div className="flex items-center gap-2 pe-2 py-1.5 hover:bg-muted/60 rounded-md">
          <button
            type="button"
            className="p-1 text-muted-foreground hover:text-foreground"
            onClick={() => toggleCollapsed(g.id)}
            aria-label={isCollapsed ? t('categories.expandAll') : t('categories.collapseAll')}
          >
            {isCollapsed ? <ChevronRight size={16} /> : <ChevronDown size={16} />}
          </button>
          <button
            type="button"
            className="flex flex-1 min-w-0 items-center gap-2.5 text-start"
            onClick={() => navigate(transactionsLink(g.allCategoryIds, month))}
          >
            <CategoryIcon icon={g.icon} color={g.color} size="sm" />
            <span className="truncate text-sm font-semibold text-foreground">{groupName(g)}</span>
            <span className="text-xs text-muted-foreground">({g.categories.length})</span>
            {g.is_hidden && <Badge>{t('groups.hiddenBadge')}</Badge>}
          </button>
          {amountCell(g.amount, g.effectiveLimit, g.overLimit, true)}
          {canWrite && !g.isUngrouped ? (
            <RowMenu>
              {kind === 'expense' && (
                <DropdownMenuItem onClick={() => editGroupLimit(g)}>
                  <Target size={14} /> {g.limitIsOwn ? t('categoryOverview.editLimit') : t('categoryOverview.setLimit')}
                </DropdownMenuItem>
              )}
              <DropdownMenuItem onClick={() => management.openCategoryDialog(null, g.id)}>
                <Plus size={14} /> {t('categoryOverview.addSubcategory')}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => management.openGroupDialog(g)}>
                <Pencil size={14} /> {t('common.edit')}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => management.toggleGroupHidden(g)}>
                {g.is_hidden ? <Eye size={14} /> : <EyeOff size={14} />}
                {g.is_hidden ? t('categoryOverview.unhide') : t('categoryOverview.hide')}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" onClick={() => management.deleteGroup(g)}>
                <Trash2 size={14} /> {t('common.delete')}
              </DropdownMenuItem>
            </RowMenu>
          ) : <span className="w-7" />}
        </div>
        {!isCollapsed && g.categories.map(renderCategory)}
      </div>
    )
  }

  const slices = view ? donutSlices(view) : []
  const centerBalance = kind === 'expense' && filters.showBalance && view?.limit != null
  const centerValue = view ? (centerBalance ? (view.limit as number) - view.amount : view.amount) : 0

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-center gap-2">
        <h1 className="me-3 text-2xl font-semibold tracking-tight text-foreground">{t('categories.title')}</h1>
        <div className="flex rounded-lg bg-muted p-0.5">
          {([
            ['categories', Shapes, t('categories.title')],
            ['tags', Tag, t('categoryOverview.tags')],
          ] as const).map(([key, Icon, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setParam('tab', key === 'categories' ? null : key)}
              className={cn(
                'flex items-center gap-1.5 rounded-md px-3 py-1 text-sm transition-colors',
                tab === key ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              <Icon size={14} /> {label}
            </button>
          ))}
        </div>
        {tab === 'categories' && (
          <>
            <FiltersPopover
              filters={filters}
              onChange={setFilters}
              accounts={accounts}
              groups={(overview?.groups ?? []).filter((g) => g.is_income === (kind === 'income'))}
            />
            {canWrite && (
              <Button variant="outline" size="sm" className="gap-1.5 h-8" onClick={() => setOrganizeOpen(true)} disabled={!overview}>
                <ArrowDownUp size={13} /> {t('categoryOverview.organize')}
              </Button>
            )}
            {canWrite && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button size="sm" className="ms-auto gap-1.5 h-8">
                    <Plus size={13} /> {t('categoryOverview.new')}
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem onClick={() => management.openGroupDialog(null, kind === 'income')}>
                    <FolderPlus size={14} /> {t('groups.add')}
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => management.openCategoryDialog(null)}>
                    <Plus size={14} /> {t('categories.addCategory')}
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </>
        )}
      </div>

      {tab === 'tags' ? (
        <TagsTab month={month} onMonthChange={(m) => setParam('month', m)} accountIds={filters.accountIds} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[260px_1fr] items-start">
          <div className="bg-card rounded-xl border border-border p-3 lg:sticky lg:top-4">
            <div className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-0.5 text-sm">
              {([
                ['expense', TrendingDown, t('categoryOverview.expenses')],
                ['income', TrendingUp, t('categoryOverview.income')],
              ] as const).map(([key, Icon, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setParam('kind', key === 'expense' ? null : key)}
                  className={cn(
                    'flex items-center justify-center gap-1.5 rounded-md py-1.5 transition-colors',
                    kind === key ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
                  )}
                >
                  <Icon size={14} className={key === 'expense' ? 'text-rose-500' : 'text-emerald-500'} /> {label}
                </button>
              ))}
            </div>

            <div className="mt-3 flex items-center justify-between rounded-lg bg-muted/60 px-1 py-1">
              <button type="button" className="p-1.5 text-muted-foreground hover:text-foreground" onClick={() => setParam('month', shiftMonth(month, -1))} aria-label={t('categoryOverview.prevMonth')}>
                <ChevronLeft size={16} />
              </button>
              <div className="text-center leading-tight">
                <p className="text-[10px] text-muted-foreground">{t('categoryOverview.yourMonth')}</p>
                <p className="text-sm font-semibold text-foreground">{monthTitle}</p>
              </div>
              <button type="button" className="p-1.5 text-muted-foreground hover:text-foreground" onClick={() => setParam('month', shiftMonth(month, 1))} aria-label={t('categoryOverview.nextMonth')}>
                <ChevronRight size={16} />
              </button>
            </div>

            <div className="relative mx-auto mt-3 aspect-square w-full max-w-[220px] text-muted">
              {view ? (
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
                    <p className="text-xs text-muted-foreground">
                      {kind === 'income'
                        ? t('categoryOverview.receivedTotal')
                        : centerBalance
                          ? (centerValue < 0 ? t('categoryOverview.overLimit') : t('categoryOverview.balance'))
                          : t('categoryOverview.spentTotal')}
                    </p>
                    <p className={cn('text-2xl font-semibold tabular-nums', centerBalance && centerValue < 0 ? 'text-rose-500' : 'text-foreground')}>
                      {fmt(Math.abs(centerValue))}
                    </p>
                    {kind === 'expense' && (
                      <button
                        type="button"
                        disabled={!canWrite}
                        onClick={editTotalLimit}
                        className="mt-0.5 flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground disabled:hover:text-muted-foreground"
                      >
                        {view.limit != null
                          ? <>{centerBalance ? `/ ${fmt(view.limit)}` : `${fmt(view.amount)} / ${fmt(view.limit)}`}</>
                          : t('categoryOverview.setMonthLimit')}
                        {canWrite && <Pencil size={11} />}
                      </button>
                    )}
                  </div>
                </>
              ) : (
                <Skeleton className="h-full w-full rounded-full" />
              )}
            </div>
          </div>

          <div className="bg-card rounded-xl border border-border p-2">
            {isError ? (
              <div className="p-6 text-center text-sm text-muted-foreground">
                {extractApiError(error, t('common.error'))}
                <Button variant="outline" size="sm" className="ms-3" onClick={() => refetch()}>{t('common.retry')}</Button>
              </div>
            ) : isPending || !view ? (
              <div className="space-y-2 p-2">
                {Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-8 w-full" />)}
              </div>
            ) : view.groups.length === 0 ? (
              <div className="p-10 text-center text-sm text-muted-foreground">
                {kind === 'income' ? t('categoryOverview.emptyIncome') : t('categoryOverview.emptyExpense')}
                {!filters.showAll && (
                  <button type="button" className="ms-1 text-primary" onClick={() => setFilters({ ...filters, showAll: true })}>
                    {t('categoryOverview.showAll')}
                  </button>
                )}
              </div>
            ) : (
              view.groups.map(renderGroup)
            )}
          </div>
        </div>
      )}

      <LimitDialog
        target={limitEdit}
        pending={limitMutation.isPending}
        fmt={fmt}
        onClose={() => setLimitEdit(null)}
        onSave={(amount) => limitEdit && limitMutation.mutate({ scope: limitEdit.scope, id: limitEdit.id, amount })}
      />
      <OrganizeDialog
        open={organizeOpen}
        sections={organizeSections}
        pending={orderMutation.isPending}
        onClose={() => setOrganizeOpen(false)}
        onSave={(result) => orderMutation.mutate(result)}
      />
      {management.dialogs}
    </div>
  )
}

function Badge({ children }: { children: React.ReactNode }) {
  return (
    <span className="shrink-0 rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
      {children}
    </span>
  )
}

function RowMenu({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button type="button" className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground" aria-label={t('categoryOverview.actions')}>
          <MoreVertical size={15} />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">{children}</DropdownMenuContent>
    </DropdownMenu>
  )
}
