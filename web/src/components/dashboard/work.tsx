import { useState } from "react"
import { Link } from "react-router"
import { ArrowRightIcon, CheckIcon, ClockIcon, FileSignatureIcon, InboxIcon } from "lucide-react"

import { SeverityBadge, SeverityDot } from "@/components/marks"
import { Badge } from "@/components/ui/badge"
import { buttonVariants } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Progress } from "@/components/ui/progress"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { useLoad } from "@/hooks/use-load"
import { api, type Project, type ReviewResult, type ReviewRow, type Severity } from "@/lib/api"
import { chainage, count, day, SEVERITIES, SEVERITY_LABEL } from "@/lib/format"
import { useWorkbench } from "@/lib/store"
import { cn } from "@/lib/utils"

const RANK: Record<Severity, number> = { critical: 0, major: 1, minor: 2, advisory: 3 }
const TARGETS = [7, 15, 30]

function daysSince(iso: string): number {
  return Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000))
}

interface Stage {
  label: string
  who: string
  state: "done" | "now" | "next"
  note: string
}

/** Where the submission stands in the DPR cycle: consultant submits, the PIU reviews, the letter goes out, the consultant complies. */
function Stages({ stages }: { stages: Stage[] }) {
  return (
    <ol className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-4">
      {stages.map((stage, i) => (
        <li key={stage.label} className={cn("flex flex-col gap-1.5 bg-card p-4", stage.state === "now" && "bg-accent/60")}>
          <span className="flex items-center gap-2">
            <span
              className={cn(
                "flex size-5 items-center justify-center rounded-full border font-mono text-[10px]",
                stage.state === "done" && "border-settled bg-settled text-primary-foreground",
                stage.state === "now" && "border-primary text-primary",
              )}
            >
              {stage.state === "done" ? <CheckIcon className="size-3" /> : i + 1}
            </span>
            <span className="text-sm font-medium">{stage.label}</span>
            {stage.state === "now" && <Badge className="ml-auto">Now</Badge>}
          </span>
          <span className="eyebrow">{stage.who}</span>
          <span className="text-xs/relaxed text-muted-foreground">{stage.note}</span>
        </li>
      ))}
    </ol>
  )
}

