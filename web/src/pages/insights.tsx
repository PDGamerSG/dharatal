import { useState } from "react"
import { Link } from "react-router"
import { toast } from "sonner"
import { RefreshCwIcon, WaypointsIcon } from "lucide-react"

import { AskPanel } from "@/components/ask-panel"
import { DecisionBadge, SeverityDot } from "@/components/marks"
import { OfficerFeedback } from "@/components/officer-feedback"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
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
import { api } from "@/lib/api"
import { CATEGORY_LABEL, chainage, count, crore, when } from "@/lib/format"

function Section({
  title,
  lead,
  children,
}: {
  title: string
  lead: string
  children: React.ReactNode
}) {
  return (
    <section className="flex flex-col gap-2">
      <div className="flex flex-col gap-0.5">
        <h2 className="text-base font-semibold">{title}</h2>
        <p className="max-w-[80ch] text-sm text-muted-foreground">{lead}</p>
      </div>
      {children}
    </section>
  )
}

function plural(n: number, word: string): string {
  return `${n.toLocaleString("en-IN")} ${word}${n === 1 ? "" : "s"}`
}

function None({ children }: { children: React.ReactNode }) {
  return (
    <p className="rounded-lg border bg-sheet px-3 py-2 text-sm text-muted-foreground">
      {children}
    </p>
  )
}

