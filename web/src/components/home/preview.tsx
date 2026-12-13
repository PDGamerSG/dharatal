import { Link } from "react-router"
import NumberFlow from "@number-flow/react"
import { ArrowRightIcon, FileTextIcon } from "lucide-react"

import { SeverityBadge } from "@/components/marks"
import { Skeleton } from "@/components/ui/skeleton"
import type { ReviewResult, ReviewRow, Severity } from "@/lib/api"
import { chainage, crore, SEVERITIES, SEVERITY_LABEL } from "@/lib/format"
import { cn } from "@/lib/utils"

const DOT: Record<Severity, string> = {
  critical: "bg-critical",
  major: "bg-major",
  minor: "bg-minor",
  advisory: "bg-advisory",
}

const RANK: Record<Severity, number> = { critical: 0, major: 1, minor: 2, advisory: 3 }

/** The live demo review drawn as a product card: counts, the corridor strip and the first findings. */
export function ReviewPreview({ review }: { review: (ReviewRow & { result?: ReviewResult }) | null }) {
  const result = review?.result
  if (!review || !result) {
    return (
      <div className="surface flex flex-col gap-4 p-5">
        <Skeleton className="h-5 w-2/3" />
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    )
  }
  const start = result.alignment?.start_chainage ?? result.project.start_chainage_m ?? 0
  const length = result.alignment?.length_m ?? Math.max(1, (result.project.end_chainage_m ?? 1) - start)
  const placed = result.observations.filter((o) => o.chainage !== null)
  const top = [...result.observations].sort((a, b) => RANK[a.severity] - RANK[b.severity] || b.confidence - a.confidence).slice(0, 3)
  const stake = result.summary.omission_cost

  return (
    <div className="surface overflow-hidden">
      <div className="flex items-center gap-2 border-b bg-muted/50 px-4 py-2.5">
        <span className="size-2.5 rounded-full bg-critical/70" />
        <span className="size-2.5 rounded-full bg-stone" />
        <span className="size-2.5 rounded-full bg-settled/70" />
        <span className="ml-2 truncate font-mono text-[11px] text-muted-foreground">dharatal.pallabdas.me/reviews/{review.id}</span>
      </div>
      <div className="flex flex-col gap-5 p-5">
        <div className="flex flex-col gap-1">
          <p className="eyebrow">{review.label}</p>
          <p className="line-clamp-1 font-semibold tracking-tight">{result.project.name}</p>
          {stake && stake.high > 0 && (
            <p className="text-sm text-muted-foreground">
              Missing structures put <span className="font-mono font-medium text-foreground">{crore(stake.high)}</span> at stake
            </p>
          )}
        </div>

        <div className="grid grid-cols-4 gap-2">
          {SEVERITIES.map((severity) => (
            <div key={severity} className="rounded-lg border bg-background px-3 py-2">
              <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                <span className={cn("size-2 rounded-[2px]", DOT[severity])} />
                {SEVERITY_LABEL[severity]}
              </p>
              <NumberFlow value={result.summary.by_severity[severity] ?? 0} className="font-mono text-xl font-semibold" />
            </div>
          ))}
        </div>

        <div>
          <div className="mb-1.5 flex justify-between font-mono text-[10px] text-muted-foreground">
            <span>km {(start / 1000).toFixed(0)}</span>
            <span>{placed.length} findings along the alignment</span>
            <span>km {((start + length) / 1000).toFixed(0)}</span>
          </div>
          <div className="relative h-10 rounded-md border bg-[repeating-linear-gradient(90deg,transparent_0,transparent_calc(10%-1px),var(--border)_calc(10%-1px),var(--border)_10%)]">
            <div className="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 bg-foreground/80" />
            {placed.map((o) => (
              <span
                key={o.id}
                title={`${chainage(o.chainage)} · ${o.title}`}
                className={cn("absolute top-1 h-8 w-[3px] rounded-full opacity-80", DOT[o.severity])}
                style={{ left: `${Math.min(99.5, Math.max(0, (((o.chainage as number) - start) / length) * 100))}%` }}
              />
            ))}
          </div>
        </div>

        <ul className="flex flex-col divide-y rounded-lg border">
          {top.map((o) => (
            <li key={o.id}>
              <Link to={`/reviews/${review.id}?o=${o.id}`} className="group flex items-start gap-3 px-3 py-2.5 hover:bg-muted/60">
                <SeverityBadge severity={o.severity} />
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-1 text-sm">{o.title}</span>
                  <span className="mt-0.5 flex items-center gap-1.5 font-mono text-[11px] text-muted-foreground">
                    <FileTextIcon className="size-3" />
                    {o.evidence[0]?.doc_name ?? o.check_id}
                    {o.evidence[0]?.page ? ` · p. ${o.evidence[0].page}` : ""}
                    {o.requirement.ref ? ` · ${o.requirement.ref}` : ""}
                  </span>
                </span>
                <ArrowRightIcon className="mt-0.5 size-4 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100" />
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
