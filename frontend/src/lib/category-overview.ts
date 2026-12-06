/**
 * Categories screen (fork): what the screen shows, from the overview the API
 * returns and the person's filters. Pure, so it is tested on its own.
 */
import type { CategoryOverview, OverviewCategory, OverviewGroup } from '@/types'

export type OverviewKind = 'expense' | 'income'

export interface OverviewFilters {
  /** Rows without money or a limit, and hidden ones, are shown too */
  showAll: boolean
  /** The donut's centre shows what is left of the limit instead of the total */
  showBalance: boolean
  /** Accounts the numbers come from; null = every account */
  accountIds: string[] | null
  /** Categories left out of the analysis (totals and donut) */
  excludedCategoryIds: string[]
}

export const DEFAULT_FILTERS: OverviewFilters = {
  showAll: false,
  showBalance: true,
  accountIds: null,
  excludedCategoryIds: [],
}

export interface CategoryRow extends OverviewCategory {
  excluded: boolean
  overLimit: boolean
}

export interface GroupRow extends Omit<OverviewGroup, 'categories'> {
  /** Ungrouped categories come as a group with id null */
  id: string
  isUngrouped: boolean
  amount: number
  /** The group's own limit, else the sum of its categories' limits */
  effectiveLimit: number | null
  limitIsOwn: boolean
  overLimit: boolean
  categories: CategoryRow[]
  /** Every category of the group, shown or not, for "open in transactions" */
  allCategoryIds: string[]
}

export interface OverviewView {
  groups: GroupRow[]
  amount: number
  limit: number | null
  limitIsOwn: boolean
}

export const UNGROUPED_ID = '__ungrouped__'

const byAmountThenPosition = <T extends { amount: number; position: number; name: string }>(a: T, b: T) =>
  b.amount - a.amount || a.position - b.position || a.name.localeCompare(b.name)

const sum = (values: number[]) => values.reduce((total, value) => total + value, 0)

/** Rounds to cents, so float sums of money compare cleanly. */
const cents = (value: number) => Math.round(value * 100) / 100

export function buildOverviewView(
  overview: CategoryOverview,
  kind: OverviewKind,
  filters: Pick<OverviewFilters, 'showAll' | 'excludedCategoryIds'>,
): OverviewView {
  const excluded = new Set(filters.excludedCategoryIds)
  const sourceGroups: OverviewGroup[] = overview.groups.filter((g) => g.is_income === (kind === 'income'))
  if (kind === 'expense' && overview.ungrouped.length > 0) {
    sourceGroups.push({
      id: UNGROUPED_ID,
      name: '',
      icon: 'circle-help',
      color: '#6B7280',
      position: Number.MAX_SAFE_INTEGER,
      is_hidden: false,
      is_income: false,
      is_system: false,
      limit: null,
      prev_limit: null,
      categories: overview.ungrouped,
    })
  }

  const groups: GroupRow[] = []
  for (const group of sourceGroups) {
    const categories: CategoryRow[] = group.categories.map((cat) => ({
      ...cat,
      excluded: excluded.has(cat.id),
      overLimit: cat.limit != null && cat.amount > cat.limit + 0.005,
    }))
    const counted = categories.filter((cat) => !cat.excluded && !cat.is_hidden)
    const amount = cents(sum(counted.map((cat) => cat.amount)))
    const catLimits = counted.filter((cat) => cat.limit != null).map((cat) => cat.limit as number)
    const effectiveLimit = group.limit ?? (catLimits.length > 0 ? cents(sum(catLimits)) : null)

    const visibleCategories = categories
      .filter((cat) => filters.showAll || !cat.is_hidden)
      .sort(byAmountThenPosition)

    const row: GroupRow = {
      ...group,
      isUngrouped: group.id === UNGROUPED_ID,
      amount,
      effectiveLimit,
      limitIsOwn: group.limit != null,
      overLimit: effectiveLimit != null && amount > effectiveLimit + 0.005,
      categories: visibleCategories,
      allCategoryIds: group.categories.map((cat) => cat.id),
    }
    const hasSomething = amount > 0 || effectiveLimit != null
    if (filters.showAll || (!group.is_hidden && hasSomething)) groups.push(row)
  }
  groups.sort(byAmountThenPosition)

  const counting = groups.filter((g) => !g.is_hidden)
  const amount = cents(sum(counting.map((g) => g.amount)))
  let limit: number | null = null
  let limitIsOwn = false
  if (kind === 'expense') {
    if (overview.total_limit != null) {
      limit = overview.total_limit
      limitIsOwn = true
    } else {
      // Without a total of its own, the month adds up every group's limit,
      // including groups hidden here for having nothing yet.
      const all = buildAllGroupLimits(overview, excluded)
      limit = all.length > 0 ? cents(sum(all)) : null
    }
  }
  return { groups, amount, limit, limitIsOwn }
}

/** Effective limits of every expense group (and ungrouped category), shown or not. */
function buildAllGroupLimits(overview: CategoryOverview, excluded: Set<string>): number[] {
  const limits: number[] = []
  for (const group of overview.groups) {
    if (group.is_income || group.is_hidden) continue
    if (group.limit != null) {
      limits.push(group.limit)
      continue
    }
    for (const cat of group.categories) {
      if (cat.limit != null && !excluded.has(cat.id) && !cat.is_hidden) limits.push(cat.limit)
    }
  }
  for (const cat of overview.ungrouped) {
    if (cat.limit != null && !excluded.has(cat.id) && !cat.is_hidden) limits.push(cat.limit)
  }
  return limits
}

/** Slices of the donut: one per group with money, then what is left of the limit. */
export function donutSlices(view: OverviewView): { key: string; value: number; color: string }[] {
  const slices = view.groups
    .filter((g) => !g.is_hidden && g.amount > 0)
    .map((g) => ({ key: g.id, value: g.amount, color: g.color }))
  if (view.limit != null && view.limit > view.amount) {
    slices.push({ key: 'remaining', value: cents(view.limit - view.amount), color: 'currentColor' })
  }
  return slices
}

/** The transactions screen, filtered to these categories in the month. */
export function transactionsLink(categoryIds: string[], month: string): string {
  const [y, m] = month.split('-').map(Number)
  const last = new Date(y, m, 0).getDate()
  const params = new URLSearchParams({
    category_id: categoryIds.join(','),
    from: `${month}-01`,
    to: `${month}-${String(last).padStart(2, '0')}`,
  })
  return `/transactions?${params.toString()}`
}

const STORAGE_KEY = 'securo.categoryOverview.filters'

export function loadFilters(): OverviewFilters {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return DEFAULT_FILTERS
    return { ...DEFAULT_FILTERS, ...JSON.parse(raw) }
  } catch {
    return DEFAULT_FILTERS
  }
}

export function saveFilters(filters: OverviewFilters): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(filters))
  } catch {
    // Private mode or a full storage: the filters just don't persist
  }
}