export function InsightsPage() {
  useTitle("Insights")
  const status = useLoad(api.graphStatus, "graph-status")
  const graphOn = status.data?.connected ?? false
  const insights = useLoad(
    () => (graphOn ? api.insights() : Promise.resolve(null)),
    `insights:${graphOn}`
  )
  const [syncing, setSyncing] = useState(false)

  async function rebuild() {
    setSyncing(true)
    try {
      const out = await api.graphSync()
      toast.success(`Graph rebuilt from ${count(out.reviews, "review")}`)
      await Promise.all([status.reload(), insights.reload()])
    } catch (cause) {
      toast.error(
        cause instanceof Error ? cause.message : "The graph was not rebuilt"
      )
    } finally {
      setSyncing(false)
    }
  }

  const s = status.data
  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1.5">
          <p className="eyebrow">Review graph</p>
          <h1 className="text-3xl font-semibold tracking-tight">
            Insights across reviews
          </h1>
          <p className="max-w-[80ch] text-sm/relaxed text-muted-foreground">
            One review says what is wrong with one DPR. The review graph in
            Neo4j links every finding to the documents, checks, clauses,
            structures and consultants behind it, so patterns across submissions
            and projects show here.
          </p>
        </div>
        {s?.enabled && (
          <Button variant="outline" disabled={syncing} onClick={rebuild}>
            {syncing ? (
              <Spinner data-icon="inline-start" />
            ) : (
              <RefreshCwIcon data-icon="inline-start" />
            )}
            Rebuild the graph
          </Button>
        )}
      </header>

      <Section
        title="Officer agreement by check"
        lead="From the decision log of every project: the share of decided findings that officers accepted. It shows which checks to trust and which to tune."
      >
        <OfficerFeedback />
      </Section>

      {status.loading && <Skeleton className="h-24" />}
      {s && !s.enabled && (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <WaypointsIcon />
            </EmptyMedia>
            <EmptyTitle>The review graph is off</EmptyTitle>
            <EmptyDescription>
              Set NEO4J_URI, NEO4J_USERNAME and NEO4J_PASSWORD on the server to
              turn it on. Reviews work without it.
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      )}
      {s?.enabled && !s.connected && (
        <Alert variant="destructive">
          <AlertTitle>The review graph does not answer</AlertTitle>
          <AlertDescription>
            {s.error ?? "Check the Neo4j server."}
          </AlertDescription>
        </Alert>
      )}
      {s?.connected && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Badge variant="settled">Neo4j connected</Badge>
          <span className="text-muted-foreground">
            {plural(s.projects ?? 0, "project")},{" "}
            {plural(s.reviews ?? 0, "review")},{" "}
            {plural(s.findings ?? 0, "finding")},{" "}
            {plural(s.structures ?? 0, "structure")}
            {s.last_sync ? `. Last update ${when(s.last_sync)}` : ""}.
          </span>
          {s.last_error && (
            <Badge variant="major">Last update failed: {s.last_error}</Badge>
          )}
        </div>
      )}

      {graphOn && (
        <Section
          title="Ask across all projects"
          lead="A question goes to the review graph as a read-only query. The rows are the answer."
        >
          <AskPanel />
        </Section>
      )}

      {graphOn && insights.error && (
        <Alert variant="destructive">
          <AlertTitle>Insights did not load</AlertTitle>
          <AlertDescription>{insights.error}</AlertDescription>
        </Alert>
      )}
      {graphOn && !insights.data && !insights.error && (
        <Skeleton className="h-96" />
      )}
      {insights.data && (
        <div className="grid items-start gap-8 xl:grid-cols-2 [&>*]:min-w-0">
          <Section
            title="Carried over without correction"
            lead="Findings raised in the latest submission of a project and in an earlier one: the consultant resubmitted without correcting them."
          >
            {insights.data.carried_over.length === 0 ? (
              <None>
                No finding is carried over. Upload a resubmission to compare.
              </None>
            ) : (
              <ul
                className="divide-y rounded-lg border bg-sheet"
                data-testid="carried-over"
              >
                {insights.data.carried_over.map((c) => (
                  <li
                    key={`${c.project_id}:${c.observation_id}`}
                    className="flex items-start gap-2 px-2.5 py-2 text-sm/snug"
                  >
                    <SeverityDot severity={c.severity} className="mt-1.5" />
                    <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <span>{c.title}</span>
                      <span className="text-xs text-muted-foreground">
                        <Link
                          to={`/projects/${c.project_id}`}
                          className="underline underline-offset-2"
                        >
                          {c.project}
                        </Link>
                        {`, ${c.check_id}`}
                        {c.chainage != null
                          ? `, Ch. ${chainage(c.chainage)}`
                          : ""}
                        {`, in ${c.revisions} submissions`}
                      </span>
                    </span>
                    <DecisionBadge status={c.status} />
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <div className="flex flex-col gap-8">
            <Section
              title="Checks that fail most often"
              lead="Ranked by the number of projects, then the number of findings."
            >
              {insights.data.recurring_checks.length === 0 ? (
                <None>No findings yet.</None>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Check</TableHead>
                      <TableHead>Example</TableHead>
                      <TableHead className="text-right">Projects</TableHead>
                      <TableHead className="text-right">Findings</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {insights.data.recurring_checks.map((r) => (
                      <TableRow key={r.check_id}>
                        <TableCell>
                          <span className="font-medium">{r.check_id}</span>
                          <span className="block text-xs text-muted-foreground">
                            {CATEGORY_LABEL[r.category] ?? r.category}
                          </span>
                        </TableCell>
                        <TableCell
                          className="max-w-80 truncate"
                          title={r.example}
                        >
                          {r.example}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {r.projects}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {r.findings}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </Section>

            <Section
              title="Consultant scorecard"
              lead="Indicators from the reviews here, not a rating: read them with the findings. The omission share compares the cost of structures the latest submissions omit, at their own rates, with their own estimates."
            >
              {!insights.data.scorecard?.length ? (
                <None>
                  No project names its consultant. Add the consultant when you
                  create a project.
                </None>
              ) : (
                <Table data-testid="scorecard">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Consultant</TableHead>
                      <TableHead className="text-right">Submissions</TableHead>
                      <TableHead className="text-right">
                        Findings each
                      </TableHead>
                      <TableHead className="text-right">Critical</TableHead>
                      <TableHead className="text-right">Carried over</TableHead>
                      <TableHead className="text-right">
                        Claims not borne out
                      </TableHead>
                      <TableHead className="text-right">
                        Omissions / estimate
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {insights.data.scorecard.map((c) => (
                      <TableRow key={c.consultant}>
                        <TableCell className="min-w-44 font-medium whitespace-normal">
                          {c.consultant}
                          <span className="block text-xs text-muted-foreground">
                            {c.projects} project{c.projects === 1 ? "" : "s"}
                          </span>
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {c.submissions}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {c.findings_per_submission}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {c.critical}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {c.carried}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {c.not_borne_out}
                        </TableCell>
                        <TableCell
                          className="text-right tabular-nums"
                          title={
                            c.omission_high
                              ? `Up to ${crore(c.omission_high)} of ${crore(c.estimate)}`
                              : undefined
                          }
                        >
                          {c.omission_share === null
                            ? "–"
                            : `${(c.omission_share * 100).toFixed(1)}%`}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </Section>

            <Section
              title="Consultants"
              lead="Findings on the DPRs each consultant prepared. Repeated checks failed on more than one of their projects."
            >
              {insights.data.consultants.length === 0 ? (
                <None>
                  No project names its consultant. Add the consultant when you
                  create a project.
                </None>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Consultant</TableHead>
                      <TableHead className="text-right">Projects</TableHead>
                      <TableHead className="text-right">Findings</TableHead>
                      <TableHead>Repeated checks</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {insights.data.consultants.map((c) => (
                      <TableRow key={c.consultant}>
                        <TableCell className="font-medium">
                          {c.consultant}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {c.projects}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {c.findings}
                        </TableCell>
                        <TableCell className="text-xs">
                          {c.repeated.length ? c.repeated.join(", ") : "None"}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </Section>

            <Section
              title="Clauses relied upon"
              lead="The code clauses behind the most findings. A clause marked to verify needs a licensed copy of the code."
            >
              {insights.data.clauses.length === 0 ? (
                <None>No code finding yet.</None>
              ) : (
                <ul className="divide-y rounded-lg border bg-sheet">
                  {insights.data.clauses.map((c) => (
                    <li
                      key={c.clause}
                      className="flex items-baseline justify-between gap-3 px-2.5 py-2 text-sm"
                    >
                      <span className="min-w-0">
                        {c.clause}
                        {c.status === "to_verify" && (
                          <Badge variant="major" className="ml-2">
                            to verify
                          </Badge>
                        )}
                      </span>
                      <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
                        {count(c.findings, "finding")},{" "}
                        {count(c.projects, "project")}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
          </div>
        </div>
      )}
    </div>
  )
}
