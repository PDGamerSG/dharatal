import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router"
import { toast } from "sonner"
import { DownloadIcon } from "lucide-react"

import { AskPanel } from "@/components/ask-panel"
import { Changes } from "@/components/review/changes"
import { UploadReplies } from "@/components/review/replies"
import { CorridorMap } from "@/components/review/corridor-map"
import { CorridorStrip } from "@/components/review/corridor-strip"
import { useLanguages } from "@/components/review/language-panel"
import { KeyboardHelp, useTriageKeys } from "@/components/review/keyboard"
import { ObservationDetail } from "@/components/review/observation-detail"
import {
  ObservationFilters,
  ObservationList,
} from "@/components/review/observation-list"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useLoad } from "@/hooks/use-load"
import { useTitle } from "@/hooks/use-title"
import { api, type Decision } from "@/lib/api"
import {
  count,
  crore,
  km,
  nhNumber,
  rupees,
  SEVERITIES,
  SEVERITY_LABEL,
} from "@/lib/format"
import { applyFilters, sortObservations } from "@/lib/review"
import { useWorkbench } from "@/lib/store"

// The coverage tab carries the chart library; load it when the tab opens.
const Coverage = lazy(() =>
  import("@/components/review/coverage").then((m) => ({ default: m.Coverage }))
)
// The links tab carries the graph renderer.
const Links = lazy(() =>
  import("@/components/review/links").then((m) => ({ default: m.Links }))
)

const TABS = [
  "observations",
  "map",
  "coverage",
  "changes",
  "links",
  "ask",
] as const
type Tab = (typeof TABS)[number]

const DECIDED: Record<Decision, string> = {
  accepted: "Accepted",
  rejected: "Rejected",
  referred: "Referred",
  pending_review: "Decision undone",
}

export function ReviewPage() {
  const { rid = "" } = useParams()
  // A new submission starts with fresh selections and filters.
  return <Workbench key={rid} rid={rid} />
}

