import { GitCompareArrowsIcon } from "lucide-react"

import { SeverityDot } from "@/components/marks"
import { ComplianceCheck } from "@/components/review/replies"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useLoad } from "@/hooks/use-load"
import { api, type Brief, type ReviewRow } from "@/lib/api"
import { chainage } from "@/lib/format"
import { cn } from "@/lib/utils"

type Item = Brief & { was?: string }

function Column({ title, lead, items, tone }: { title: string; lead: string; items: Item[]; tone: "settled" | "muted" | "critical" }) {
  return (
    <section className="flex min-w-0 flex-col gap-2">
      <div className="flex flex-col gap-0.5">
        <h3 className="flex items-baseline gap-2 text-base font-semibold">
          <span className={cn(tone === "settled" && "text-settled", tone === "critical" && "text-critical")}>{items.length}</span>
          {title}
        </h3>
        <p className="text-xs text-muted-foreground">{lead}</p>
      </div>
      <ul className="divide-y rounded-lg border bg-sheet">
        {items.map((o) => (
          <li key={o.id} className="flex items-start gap-2 px-2.5 py-2 text-sm/snug">
            <SeverityDot severity={o.severity} className="mt-1.5" />
            <span className="flex min-w-0 flex-col gap-0.5">
              <span className={cn(tone === "settled" && "text-muted-foreground line-through decoration-muted-foreground/40")}>{o.title}</span>
              {o.was && (
                <span className="text-xs text-muted-foreground" data-testid="changed-figures">
                  Figures changed. Earlier: <span className="line-through decoration-muted-foreground/40">{o.was}</span>
                </span>
              )}
              <span className="text-xs text-muted-foreground">
                {o.check_id}
                {o.chainage !== null ? `, Ch. ${chainage(o.chainage)}` : ""}
              </span>
            </span>
          </li>
        ))}
        {items.length === 0 && <li className="px-2.5 py-2 text-sm text-muted-foreground">None</li>}
      </ul>
    </section>
  )
}

/** What changed between an earlier submission and this one. */
export function Changes({
  review,
  earlier,
  other,
  onOther,
}: {
  review: ReviewRow
  earlier: ReviewRow[]
  other: string | null
  onOther: (id: string) => void
}) {
  const { data, error, loading } = useLoad(
    () => (other ? api.compare(review.id, other) : Promise.resolve(null)),
    `compare:${review.id}:${other}`,
  )

  if (earlier.length === 0) {
    return (
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <GitCompareArrowsIcon />
          </EmptyMedia>
          <EmptyTitle>This is the first submission</EmptyTitle>
          <EmptyDescription>
            When the consultant resubmits, upload it to the same project. This tab then shows which observations are
            resolved, which persist and which are new.
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  const items = earlier.map((r) => ({ value: r.id, label: r.label }))

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span>Compared with</span>
        <Select items={items} value={other} onValueChange={(value) => onOther(String(value))}>
          <SelectTrigger size="sm" aria-label="Earlier submission">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {items.map((item) => (
                <SelectItem key={item.value} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>
      {error && (
        <Alert variant="destructive">
          <AlertTitle>The comparison did not load</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {loading && <Skeleton className="h-64" />}
      {data && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Column title="resolved" lead="Raised earlier, not found in this submission." items={data.resolved} tone="settled" />
          <Column title="still open" lead="Raised earlier and found again. Officer decisions carry over." items={[...(data.changed ?? []), ...data.persisting]} tone="muted" />
          <Column title="new" lead="Not in the earlier submission. A correction can introduce an error." items={data.new} tone="critical" />
        </div>
      )}
      {data && other && (
        <section className="flex flex-col gap-2">
          <h3 className="text-base font-semibold">The consultant's replies against this submission</h3>
          <ComplianceCheck reviewId={review.id} earlierId={other} />
        </section>
      )}
    </div>
  )
}
