import { SearchIcon, SearchXIcon } from "lucide-react"

import { DecisionBadge, SeverityDot } from "@/components/marks"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import type { Category, Decision, Observation, Severity } from "@/lib/api"
import { CATEGORIES, CATEGORY_LABEL, chainage, count, DECISIONS, DECISION_LABEL, SEVERITIES, SEVERITY_LABEL } from "@/lib/format"
import { activeFilterCount, useWorkbench } from "@/lib/store"
import { cn } from "@/lib/utils"

const ANY = "any"

const CATEGORY_ITEMS = [{ value: ANY, label: "Every kind of check" }, ...CATEGORIES.map((c) => ({ value: c, label: CATEGORY_LABEL[c] }))]
const DECISION_ITEMS = [{ value: ANY, label: "Any decision" }, ...DECISIONS.map((d) => ({ value: d, label: DECISION_LABEL[d] }))]

interface Props {
  all: Observation[]
  shown: Observation[]
  checked: Set<string>
  onChecked: (next: Set<string>) => void
}

export function ObservationFilters({ all }: { all: Observation[] }) {
  const { filters, setFilters } = useWorkbench()
  const counts = Object.fromEntries(SEVERITIES.map((s) => [s, all.filter((o) => o.severity === s).length])) as Record<Severity, number>

  return (
    <div className="flex flex-col gap-2">
      <div className="relative">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          type="search"
          aria-label="Search observations"
          placeholder="Search by word, check or clause"
          value={filters.search}
          className="pl-8"
          onChange={(event) => setFilters({ search: event.target.value })}
        />
      </div>
      <ToggleGroup
        multiple
        variant="outline"
        size="sm"
        spacing={1}
        aria-label="Severity"
        value={filters.severities}
        onValueChange={(value) => setFilters({ severities: value as Severity[] })}
        className="flex-wrap"
      >
        {SEVERITIES.map((severity) => (
          <ToggleGroupItem key={severity} value={severity} disabled={counts[severity] === 0}>
            <SeverityDot severity={severity} />
            {SEVERITY_LABEL[severity]}
            <span className="text-muted-foreground">{counts[severity]}</span>
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <div className="grid grid-cols-2 gap-2">
        <Select
          items={CATEGORY_ITEMS}
          value={(filters.categories[0] ?? ANY) as string}
          onValueChange={(value) => setFilters({ categories: value === ANY ? [] : [value as Category] })}
        >
          <SelectTrigger size="sm" className="w-full" aria-label="Kind of check">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {CATEGORY_ITEMS.map((item) => (
                <SelectItem key={item.value} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select
          items={DECISION_ITEMS}
          value={(filters.decisions[0] ?? ANY) as string}
          onValueChange={(value) => setFilters({ decisions: value === ANY ? [] : [value as Decision] })}
        >
          <SelectTrigger size="sm" className="w-full" aria-label="Decision">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {DECISION_ITEMS.map((item) => (
                <SelectItem key={item.value} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>
    </div>
  )
}

export function ObservationList({ all, shown, checked, onChecked }: Props) {
  const { filters, clearFilters, selected, select } = useWorkbench()
  const active = activeFilterCount(filters)

  function toggle(id: string, on: boolean) {
    const next = new Set(checked)
    if (on) next.add(id)
    else next.delete(id)
    onChecked(next)
  }

  if (shown.length === 0) {
    return (
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <SearchXIcon />
          </EmptyMedia>
          <EmptyTitle>{all.length === 0 ? "No observation in this review" : "No observation matches"}</EmptyTitle>
          <EmptyDescription>
            {all.length === 0
              ? "Every check that ran passed. See the Coverage tab for what was read and what was checked."
              : "Loosen the filters or clear the stretch picked on the strip."}
          </EmptyDescription>
        </EmptyHeader>
        {active > 0 && (
          <EmptyContent>
            <Button variant="outline" size="sm" onClick={clearFilters}>
              Clear filters
            </Button>
          </EmptyContent>
        )}
      </Empty>
    )
  }

  return (
    <div className="flex min-h-0 flex-col gap-2">
      <div className="flex items-center justify-between text-xs text-muted-foreground">
        <span>
          {shown.length === all.length ? count(all.length, "observation") : `${shown.length} of ${count(all.length, "observation")}`}
        </span>
        {active > 0 && (
          <Button variant="ghost" size="xs" onClick={clearFilters}>
            Clear filters
          </Button>
        )}
      </div>
      <ScrollArea className="h-[min(70vh,720px)] rounded-lg border bg-sheet">
        <ul className="divide-y">
          {shown.map((o) => (
            <li key={o.id} data-observation={o.id} className={cn("flex items-start gap-2.5 px-2.5 py-2", selected === o.id && "bg-accent")}>
              <Checkbox
                className="mt-1"
                aria-label={`Select observation: ${o.title}`}
                checked={checked.has(o.id)}
                onCheckedChange={(on) => toggle(o.id, on === true)}
              />
              <button
                type="button"
                onClick={() => select(o.id)}
                aria-current={selected === o.id || undefined}
                className="flex min-w-0 flex-1 flex-col gap-1 rounded-sm text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <span className="flex items-start gap-2">
                  <SeverityDot severity={o.severity} className="mt-1.5" />
                  <span className="text-sm/snug">{o.title}</span>
                </span>
                <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1 pl-4.5 text-xs text-muted-foreground">
                  <span>{o.check_id}</span>
                  <span>{CATEGORY_LABEL[o.category]}</span>
                  {o.chainage !== null && <span>Ch. {chainage(o.chainage)}</span>}
                  {o.status !== "pending_review" && <DecisionBadge status={o.status} />}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </ScrollArea>
    </div>
  )
}