/** The officer's part of the dashboard: what waits for a decision, how long it has waited, and whether the letter can go. */
export function WorkQueue({ project, review, result, later }: { project: Project; review: ReviewRow; result: ReviewResult; later: ReviewRow | null }) {
  const { officer, setOfficer } = useWorkbench()
  const [target, setTarget] = useState(15)
  const log = useLoad(() => api.project(project.id), `log:${project.id}`)

  const obs = result.observations
  const pending = obs.filter((o) => o.status === "pending_review").sort((a, b) => RANK[a.severity] - RANK[b.severity] || b.confidence - a.confidence)
  const decided = obs.length - pending.length
  const by = (status: string) => obs.filter((o) => o.status === status).length
  const issued = (log.data?.decision_log ?? []).filter((e) => e.status === "issued" && e.observation_id === `letter R${review.revision}`)
  const lastIssue = issued.at(-1)
  const letterNumber = lastIssue?.remark.match(/^Letter (\S+),/)?.[1]

  const age = daysSince(review.created_at)
  const left = target - age
  const clock = left < 0 ? "critical" : left <= Math.ceil(target * 0.3) ? "major" : "settled"

  const stages: Stage[] = [
    { label: "Submitted", who: "Consultant", state: "done", note: `${review.label.split(":")[0]} received ${day(review.created_at)}.` },
    {
      label: "Review",
      who: "PIU · you",
      state: pending.length ? "now" : "done",
      note: pending.length ? `${count(pending.length, "finding")} still to decide.` : `All ${obs.length} findings decided.`,
    },
    {
      label: "Letter",
      who: "PIU to consultant",
      state: lastIssue ? "done" : pending.length ? "next" : "now",
      note: lastIssue ? `Letter ${letterNumber ?? ""} issued ${day(lastIssue.decided_at)}.` : "Issued once every finding is decided.",
    },
    {
      label: "Compliance",
      who: "Consultant · then RO",
      state: later ? "done" : lastIssue ? "now" : "next",
      note: later ? `${later.label.split(":")[0]} received with replies.` : "The consultant replies and resubmits; the RO approves.",
    },
  ]

  const next = pending[0]
  const canIssue = pending.length === 0 && officer.trim().length > 0

  return (
    <section aria-labelledby="work-title" className="flex flex-col gap-5">
      <div className="flex flex-col gap-1.5">
        <span className="eyebrow">Your work</span>
        <h2 id="work-title" className="text-xl font-semibold tracking-tight">
          {pending.length ? `${count(pending.length, "finding")} waiting for your decision` : "Every finding is decided"}
        </h2>
        <p className="text-sm/relaxed text-muted-foreground">
          Decide the most severe first. When nothing is left, issue the letter: it is numbered and entered in the decision log.
        </p>
      </div>

      <Stages stages={stages} />

      <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-[1.4fr_1fr_1fr]">
        {/* Inbox */}
        <div className="surface flex min-w-0 flex-col gap-4 p-5 md:col-span-2 2xl:col-span-1">
          <div className="flex items-center gap-2">
            <InboxIcon className="size-4 text-primary" />
            <span className="font-medium">Needs your decision</span>
            <span className="ml-auto font-mono text-xs text-muted-foreground">
              {decided} / {obs.length} decided
            </span>
          </div>
          <Progress value={obs.length ? (decided / obs.length) * 100 : 100} />
          <div className="flex flex-wrap gap-2">
            {SEVERITIES.map((s) => {
              const n = pending.filter((o) => o.severity === s).length
              return (
                <span key={s} className={cn("flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs", !n && "opacity-50")}>
                  <SeverityDot severity={s} />
                  <span className="font-mono font-medium">{n}</span> {SEVERITY_LABEL[s].toLowerCase()}
                </span>
              )
            })}
          </div>
          {pending.length > 0 && (
            <ul className="flex flex-col divide-y rounded-lg border">
              {pending.slice(0, 4).map((o) => (
                <li key={o.id}>
                  <Link to={`/reviews/${review.id}?o=${o.id}`} className="flex items-center gap-3 px-3 py-2 text-sm hover:bg-muted/60">
                    <SeverityBadge severity={o.severity} />
                    <span className="line-clamp-2 min-w-0 flex-1 sm:line-clamp-1">{o.title}</span>
                    <span className="shrink-0 font-mono text-[11px] text-muted-foreground">{o.chainage !== null ? chainage(o.chainage) : o.check_id}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-auto flex flex-wrap gap-2">
            {next ? (
              <Link to={`/reviews/${review.id}?o=${next.id}`} className={buttonVariants()}>
                Review next
                <ArrowRightIcon data-icon="inline-end" />
              </Link>
            ) : null}
            <Link to="/board" className={buttonVariants({ variant: "outline" })}>
              Open the board
            </Link>
          </div>
        </div>

        {/* Clock */}
        <div className="surface flex min-w-0 flex-col gap-4 p-5">
          <div className="flex items-center gap-2">
            <ClockIcon className="size-4 text-primary" />
            <span className="font-medium">Review clock</span>
          </div>
          <div>
            <span className={cn("font-mono text-3xl font-semibold whitespace-nowrap", { critical: "text-critical", major: "text-major", settled: "text-settled" }[clock])}>{left < 0 ? `${-left} d over` : `${left} d left`}</span>
            <p className="mt-1 text-xs text-muted-foreground">
              Day {age} since the submission arrived, against a target of {target} days.
            </p>
          </div>
          <Progress value={Math.min(100, (age / target) * 100)} />
          <div className="flex flex-col gap-1.5">
            <span className="text-xs text-muted-foreground">Your target for a review</span>
            <ToggleGroup value={[String(target)]} onValueChange={(v) => v[0] && setTarget(Number(v[0]))} variant="outline" size="sm">
              {TARGETS.map((t) => (
                <ToggleGroupItem key={t} value={String(t)}>
                  {t} days
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
          </div>
          <p className="mt-auto text-xs/relaxed text-muted-foreground">MoRTH sets no single period for DPR comments; set the one your office works to.</p>
        </div>

        {/* Letter */}
        <div className="surface flex min-w-0 flex-col gap-4 p-5">
          <div className="flex items-center gap-2">
            <FileSignatureIcon className="size-4 text-primary" />
            <span className="font-medium">Observation letter</span>
          </div>
          <dl className="grid grid-cols-2 gap-2 text-sm">
            {[
              ["Accepted", by("accepted")],
              ["Referred", by("referred")],
              ["Rejected", by("rejected")],
              ["Pending", pending.length],
            ].map(([label, n]) => (
              <div key={label} className="rounded-lg border px-3 py-2">
                <dt className="text-xs text-muted-foreground">{label}</dt>
                <dd className="font-mono text-lg font-semibold">{n}</dd>
              </div>
            ))}
          </dl>
          {lastIssue ? (
            <p className="text-sm">
              Letter <span className="font-mono">{letterNumber}</span> issued {day(lastIssue.decided_at)} by {lastIssue.officer || "the officer"}.
            </p>
          ) : (
            <label className="flex flex-col gap-1.5 text-xs text-muted-foreground">
              Signed by
              <Input value={officer} onChange={(e) => setOfficer(e.target.value)} placeholder="Name and designation" />
            </label>
          )}
          <div className="mt-auto flex flex-col gap-1.5">
            {canIssue ? (
              <a href={api.issueUrl(review.id, officer.trim())} onClick={() => setTimeout(() => void log.reload(), 2500)} className={buttonVariants()}>
                {lastIssue ? "Issue again" : "Issue the letter"}
              </a>
            ) : (
              <span className={cn(buttonVariants({ variant: "outline" }), "pointer-events-none opacity-60")}>Issue the letter</span>
            )}
            {!canIssue && (
              <span className="text-xs text-muted-foreground">
                {pending.length ? `Decide the ${count(pending.length, "finding")} left first.` : "Enter your name to sign it."}
              </span>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