function Workbench({ rid }: { rid: string }) {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const tab = (TABS as readonly string[]).includes(params.get("tab") ?? "")
    ? (params.get("tab") as Tab)
    : "observations"

  const {
    data: review,
    error,
    loading,
    setData,
    reload,
  } = useLoad(() => api.review(rid), `review:${rid}`)
  const projectId = review?.project_id
  const { data: project } = useLoad(
    () => (projectId ? api.project(projectId) : Promise.resolve(null)),
    `project-of:${projectId ?? ""}`
  )
  const { data: health } = useLoad(api.health, "health")
  useTitle(
    review
      ? `R${review.revision} · ${project?.name ?? review.result?.project.name ?? "Review"}`
      : error
        ? "Review not found"
        : "Review"
  )

  // A review still running is opened from its project or a shared link: follow it until it finishes.
  const pending = review?.status === "running" || review?.status === "uploaded"
  useEffect(() => {
    if (!pending) return
    const timer = window.setInterval(async () => {
      try {
        const row = await api.status(rid)
        if (row.status === "done" || row.status === "failed") void reload()
        else
          setData((was) =>
            was ? { ...was, progress: row.progress, message: row.message } : was
          )
      } catch {
        // keep the last state; the next tick tries again
      }
    }, 1500)
    return () => window.clearInterval(timer)
  }, [pending, rid, reload, setData])

  const {
    filters,
    setFilters,
    clearFilters,
    selected,
    select,
    officer,
    language,
  } = useWorkbench()
  const { choices: languageChoices } = useLanguages()
  const languageName =
    languageChoices.find((l) => l.code === language)?.name ?? language
  const [checked, setChecked] = useState<Set<string>>(new Set())
  const [focus, setFocus] = useState<{
    lon: number
    lat: number
    at: number
  } | null>(null)
  const [other, setOther] = useState<string | null>(null)

  // The address carries the open observation (?o=), so a link to one can be shared.
  const linked = useRef(params.get("o"))
  useEffect(() => {
    clearFilters()
    select(linked.current)
  }, [clearFilters, select])
  const first = useRef(true)
  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    setParams(
      (was) => {
        const copy = new URLSearchParams(was)
        if (selected) copy.set("o", selected)
        else copy.delete("o")
        return copy
      },
      { replace: true }
    )
  }, [selected, setParams])

  const result = review?.result
  const all = useMemo(
    () => sortObservations(result?.observations ?? []),
    [result]
  )
  const shown = useMemo(() => applyFilters(all, filters), [all, filters])
  const visible = useMemo(() => new Set(shown.map((o) => o.id)), [shown])
  const current = all.find((o) => o.id === selected) ?? null

  const done = (project?.reviews ?? []).filter((r) => r.status === "done")
  const earlier = done.filter((r) => review && r.revision < review.revision)
  const compareWith = other ?? earlier.at(-1)?.id ?? null

  function setTab(next: Tab) {
    setParams(
      (was) => {
        const copy = new URLSearchParams(was)
        if (next === "observations") copy.delete("tab")
        else copy.set("tab", next)
        return copy
      },
      { replace: true }
    )
  }

  async function decide(
    ids: string[],
    status: Decision,
    remark: string
  ): Promise<boolean> {
    try {
      const answer = await api.decide(rid, {
        observation_ids: ids,
        status,
        remark,
        officer: officer.trim(),
      })
      const byId = new Map(answer.decisions.map((d) => [d.observation_id, d]))
      setData((row) => {
        if (!row?.result) return row
        return {
          ...row,
          result: {
            ...row.result,
            observations: row.result.observations.map((o) => {
              const d = byId.get(o.id)
              return d
                ? {
                    ...o,
                    status: d.status,
                    remark: d.remark,
                    officer: d.officer,
                    decided_at: d.decided_at,
                  }
                : o
            }),
          },
        }
      })
      toast.success(
        ids.length === 1
          ? DECIDED[status]
          : `${DECIDED[status]}: ${ids.length} observations`
      )
      return true
    } catch (cause) {
      toast.error(
        cause instanceof Error ? cause.message : "The decision was not saved"
      )
      return false
    }
  }

  const keys = useTriageKeys({
    active: tab === "observations" && !!result,
    shown,
    selected,
    select,
    decide,
  })

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>The review did not load</AlertTitle>
        <AlertDescription>
          {error}. <Link to="/projects">Go to the project list</Link>
        </AlertDescription>
      </Alert>
    )
  }
  if (loading || !review) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="h-40" />
        <Skeleton className="h-96" />
      </div>
    )
  }
  if (!result) {
    return (
      <Alert>
        <AlertTitle>
          {review.status === "failed"
            ? "This review failed"
            : "This review is still running"}
        </AlertTitle>
        <AlertDescription>
          {review.status === "failed"
            ? review.message
            : `${review.message || "Waiting"} (${Math.round(review.progress * 100)}%). This page opens the review when it finishes.`}{" "}
          <Link to={`/projects/${review.project_id}`}>
            Go back to the project
          </Link>
        </AlertDescription>
      </Alert>
    )
  }

  const start =
    result.alignment?.start_chainage ?? result.project.start_chainage_m ?? 0
  const end = result.alignment
    ? start + result.alignment.length_m
    : (result.project.end_chainage_m ?? start + 1000)
  const summary = result.summary
  const decided = all.filter((o) => o.status !== "pending_review").length
  // What the missing structures put at stake, from the findings that stand (the board counts the same way).
  const priced = all.filter((o) => o.status !== "rejected" && o.cost)
  const exposure = priced.length
    ? {
        crossings: priced.length,
        low: priced.reduce((sum, o) => sum + (o.cost?.low ?? 0), 0),
        high: priced.reduce((sum, o) => sum + (o.cost?.high ?? 0), 0),
      }
    : null
  // What the arithmetic errors that stand do to the estimate (over is +, under is -).
  const moved = all.filter((o) => o.status !== "rejected" && o.impact)
  const net = moved.reduce((sum, o) => sum + (o.impact?.amount ?? 0), 0)
  const revisions = done.map((r) => ({ value: r.id, label: r.label }))
  const pickedChecked = [...checked].filter((id) => visible.has(id))

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbLink render={<Link to="/projects" />}>
                Projects
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbLink
                render={<Link to={`/projects/${review.project_id}`} />}
              >
                Project
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbPage>R{review.revision}</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>

        {/* Beside the sidebar there is room for the title and its actions on one row only on wide screens. */}
        <div className="flex flex-col gap-4 2xl:flex-row 2xl:items-start 2xl:justify-between">
          <div className="flex min-w-0 flex-col gap-2">
            <h1 className="max-w-4xl text-3xl leading-tight font-semibold tracking-tight text-balance">
              {project?.name ?? result.project.name ?? "DPR review"}
            </h1>
            <div className="flex flex-wrap items-center gap-1.5">
              {result.project.nh_number && (
                <Badge variant="stone">
                  NH-{nhNumber(result.project.nh_number)}
                </Badge>
              )}
              {result.alignment && (
                <Badge variant="secondary">
                  {km(result.alignment.length_m)} on the alignment
                </Badge>
              )}
              {result.project.lanes && (
                <Badge variant="secondary">{result.project.lanes}-lane</Badge>
              )}
              {result.project.dpr_date && (
                <Badge
                  variant="outline"
                  title={`Code rules not in force on this date are not applied. Date from ${result.project.dpr_date_from ?? "the project"}.`}
                >
                  Rules in force on {result.project.dpr_date}
                </Badge>
              )}
              {result.project.synthetic && (
                <Badge variant="outline">Synthetic data</Badge>
              )}
            </div>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {revisions.length > 1 && (
              <Select
                items={revisions}
                value={review.id}
                onValueChange={(value) => navigate(`/reviews/${value}`)}
              >
                <SelectTrigger aria-label="Submission" className="max-w-72">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent align="end">
                  <SelectGroup>
                    {revisions.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            )}
            <UploadReplies reviewId={rid} onDone={() => void reload()} />
            <DropdownMenu>
              <DropdownMenuTrigger render={<Button variant="outline" />}>
                <DownloadIcon data-icon="inline-start" />
                Export
              </DropdownMenuTrigger>
              <DropdownMenuContent
                align="end"
                className="w-80 max-w-[calc(100vw-2rem)]"
              >
                <DropdownMenuGroup>
                  <DropdownMenuItem
                    render={
                      <a href={api.exportUrl(rid, "register.xlsx")} download />
                    }
                  >
                    Observation register (Excel)
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    render={
                      <a href={api.exportUrl(rid, "letter.docx")} download />
                    }
                  >
                    Letter to the consultant (Word)
                  </DropdownMenuItem>
                  {health?.languages && language !== "en-IN" && (
                    <DropdownMenuItem
                      render={
                        <a
                          href={api.exportUrl(rid, "letter.docx", language)}
                          download
                        />
                      }
                    >
                      Bilingual letter (English and {languageName})
                    </DropdownMenuItem>
                  )}
                  <DropdownMenuItem
                    render={<a href={api.issueUrl(rid, officer)} download />}
                    title="A numbered letter with addressee, subject and signature block; its issue is entered in the hash-chained log"
                  >
                    Issue the letter (numbered, entered in the log)
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    render={
                      <a href={api.exportUrl(rid, "note.docx")} download />
                    }
                  >
                    Note for approval (Word)
                  </DropdownMenuItem>
                  {health?.languages && language !== "en-IN" && (
                    <DropdownMenuItem
                      render={
                        <a
                          href={api.exportUrl(rid, "note.docx", language)}
                          download
                        />
                      }
                    >
                      Note for approval (English and {languageName})
                    </DropdownMenuItem>
                  )}
                  {result.observations.some(
                    (o) =>
                      o.category === "ground" &&
                      o.status !== "rejected" &&
                      o.evidence.some(
                        (e) => e.kind === "ground" && e.lat != null
                      )
                  ) && (
                    <DropdownMenuItem
                      render={
                        <a
                          href={api.exportUrl(
                            rid,
                            "site-visit.docx",
                            health?.languages ? language : undefined
                          )}
                          download
                        />
                      }
                    >
                      Site verification sheet
                      {health?.languages && language !== "en-IN"
                        ? ` (English and ${languageName})`
                        : ""}
                    </DropdownMenuItem>
                  )}
                  {result.alignment && (
                    <DropdownMenuItem
                      render={
                        <a href={api.exportUrl(rid, "findings.kml")} download />
                      }
                    >
                      Observations on the map (KML, for Google Earth)
                    </DropdownMenuItem>
                  )}
                  <DropdownMenuItem
                    render={
                      <a href={api.exportUrl(rid, "result.json")} download />
                    }
                  >
                    Full result (JSON)
                  </DropdownMenuItem>
                </DropdownMenuGroup>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>

        <p className="max-w-4xl text-sm/relaxed text-muted-foreground">
          <span className="text-foreground">
            {summary.total === 0
              ? "No observation. "
              : `${count(summary.total, "observation")}: ${SEVERITIES.filter(
                  (s) => summary.by_severity[s]
                )
                  .map(
                    (s) =>
                      `${summary.by_severity[s]} ${SEVERITY_LABEL[s].toLowerCase()}`
                  )
                  .join(", ")}. `}
          </span>
          {count(result.coverage.checks_run, "check")} examined{" "}
          {result.coverage.items_examined.toLocaleString("en-IN")} items in{" "}
          {count(result.coverage.files, "file")} in{" "}
          {result.duration_s.toFixed(1)} s.
          {summary.total > 0 &&
            ` Officer decisions recorded: ${decided} of ${summary.total}.`}
          {exposure && (
            <span className="text-foreground">
              {" "}
              {count(exposure.crossings, "crossing")} without a structure would
              cost{" "}
              {exposure.low === exposure.high
                ? crore(exposure.high)
                : `${crore(exposure.low)} to ${crore(exposure.high)}`}{" "}
              at the DPR's own rates if added during construction
              {summary.estimate?.amount
                ? `, up to ${((exposure.high / summary.estimate.amount) * 100).toFixed(1)}% of the estimate of ${crore(summary.estimate.amount)}`
                : ""}
              .
            </span>
          )}
          {moved.length > 0 && Math.round(net) !== 0 && (
            <span className="text-foreground" data-testid="estimate-error">
              {" "}
              {count(moved.length, "arithmetic error")}{" "}
              {net > 0 ? "overstate" : "understate"}
              {moved.length === 1 ? "s" : ""} the estimate by {rupees(net)}.
            </span>
          )}
        </p>
      </div>

      <CorridorStrip
        start={start}
        end={end}
        crossings={result.crossings}
        entities={result.entities}
        observations={all}
        visible={visible}
        selected={selected}
        window={filters.window}
        onWindow={(window) => {
          setFilters({ window })
          if (window) setTab("observations")
        }}
        onSelect={(id) => {
          select(id)
          setTab("observations")
        }}
      />

      <Tabs
        value={tab}
        onValueChange={(value) => setTab(value as Tab)}
        className="gap-4"
      >
        <TabsList className="max-w-full [scrollbar-width:none] justify-start overflow-x-auto">
          <TabsTrigger value="observations">Observations</TabsTrigger>
          <TabsTrigger value="map">Corridor map</TabsTrigger>
          <TabsTrigger value="coverage">Coverage</TabsTrigger>
          <TabsTrigger value="changes">Changes</TabsTrigger>
          {health?.graph && <TabsTrigger value="links">Links</TabsTrigger>}
          {health?.graph && <TabsTrigger value="ask">Ask</TabsTrigger>}
        </TabsList>

        <TabsContent value="observations">
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(320px,440px)_minmax(0,1fr)]">
            <div className="flex flex-col gap-3">
              <div className="flex items-start gap-2">
                <div className="min-w-0 flex-1">
                  <ObservationFilters all={all} />
                </div>
                <KeyboardHelp open={keys.help} onOpenChange={keys.setHelp} />
              </div>
              {pickedChecked.length > 0 && (
                <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-accent px-2.5 py-2 text-sm">
                  <span className="mr-auto">
                    {pickedChecked.length} selected
                  </span>
                  <Button
                    size="sm"
                    onClick={async () => {
                      if (await decide(pickedChecked, "accepted", ""))
                        setChecked(new Set())
                    }}
                  >
                    Accept selected
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={async () => {
                      if (await decide(pickedChecked, "referred", ""))
                        setChecked(new Set())
                    }}
                  >
                    Refer selected
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => setChecked(new Set())}
                  >
                    Clear
                  </Button>
                </div>
              )}
              <ObservationList
                all={all}
                shown={shown}
                checked={checked}
                onChecked={setChecked}
              />
            </div>
            <ObservationDetail
              reviewId={rid}
              observation={current}
              documents={result.documents}
              languageModel={health?.language_model ?? false}
              languages={health?.languages ?? false}
              onDecide={decide}
              onShowOnMap={(lon, lat) => {
                setFocus({ lon, lat, at: Date.now() })
                setTab("map")
              }}
            />
          </div>
        </TabsContent>

        <TabsContent value="map">
          <CorridorMap result={result} focus={focus} />
        </TabsContent>

        <TabsContent value="coverage">
          <Suspense fallback={<Skeleton className="h-96" />}>
            <Coverage result={result} />
          </Suspense>
        </TabsContent>

        <TabsContent value="changes">
          <Changes
            review={review}
            earlier={earlier}
            other={compareWith}
            onOther={setOther}
          />
        </TabsContent>

        {health?.graph && (
          <TabsContent value="links">
            <Suspense fallback={<Skeleton className="h-[520px]" />}>
              <Links
                reviewId={rid}
                onOpenObservation={(id) => {
                  select(id)
                  setTab("observations")
                }}
              />
            </Suspense>
          </TabsContent>
        )}

        {health?.graph && (
          <TabsContent value="ask">
            <AskPanel reviewId={rid} />
          </TabsContent>
        )}
      </Tabs>
    </div>
  )
}
