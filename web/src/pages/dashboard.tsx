import { useEffect, useMemo } from "react"
import { Link, useSearchParams } from "react-router"
import { ArrowRightIcon, BoxIcon, ShieldCheckIcon } from "lucide-react"

import { CategoryBars, ChainageChart } from "@/components/dashboard/charts"
import { Kpi, Section, SeverityBar, Stat } from "@/components/dashboard/parts"
import { Pipeline } from "@/components/dashboard/pipeline"
import { WorkQueue } from "@/components/dashboard/work"
import { useWorkspace } from "@/components/workspace"
import { DecisionBadge } from "@/components/marks"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { buttonVariants } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty"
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
import { useTitle } from "@/hooks/use-title"
import { api, type Project, type ReviewResult, type ReviewRow } from "@/lib/api"
import {
  CATEGORY_LABEL,
  DECISIONS,
  chainage,
  count,
  crore,
  km,
  rupees,
  titleCase,
  when,
} from "@/lib/format"
import { cn } from "@/lib/utils"

function done(project: Project): ReviewRow[] {
  return project.reviews
    .filter((r) => r.status === "done")
    .sort((a, b) => a.revision - b.revision)
}

/** One review explained, block by block, for someone who has never seen Dharatal. */
export function DashboardPage() {
  useTitle("Dashboard")
  const [params] = useSearchParams()
  const wanted = params.get("review")
  const workspace = useWorkspace()
  const projects = {
    data: workspace.projects,
    error: null as string | null,
    loading: workspace.projects === null,
  }
  const setActive = workspace.setActive
  const pick = useMemo(
    () =>
      projects.data
        ? (workspace.choices.find((c) => c.review.id === wanted) ??
          workspace.active)
        : null,
    [projects.data, workspace.choices, workspace.active, wanted]
  )
  // A review named in the address becomes the one the sidebar works on.
  useEffect(() => {
    if (wanted && pick?.review.id === wanted) setActive(wanted)
  }, [wanted, pick, setActive])
  const rid = pick?.review.id ?? ""
  const review = useLoad(
    () => (rid ? api.review(rid) : Promise.resolve(null)),
    `review:${rid}`
  )

  if (projects.error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>The projects did not load</AlertTitle>
        <AlertDescription>{projects.error}</AlertDescription>
      </Alert>
    )
  }
  if (projects.loading) return <DashboardSkeleton />
  if (!pick) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyTitle>No review to explain yet</EmptyTitle>
          <EmptyDescription>
            Load the demo project or upload a DPR, and the dashboard explains
            its review here.
          </EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Link to="/projects" className={buttonVariants()}>
            Go to the project list
          </Link>
        </EmptyContent>
      </Empty>
    )
  }

  const result = review.data?.result

  return (
    <div className="flex flex-col gap-14 pb-10">
      <header className="flex flex-col gap-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex max-w-3xl min-w-0 flex-col gap-2">
            <span className="eyebrow">Dashboard · {pick.review.label}</span>
            <h1 className="text-2xl leading-tight font-semibold tracking-tight text-balance sm:text-3xl">
              {pick.project.name}
            </h1>
            <p className="text-sm/relaxed text-muted-foreground">
              Everything Dharatal found in this submission, and what each figure
              means. Every finding points to the page it came from and waits for
              the officer's decision.
            </p>
          </div>
        </div>
        <Particulars
          project={pick.project}
          review={pick.review}
          result={result}
        />
        <div className="flex flex-wrap gap-2">
          <Link to={`/reviews/${rid}`} className={buttonVariants()}>
            Open the review
            <ArrowRightIcon data-icon="inline-end" />
          </Link>
          <Link
            to={`/map?review=${rid}`}
            className={buttonVariants({ variant: "outline" })}
          >
            <BoxIcon data-icon="inline-start" />
            3D map
          </Link>
          <Link to="/proof" className={buttonVariants({ variant: "outline" })}>
            <ShieldCheckIcon data-icon="inline-start" />
            Proof
          </Link>
        </div>
      </header>

      {review.error && (
        <Alert variant="destructive">
          <AlertTitle>The review did not load</AlertTitle>
          <AlertDescription>{review.error}</AlertDescription>
        </Alert>
      )}
      {!result && !review.error && <DashboardSkeleton bare />}
      {result && (
        <Body project={pick.project} review={pick.review} result={result} />
      )}
    </div>
  )
}

