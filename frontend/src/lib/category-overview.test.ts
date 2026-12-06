import { describe, expect, it } from 'vitest'
import { buildOverviewView, donutSlices, transactionsLink } from '@/lib/category-overview'
import type { CategoryOverview, OverviewCategory, OverviewGroup } from '@/types'

const cat = (id: string, amount: number, limit: number | null = null, extra: Partial<OverviewCategory> = {}): OverviewCategory => ({
  id, name: id, icon: 'x', color: '#000000', position: 0, is_hidden: false, is_ignored: false,
  treat_as_transfer: false, is_system: false, group_id: null, amount, limit, prev_limit: null, ...extra,
})
const group = (id: string, categories: OverviewCategory[], extra: Partial<OverviewGroup> = {}): OverviewGroup => ({
  id, name: id, icon: 'x', color: '#111111', position: 0, is_hidden: false, is_income: false,
  is_system: false, limit: null, prev_limit: null, categories, ...extra,
})
const overview = (groups: OverviewGroup[], extra: Partial<CategoryOverview> = {}): CategoryOverview => ({
  month: '2026-12-01', currency: 'BRL', total_limit: null, prev_total_limit: null, groups, ungrouped: [], ...extra,
})

describe('buildOverviewView', () => {
  const data = overview([
    group('housing', [cat('rent', 2100, 2000), cat('tax', 0)], { limit: 2800, position: 1 }),
    group('food', [cat('restaurants', 216, 600), cat('delivery', 84, 500)], { position: 0 }),
    group('empty', [cat('nothing', 0)]),
    group('salary', [cat('pay', 12517)], { is_income: true }),
  ])

  it('sorts groups by money, sums them, and uses own or summed limits', () => {
    const view = buildOverviewView(data, 'expense', { showAll: false, excludedCategoryIds: [] })
    expect(view.groups.map((g) => g.id)).toEqual(['housing', 'food'])
    const [housing, food] = view.groups
    expect(housing.amount).toBe(2100)
    expect(housing.effectiveLimit).toBe(2800)
    expect(housing.limitIsOwn).toBe(true)
    expect(food.effectiveLimit).toBe(1100)
    expect(food.limitIsOwn).toBe(false)
    expect(housing.categories[0].overLimit).toBe(true)
    expect(view.amount).toBe(2400)
    // No total of its own: the month adds up the group limits
    expect(view.limit).toBe(3900)
    expect(view.limitIsOwn).toBe(false)
  })

  it('shows every group with showAll, and income on its own', () => {
    expect(buildOverviewView(data, 'expense', { showAll: true, excludedCategoryIds: [] }).groups).toHaveLength(3)
    const income = buildOverviewView(data, 'income', { showAll: false, excludedCategoryIds: [] })
    expect(income.groups.map((g) => g.id)).toEqual(['salary'])
    expect(income.amount).toBe(12517)
    expect(income.limit).toBeNull()
  })

  it('leaves excluded categories out of the totals but keeps them listed', () => {
    const view = buildOverviewView(data, 'expense', { showAll: false, excludedCategoryIds: ['restaurants'] })
    const food = view.groups.find((g) => g.id === 'food')!
    expect(food.amount).toBe(84)
    expect(food.effectiveLimit).toBe(500)
    expect(food.categories.find((c) => c.id === 'restaurants')!.excluded).toBe(true)
  })

  it('prefers the month limit of its own', () => {
    const view = buildOverviewView({ ...data, total_limit: 8865 }, 'expense', { showAll: false, excludedCategoryIds: [] })
    expect(view.limit).toBe(8865)
    expect(view.limitIsOwn).toBe(true)
    const slices = donutSlices(view)
    expect(slices.at(-1)).toEqual({ key: 'remaining', value: 6465, color: 'currentColor' })
  })
})

describe('transactionsLink', () => {
  it('filters the month and the categories', () => {
    expect(transactionsLink(['a', 'b'], '2026-02')).toBe(
      '/transactions?category_id=a%2Cb&from=2026-02-01&to=2026-02-28',
    )
  })
})
