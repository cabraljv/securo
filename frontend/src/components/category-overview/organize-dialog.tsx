import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core'
import {
  SortableContext,
  arrayMove,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { ChevronDown, ChevronRight, ChevronUp, GripVertical } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { CategoryIcon } from '@/components/category-icon'
import { cn } from '@/lib/utils'

export interface OrganizeItem {
  id: string
  name: string
  icon: string
  color: string
  children?: OrganizeItem[]
}

export interface OrganizeResult {
  groups: string[]
  categories: Record<string, string[]>
}

/** "Organizar": the order of groups, and of the categories inside each. */
export function OrganizeDialog({
  open,
  sections,
  pending,
  onClose,
  onSave,
}: {
  open: boolean
  sections: { title: string; items: OrganizeItem[] }[]
  pending: boolean
  onClose: () => void
  onSave: (result: OrganizeResult) => void
}) {
  const { t } = useTranslation()
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="flex max-h-[calc(100dvh-2rem)] flex-col overflow-hidden sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t('categoryOverview.organizeTitle')}</DialogTitle>
        </DialogHeader>
        {open && <OrganizeBody sections={sections} pending={pending} onSave={onSave} />}
      </DialogContent>
    </Dialog>
  )
}

function OrganizeBody({
  sections, pending, onSave,
}: {
  sections: { title: string; items: OrganizeItem[] }[]
  pending: boolean
  onSave: (result: OrganizeResult) => void
}) {
  const { t } = useTranslation()
  const [state, setState] = useState(sections)
  const [expanded, setExpanded] = useState<Set<string>>(new Set())

  const setItems = (sectionIndex: number, items: OrganizeItem[]) =>
    setState((prev) => prev.map((s, i) => (i === sectionIndex ? { ...s, items } : s)))

  const setChildren = (sectionIndex: number, parentId: string, children: OrganizeItem[]) =>
    setItems(
      sectionIndex,
      state[sectionIndex].items.map((item) => (item.id === parentId ? { ...item, children } : item)),
    )

  const save = () => {
    const groups = state.flatMap((s) => s.items.map((item) => item.id))
    const categories: Record<string, string[]> = {}
    for (const section of state) {
      for (const item of section.items) {
        if (item.children?.length) categories[item.id] = item.children.map((c) => c.id)
      }
    }
    onSave({ groups, categories })
  }

  return (
    <>
      <div className="min-h-0 flex-1 overflow-y-auto pe-1 space-y-4">
        {state.map((section, sectionIndex) => (
          <div key={section.title}>
            <p className="text-xs text-muted-foreground mb-1">{section.title}</p>
            <SortableList
              items={section.items}
              onChange={(items) => setItems(sectionIndex, items)}
              renderExtra={(item) =>
                item.children && item.children.length > 1 ? (
                  <button
                    type="button"
                    className="p-1 text-muted-foreground hover:text-foreground"
                    aria-label={t('categoryOverview.organizeSubcategories')}
                    onClick={() =>
                      setExpanded((prev) => {
                        const next = new Set(prev)
                        if (next.has(item.id)) next.delete(item.id)
                        else next.add(item.id)
                        return next
                      })
                    }
                  >
                    {expanded.has(item.id) ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  </button>
                ) : (
                  <span className="w-[22px]" />
                )
              }
              renderBelow={(item) =>
                expanded.has(item.id) && item.children ? (
                  <div className="ms-8 my-1 border-s border-border ps-2">
                    <SortableList
                      items={item.children}
                      onChange={(children) => setChildren(sectionIndex, item.id, children)}
                    />
                  </div>
                ) : null
              }
            />
          </div>
        ))}
      </div>
      <DialogFooter className="mt-2 shrink-0 border-t pt-4">
        <Button className="w-full" onClick={save} disabled={pending}>
          {t('categoryOverview.done')}
        </Button>
      </DialogFooter>
    </>
  )
}

function SortableList({
  items,
  onChange,
  renderExtra,
  renderBelow,
}: {
  items: OrganizeItem[]
  onChange: (items: OrganizeItem[]) => void
  renderExtra?: (item: OrganizeItem) => React.ReactNode
  renderBelow?: (item: OrganizeItem) => React.ReactNode
}) {
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )
  const move = (from: number, to: number) => {
    if (to < 0 || to >= items.length) return
    onChange(arrayMove(items, from, to))
  }
  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (!over || active.id === over.id) return
    move(items.findIndex((i) => i.id === active.id), items.findIndex((i) => i.id === over.id))
  }
  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
      <SortableContext items={items.map((i) => i.id)} strategy={verticalListSortingStrategy}>
        {items.map((item, index) => (
          <SortableRow
            key={item.id}
            item={item}
            first={index === 0}
            last={index === items.length - 1}
            onUp={() => move(index, index - 1)}
            onDown={() => move(index, index + 1)}
            extra={renderExtra?.(item)}
            below={renderBelow?.(item)}
          />
        ))}
      </SortableContext>
    </DndContext>
  )
}

function SortableRow({
  item, first, last, onUp, onDown, extra, below,
}: {
  item: OrganizeItem
  first: boolean
  last: boolean
  onUp: () => void
  onDown: () => void
  extra?: React.ReactNode
  below?: React.ReactNode
}) {
  const { t } = useTranslation()
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
    useSortable({ id: item.id })
  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn('rounded-md', isDragging && 'relative z-10 bg-muted shadow')}
    >
      <div className="flex items-center gap-2 py-1">
        <button
          type="button"
          ref={setActivatorNodeRef}
          {...attributes}
          {...listeners}
          className="cursor-grab touch-none text-muted-foreground hover:text-foreground"
          aria-label={t('categoryOverview.dragToReorder', { name: item.name })}
        >
          <GripVertical size={14} />
        </button>
        <CategoryIcon icon={item.icon} color={item.color} size="sm" />
        <span className="flex-1 truncate text-sm text-foreground">{item.name}</span>
        <button type="button" className="p-1 text-muted-foreground hover:text-foreground disabled:opacity-30" disabled={first} onClick={onUp} aria-label={t('categoryOverview.moveUp')}>
          <ChevronUp size={14} />
        </button>
        <button type="button" className="p-1 text-muted-foreground hover:text-foreground disabled:opacity-30" disabled={last} onClick={onDown} aria-label={t('categoryOverview.moveDown')}>
          <ChevronDown size={14} />
        </button>
        {extra}
      </div>
      {below}
    </div>
  )
}
