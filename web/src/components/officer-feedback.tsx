import { ChevronRightIcon } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useLoad } from "@/hooks/use-load"
import { api, type CheckFeedback } from "@/lib/api"
import { CATEGORY_LABEL, when } from "@/lib/format"

export function percent(value: number | null): string {
  return value === null ? "–" : `${Math.round(value * 100)}%`
}

/** One line for a rule or check: how officers decided its findings. */
export function AgreementNote({ feedback }: { feedback?: CheckFeedback }) {
  if (!feedback)
    return (
      <span className="text-xs text-muted-foreground">
        No officer decision yet
      </span>
    )
  return (
    <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
      Officers: {feedback.accepted} accepted, {feedback.rejected} rejected,{" "}
      {feedback.referred} referred
      {feedback.needs_attention && (
        <Badge variant="major">Needs attention</Badge>
      )}
    </span>
  )
}

/** Officer agreement per check, from the decision log of every project. */
export function OfficerFeedback() {
  const { data, error } = useLoad(api.feedback, "feedback")
  if (error) return <p className="text-sm text-muted-foreground">{error}</p>
  if (!data) return <Skeleton className="h-40" />
  if (data.checks.length === 0) {
    return (
      <p className="rounded-lg border bg-sheet px-3 py-2 text-sm text-muted-foreground">
        No officer has decided a finding yet. Agreement per check appears here
        as decisions are recorded.
      </p>
    )
  }
  return (
    <div className="flex flex-col gap-3" data-testid="officer-feedback">
      <p className="text-sm">
        Officers accepted <span className="font-semibold">{data.accepted}</span>{" "}
        and rejected <span className="font-semibold">{data.rejected}</span>{" "}
        findings ({data.referred} referred): agreement{" "}
        <span className="font-semibold">{percent(data.precision)}</span>.
      </p>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Check</TableHead>
            <TableHead className="text-right">Accepted</TableHead>
            <TableHead className="text-right">Rejected</TableHead>
            <TableHead className="text-right">Agreement</TableHead>
            <TableHead>Why officers rejected it</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.checks.map((c) => (
            <TableRow key={c.check_id}>
              <TableCell className="align-top">
                <span className="font-medium">{c.check_id}</span>
                <span className="block text-xs text-muted-foreground">
                  {CATEGORY_LABEL[c.category] ?? c.category}
                </span>
                {c.needs_attention && (
                  <Badge variant="major" className="mt-1">
                    Needs attention
                  </Badge>
                )}
              </TableCell>
              <TableCell className="text-right align-top tabular-nums">
                {c.accepted}
              </TableCell>
              <TableCell className="text-right align-top tabular-nums">
                {c.rejected}
              </TableCell>
              <TableCell className="text-right align-top tabular-nums">
                {percent(c.precision)}
              </TableCell>
              <TableCell className="max-w-md align-top whitespace-normal">
                {c.recent_rejections.length === 0 ? (
                  <span className="text-xs text-muted-foreground">None</span>
                ) : (
                  <details className="group text-sm">
                    <summary className="flex cursor-pointer list-none items-start gap-1">
                      <ChevronRightIcon className="mt-0.5 size-3.5 shrink-0 transition-transform group-open:rotate-90" />
                      <span>“{c.recent_rejections[0].remark}”</span>
                    </summary>
                    <ul className="mt-1.5 flex flex-col gap-1.5 pl-4">
                      {c.recent_rejections.map((r, i) => (
                        <li key={i} className="text-xs text-muted-foreground">
                          <span className="text-foreground">“{r.remark}”</span>{" "}
                          on {r.title} ({r.project}, {r.officer},{" "}
                          {when(r.decided_at)})
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="text-xs text-muted-foreground">
        A check with three or more decisions and agreement under half needs
        attention: read the remarks, then adjust its rule, tolerance or header
        vocabulary.
      </p>
    </div>
  )
}
