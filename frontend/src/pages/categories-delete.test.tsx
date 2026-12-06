/**
 * Deleting a category from the categories page (fork: from the row menu of
 * the Visor-style overview).
 *
 * The page asks what the category still holds before it deletes anything, so
 * the user is only interrupted when there is something to decide.
 */
import { createContext } from 'react'
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'

import CategoriesPage from '@/pages/categories'
import { renderWithProviders } from '@/test/utils'

const api = vi.hoisted(() => ({
  categories: {
    listIncludingHidden: vi.fn(),
    usage: vi.fn(),
    delete: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    ruleUsage: vi.fn(),
  },
  categoryGroups: {
    listIncludingHidden: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    delete: vi.fn(),
  },
  categoryOverview: { get: vi.fn(), setLimit: vi.fn(), setOrder: vi.fn() },
  accounts: { list: vi.fn() },
  tagsApi: { overview: vi.fn() },
}))

vi.mock('@/lib/api', () => api)
vi.mock('@/hooks/use-display-locale', () => ({ useDisplayLocale: () => 'en-US', useDateLocale: () => 'en-US' }))
vi.mock('@/hooks/use-timezone', () => ({ useEffectiveTimezone: () => 'UTC' }))
vi.mock('@/contexts/workspace-context', () => ({
  useWorkspace: () => ({ canWrite: true }),
  WorkspaceContext: createContext<{ canWrite: boolean } | undefined>({ canWrite: true }),
}))

function category(id: string, name: string, overrides = {}) {
  return {
    id,
    user_id: 'user-1',
    name,
    icon: 'circle-help',
    color: '#6366f1',
    group_id: null,
    is_system: true,
    is_hidden: false,
    treat_as_transfer: false,
    is_ignored: false,
    position: 0,
    amount: 10,
    limit: null,
    prev_limit: null,
    ...overrides,
  }
}

const FOOD = category('food', 'Food', { amount: 20 })
const TRANSPORT = category('transport', 'Transport')

const NO_USAGE = { transactions: 0, budgets: 0, recurring_transactions: 0, rules: [] }

beforeEach(() => {
  vi.clearAllMocks()
  api.categories.listIncludingHidden.mockResolvedValue([FOOD, TRANSPORT])
  api.categoryGroups.listIncludingHidden.mockResolvedValue([])
  api.categories.delete.mockResolvedValue(undefined)
  api.accounts.list.mockResolvedValue([])
  api.categoryOverview.get.mockResolvedValue({
    month: '2026-12-01',
    currency: 'USD',
    total_limit: null,
    prev_total_limit: null,
    groups: [],
    ungrouped: [FOOD, TRANSPORT],
  })
})

async function clickDelete(user: ReturnType<typeof renderWithProviders>['user'], name: string) {
  const row = (await screen.findByText(name)).closest('button')!.parentElement!
  await user.click(within(row).getByRole('button', { name: 'Actions' }))
  await user.click(await screen.findByRole('menuitem', { name: /Delete/ }))
}

describe('deleting a category', () => {
  it('goes straight to the plain confirmation when nothing points at it', async () => {
    api.categories.usage.mockResolvedValue(NO_USAGE)
    const { user } = renderWithProviders(<CategoriesPage />)

    await clickDelete(user, 'Food')

    expect(await screen.findByText('Delete category?')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^Delete$/ }))
    await waitFor(() => expect(api.categories.delete).toHaveBeenCalledWith('food', undefined))
  })

  it('asks where the entries go when the category is still in use', async () => {
    api.categories.usage.mockResolvedValue({
      transactions: 142,
      budgets: 2,
      recurring_transactions: 0,
      rules: [{ id: 'rule-1', name: 'Groceries' }],
    })
    const { user } = renderWithProviders(<CategoriesPage />)

    await clickDelete(user, 'Food')

    expect(await screen.findByText('Delete Food?')).toBeInTheDocument()
    expect(screen.getByText('142')).toBeInTheDocument()
    expect(screen.queryByText('Recurring')).not.toBeInTheDocument()

    const confirm = screen.getByRole('button', { name: /Delete and move/ })
    expect(confirm).toBeDisabled()

    await user.click(screen.getByRole('button', { name: /Select category/ }))
    await user.click(await screen.findByRole('option', { name: /Transport/ }))
    await waitFor(() => expect(confirm).toBeEnabled())

    await user.click(confirm)
    await waitFor(() =>
      expect(api.categories.delete).toHaveBeenCalledWith('food', 'transport'),
    )
  })

  it('does not offer the category being deleted as its own destination', async () => {
    api.categories.usage.mockResolvedValue({ ...NO_USAGE, transactions: 3 })
    const { user } = renderWithProviders(<CategoriesPage />)

    await clickDelete(user, 'Food')
    await screen.findByText('Delete Food?')
    await user.click(screen.getByRole('button', { name: /Select category/ }))

    const options = await screen.findAllByRole('option')
    expect(options.map((option) => option.textContent)).toEqual(['Transport'])
  })
})

describe('the overview', () => {
  it('lists categories by spending, with the month total in the donut', async () => {
    renderWithProviders(<CategoriesPage />)
    const food = await screen.findByText('Food')
    const transport = screen.getByText('Transport')
    // Food (20) comes before Transport (10)
    expect(food.compareDocumentPosition(transport) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    // The donut's centre and the "no group" row both read 30
    expect(screen.getAllByText('$30.00')).toHaveLength(2)
  })

  it('saves a limit for a category from this month on', async () => {
    api.categoryOverview.setLimit.mockResolvedValue(undefined)
    const { user } = renderWithProviders(<CategoriesPage />, { route: '/categories?month=2026-12' })
    const row = (await screen.findByText('Food')).closest('button')!.parentElement!
    await user.click(within(row).getByRole('button', { name: 'Actions' }))
    await user.click(await screen.findByRole('menuitem', { name: /Set limit/ }))
    await user.type(await screen.findByLabelText('Spending limit'), '600')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(api.categoryOverview.setLimit).toHaveBeenCalledWith({
        scope: 'category', id: 'food', month: '2026-12-01', amount: 600,
      }),
    )
  })
})