function Particulars({
  project,
  review,
  result,
}: {
  project: Project
  review: ReviewRow
  result?: ReviewResult
}) {
  const p = result?.project
  const length =
    result?.alignment?.length_m ??
    (p?.end_chainage_m !== undefined && p?.start_chainage_m !== undefined
      ? p.end_chainage_m - p.start_chainage_m
      : null)
  const nh = p?.nh_number ?? project.particulars.nh_number
  const lanes = p?.lanes ?? project.particulars.lanes
  const terrain = p?.terrain ?? project.particulars.terrain
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      {nh && <Badge variant="stone">NH-{String(nh)}</Badge>}
      {length ? <Badge variant="outline">{km(length)}</Badge> : null}
      {lanes ? <Badge variant="outline">{String(lanes)}-lane</Badge> : null}
      {terrain ? (
        <Badge variant="outline">
          {titleCase(String(terrain)).replace(" rolling", " / rolling")}
        </Badge>
      ) : null}
      {p?.synthetic && <Badge variant="secondary">Synthetic data</Badge>}
      <span className="text-xs text-muted-foreground">
        Reviewed {when(review.created_at)}
      </span>
    </div>
  )
}

function Body({
  project,
  review,
  result,
}: {
  project: Project
  review: ReviewRow
  result: ReviewResult
}) {
  const s = result.summary
  const c = result.coverage
  const moved = result.observations.filter(
    (o) => o.status !== "rejected" && o.impact
  )
  const net = moved.reduce((sum, o) => sum + (o.impact?.amount ?? 0), 0)
  const exposure = s.omission_cost
  const statuses = DECISIONS.map((d) => ({
    d,
    n: result.observations.filter((o) => o.status === d).length,
  }))
  const decided = s.total - (statuses[0]?.n ?? 0)

  const checks = [...result.checks]
    .filter((k) => k.flagged > 0)
    .sort(
      (a, b) =>
        b.flagged - a.flagged ||
        a.check_id.localeCompare(b.check_id, "en", { numeric: true })
    )

  const reviews = done(project)
  const at = reviews.findIndex((r) => r.id === review.id)
  const pair =
    at > 0
      ? [reviews[at], reviews[at - 1]]
      : reviews.length > 1
        ? [reviews[1], reviews[0]]
        : null

  const later = reviews[at + 1] ?? null

  return (
    <>
      <WorkQueue
        project={project}
        review={review}
        result={result}
        later={later}
      />

      <Section
        eyebrow="01 · At a glance"
        title="What this review found"
        lead="Six figures that sum up the submission. Each card says, under the figure, what it means."
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <Kpi
            label="Observations"
            value={s.total}
            note="Points the consultant must answer, each tied to a page, a cell or a place on the map."
          >
            <SeverityBar counts={s.by_severity} />
            <span className="text-xs text-muted-foreground">
              {s.by_severity.critical ?? 0} critical ·{" "}
              {s.by_severity.major ?? 0} major · {s.by_severity.minor ?? 0}{" "}
              minor · {s.by_severity.advisory ?? 0} advisory
            </span>
          </Kpi>
          <Kpi
            label="Critical"
            value={s.by_severity.critical ?? 0}
            tone="critical"
            note="Problems that would stop sanction or cost money on site, such as a river crossed without a bridge."
          />
          <Kpi
            label="Money at stake"
            text={
              exposure
                ? exposure.low === exposure.high
                  ? crore(exposure.high)
                  : `${crore(exposure.low).replace(" crore", "")}–${crore(exposure.high).replace("₹ ", "")}`
                : "None"
            }
            tone={exposure ? "major" : "settled"}
            note={
              exposure
                ? `${count(exposure.crossings, "crossing")} without a structure, priced at the DPR's own rates if added during construction${s.estimate?.amount ? `: up to ${((exposure.high / s.estimate.amount) * 100).toFixed(1)}% of the estimate` : ""}.`
                : "Every crossing on the map has a structure in the DPR."
            }
          />
          <Kpi
            label="Estimate error"
            text={
              moved.length && Math.round(net) !== 0 ? rupees(net) : "None found"
            }
            tone={moved.length ? "critical" : "settled"}
            note={
              moved.length
                ? `${count(moved.length, "arithmetic error")} ${net > 0 ? "overstate" : "understate"}${moved.length === 1 ? "s" : ""} the cost estimate by this much, recomputed as quantity × rate.`
                : "Every amount in the estimate equals its quantity times its rate."
            }
          />
          <Kpi
            label="Checks run"
            value={c.checks_run}
            note={`Of ${c.checks_run + c.checks_skipped} checks, over ${count(c.items_examined, "item")}. ${c.checks_skipped ? `${c.checks_skipped} skipped for want of data.` : "None skipped."}`}
          />
          <Kpi
            label="Pages read"
            value={c.pdf_pages_read}
            suffix={` / ${c.pdf_pages}`}
            note={`Every PDF page and ${count(c.sheets, "spreadsheet sheet")} read${c.pdf_pages_ocr ? `, ${c.pdf_pages_ocr} of them by OCR` : ""}, in ${result.duration_s.toFixed(1)} s.`}
          />
        </div>
      </Section>

      <Section
        id="where"
        eyebrow="02 · Along the road"
        title="Where the problems are"
        lead="Observations by kilometre. A tall bar is a stretch where several things go wrong at once: the place for a site visit."
        aside={
          <Link
            to={`/map?review=${review.id}`}
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            See it in 3D
            <ArrowRightIcon data-icon="inline-end" />
          </Link>
        }
      >
        <ChainageChart result={result} />
      </Section>

      <Section
        eyebrow="03 · By kind"
        title="What kind of problems"
        lead="Dharatal runs five kinds of check. The bar shows how many observations each kind raised, coloured by severity."
      >
        <CategoryBars result={result} />
      </Section>

      <Section
        eyebrow="04 · The checks"
        title="Checks that fired"
        lead="The ten checks with the most observations. 'Examined' is how many items the check looked at; 'raised' is how many failed."
        aside={
          <Link
            to="/rules"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            Rule pack
            <ArrowRightIcon data-icon="inline-end" />
          </Link>
        }
      >
        <div className="surface overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Check</TableHead>
                <TableHead className="hidden sm:table-cell">Kind</TableHead>
                <TableHead className="text-right">Examined</TableHead>
                <TableHead className="pr-4 text-right">Raised</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {checks.slice(0, 10).map((k) => (
                <TableRow key={k.check_id}>
                  <TableCell className="min-w-44 pl-4 whitespace-normal">
                    <span className="mr-2 font-mono text-xs text-muted-foreground">
                      {k.check_id}
                    </span>
                    {k.title}
                  </TableCell>
                  <TableCell className="hidden text-muted-foreground sm:table-cell">
                    {CATEGORY_LABEL[k.category]}
                  </TableCell>
                  <TableCell className="text-right font-mono tabular-nums">
                    {k.examined.toLocaleString("en-IN")}
                  </TableCell>
                  <TableCell className="pr-4 text-right font-mono font-medium tabular-nums">
                    {k.flagged}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <p className="border-t px-4 py-3 text-xs text-muted-foreground">
            {count(checks.length, "check")} raised at least one observation;{" "}
            {result.checks.length - checks.length} found nothing wrong.
          </p>
        </div>
      </Section>

      <Section
        eyebrow="05 · Coverage"
        title="What was read"
        lead="Every file in the submission and what the engine took from it. Nothing is sampled: each page and sheet is read in full."
      >
        <div className="grid gap-3 sm:grid-cols-4">
          <Stat value={c.files.toLocaleString("en-IN")} label="files" />
          <Stat
            value={`${c.tables_understood} / ${c.tables}`}
            label="tables understood"
          />
          <Stat
            value={c.records.toLocaleString("en-IN")}
            label="records rebuilt"
          />
          <Stat
            value={c.items_examined.toLocaleString("en-IN")}
            label="items examined"
          />
        </div>
        <div className="surface overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Document</TableHead>
                <TableHead className="hidden sm:table-cell">Kind</TableHead>
                <TableHead className="text-right">Pages</TableHead>
                <TableHead className="text-right">Tables</TableHead>
                <TableHead className="pr-4 text-right">Records</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {result.documents.map((d) => (
                <TableRow key={d.id}>
                  <TableCell
                    className="max-w-64 truncate pl-4 font-medium"
                    title={d.name}
                  >
                    {d.name}
                  </TableCell>
                  <TableCell className="hidden text-muted-foreground sm:table-cell">
                    {d.kind_label}
                  </TableCell>
                  <TableCell className="text-right font-mono tabular-nums">
                    {d.pages ||
                      (d.sheets.length ? `${d.sheets.length} sh` : "–")}
                  </TableCell>
                  <TableCell className="text-right font-mono tabular-nums">
                    {d.tables || "–"}
                  </TableCell>
                  <TableCell className="pr-4 text-right font-mono tabular-nums">
                    {d.records || "–"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <div className="grid gap-14 lg:grid-cols-2 lg:gap-8">
        <Section
          eyebrow="06 · The officer"
          title="Officer decisions"
          lead="The engine proposes; the officer decides. Each observation is accepted, rejected or referred before the letter goes out."
          aside={
            <Link
              to="/board"
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              Board
              <ArrowRightIcon data-icon="inline-end" />
            </Link>
          }
        >
          <div className="surface flex flex-col gap-4 p-5">
            <div className="flex items-baseline justify-between">
              <span className="font-mono text-2xl font-semibold tabular-nums">
                {decided}
                <span className="text-base text-muted-foreground">
                  {" "}
                  / {s.total}
                </span>
              </span>
              <span className="text-xs text-muted-foreground">decided</span>
            </div>
            <div className="flex h-2 overflow-hidden rounded-full bg-muted">
              {statuses
                .slice(1)
                .map(({ d, n }) =>
                  n ? (
                    <span
                      key={d}
                      style={{ width: `${(n / Math.max(1, s.total)) * 100}%` }}
                      className={cn(
                        d === "accepted" && "bg-settled",
                        d === "rejected" && "bg-advisory",
                        d === "referred" && "bg-minor"
                      )}
                    />
                  ) : null
                )}
            </div>
            <ul className="grid grid-cols-2 gap-2">
              {statuses.map(({ d, n }) => (
                <li
                  key={d}
                  className="flex items-center justify-between rounded-lg border bg-sheet px-3 py-2"
                >
                  <DecisionBadge status={d} />
                  <span className="font-mono text-sm tabular-nums">{n}</span>
                </li>
              ))}
            </ul>
          </div>
        </Section>

        {pair ? (
          <Comparison later={pair[0]} earlier={pair[1]} />
        ) : (
          <Section
            eyebrow="07 · Resubmission"
            title="From one submission to the next"
            lead="When the consultant resubmits, Dharatal says which observations were corrected, which persist and which are new."
          >
            <div className="surface p-5 text-sm text-muted-foreground">
              This project has one reviewed submission so far.
            </div>
          </Section>
        )}
      </div>

      <Trust />

      <Section
        eyebrow="09 · Method"
        title="How Dharatal reviewed this DPR"
        lead="Five steps, the same for every submission. The figures are this review's own."
      >
        <Pipeline result={result} />
      </Section>

      {result.observations.some((o) => o.severity === "critical") && (
        <Section
          eyebrow="10 · Start here"
          title="The critical observations"
          lead="The ones to read first. Each opens in the review with its evidence page."
        >
          <ul className="surface divide-y">
            {result.observations
              .filter((o) => o.severity === "critical")
              .map((o) => (
                <li key={o.id}>
                  <Link
                    to={`/reviews/${review.id}?o=${encodeURIComponent(o.id)}`}
                    className="flex items-center gap-3 px-4 py-3 text-sm outline-none hover:bg-muted/60 focus-visible:bg-muted/60"
                  >
                    <span
                      className="size-2 shrink-0 rounded-full bg-critical"
                      aria-hidden
                    />
                    <span className="min-w-0 flex-1">{o.title}</span>
                    <span className="hidden font-mono text-xs text-muted-foreground sm:inline">
                      {o.check_id}
                      {o.chainage !== null
                        ? ` · Ch. ${chainage(o.chainage)}`
                        : ""}
                    </span>
                    <ArrowRightIcon
                      className="size-4 shrink-0 text-muted-foreground"
                      aria-hidden
                    />
                  </Link>
                </li>
              ))}
          </ul>
        </Section>
      )}
    </>
  )
}

function Comparison({
  later,
  earlier,
}: {
  later: ReviewRow
  earlier: ReviewRow
}) {
  const { data, error } = useLoad(
    () => api.compare(later.id, earlier.id),
    `compare:${later.id}:${earlier.id}`
  )
  return (
    <Section
      eyebrow="07 · Resubmission"
      title={`From R${earlier.revision} to R${later.revision}`}
      lead="What the consultant fixed between submissions. 'Persisting' means the same problem was found again in the resubmission."
      aside={
        <Link
          to={`/reviews/${later.id}?tab=changes`}
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          Changes
          <ArrowRightIcon data-icon="inline-end" />
        </Link>
      }
    >
      {error && <p className="text-sm text-destructive">{error}</p>}
      {!data && !error && <Skeleton className="h-40" />}
      {data && (
        <div className="surface grid grid-cols-2 gap-2 p-5">
          <Stat
            value={String(data.resolved.length)}
            label="corrected"
            tone="settled"
          />
          <Stat
            value={String(data.persisting.length)}
            label="persisting"
            tone="critical"
          />
          <Stat
            value={String(data.changed?.length ?? 0)}
            label="found again with new figures"
          />
          <Stat
            value={String(data.new.length)}
            label="new in the resubmission"
          />
        </div>
      )}
    </Section>
  )
}

function Trust() {
  const { data, error, reload } = useLoad(api.proof, "proof")
  useEffect(() => {
    if (data?.status !== "running" && data?.status !== "idle") return
    const t = window.setTimeout(() => void reload(), 3000)
    return () => window.clearTimeout(t)
  }, [data, reload])
  return (
    <Section
      eyebrow="08 · Benchmark"
      title="Can you trust it"
      lead="The engine writes synthetic DPRs, plants known errors in them, and reviews both the planted and the clean copies."
      aside={
        <Link
          to="/proof"
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          Proof
          <ArrowRightIcon data-icon="inline-end" />
        </Link>
      }
    >
      {error && <p className="text-sm text-destructive">{error}</p>}
      {data?.status === "done" ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Stat
            value={`${data.detected} / ${data.seeded_errors}`}
            label={`planted errors found across ${count(data.packages, "DPR")}`}
            tone="settled"
          />
          <Stat
            value={`${data.evidence_located} / ${data.seeded_errors}`}
            label="found on the right page or cell"
            tone="settled"
          />
          <Stat
            value={String(data.false_alarms_on_clean)}
            label="false alarms on the clean copies"
            tone={data.false_alarms_on_clean ? "critical" : "settled"}
          />
          <Stat
            value={
              data.review_seconds
                ? `${data.review_seconds[0].toFixed(1)}–${data.review_seconds[1].toFixed(1)} s`
                : "–"
            }
            label="to review one DPR"
          />
        </div>
      ) : (
        !error && (
          <div
            className="surface flex items-center gap-3 p-5 text-sm text-muted-foreground"
            role="status"
          >
            <Skeleton className="size-4 rounded-full" />
            Running the benchmark on the server. This takes about half a minute
            after a deploy.
          </div>
        )
      )}
    </Section>
  )
}

function DashboardSkeleton({ bare = false }: { bare?: boolean }) {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      {!bare && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-4 w-48" />
          <Skeleton className="h-10 w-full max-w-2xl" />
          <Skeleton className="h-4 w-full max-w-xl" />
        </div>
      )}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className="h-36 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-72 rounded-xl" />
    </div>
  )
}
