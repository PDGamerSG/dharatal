import { useState } from "react"
import { Link, useNavigate } from "react-router"
import { toast } from "sonner"
import { FolderOpenIcon } from "lucide-react"

import { SeverityDot } from "@/components/marks"
import { NewProjectDialog } from "@/components/project-form"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useLoad } from "@/hooks/use-load"
import { api, type Project, type ReviewRow } from "@/lib/api"
import { SEVERITIES, SEVERITY_LABEL, when } from "@/lib/format"

function latestDone(project: Project): ReviewRow | undefined {
  return [...project.reviews].reverse().find((review) => review.status === "done")
}

export function SeverityCounts({ summary }: { summary: ReviewRow["summary"] }) {
  if (!summary) return <span className="text-muted-foreground">No review yet</span>
  if (summary.total === 0) return <span className="text-settled">No observation</span>
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
      {SEVERITIES.filter((severity) => summary.by_severity[severity]).map((severity) => (
        <span key={severity} className="flex items-center gap-1.5 whitespace-nowrap">
          <SeverityDot severity={severity} />
          {summary.by_severity[severity]} {SEVERITY_LABEL[severity].toLowerCase()}
        </span>
      ))}
    </span>
  )
}

function DemoButton({ variant }: { variant?: "default" | "outline" }) {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)

  async function load() {
    setBusy(true)
    try {
      const project = await api.demo()
      const first = project.reviews[0]
      toast.success("Demo project loaded")
      navigate(first ? `/reviews/${first.id}` : `/projects/${project.id}`)
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "The demo project was not loaded")
      setBusy(false)
    }
  }

  return (
    <Button variant={variant} disabled={busy} onClick={load}>
      {busy && <Spinner data-icon="inline-start" />}
      {busy ? "Loading demo project" : "Load demo project"}
    </Button>
  )
}

export function ProjectsPage() {
  const { data, error, loading } = useLoad(api.projects, "projects")

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
        <div className="flex max-w-2xl flex-col gap-2">
          <h1 className="text-3xl leading-tight font-bold">Does the DPR agree with itself, the codes and the ground?</h1>
          <p className="text-base/relaxed text-muted-foreground">
            Dharatal reads every volume of a highway Detailed Project Report, recomputes its figures, tests its design
            values against the rule pack, and lays its alignment over the map. Each finding points to the page it came
            from.
          </p>
        </div>
        <div className="flex shrink-0 gap-2">
          <NewProjectDialog />
          <DemoButton />
        </div>
      </section>

      {error && (
        <Alert variant="destructive">
          <AlertTitle>The project list did not load</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {loading && (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-9" />
          <Skeleton className="h-9" />
          <Skeleton className="h-9" />
        </div>
      )}

      {data && data.length === 0 && (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FolderOpenIcon />
            </EmptyMedia>
            <EmptyTitle>No project yet</EmptyTitle>
            <EmptyDescription>
              The demo project is a synthetic DPR on the open-map centre line of NH-753B with 33 planted errors, and a
              resubmission that corrects ten of them.
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <DemoButton variant="outline" />
          </EmptyContent>
        </Empty>
      )}

      {data && data.length > 0 && (
        <section className="rounded-lg border bg-sheet">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Project</TableHead>
                <TableHead>Highway</TableHead>
                <TableHead>Submissions</TableHead>
                <TableHead>Latest review</TableHead>
                <TableHead>Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.map((project) => {
                const latest = latestDone(project)
                return (
                  <TableRow key={project.id}>
                    <TableCell className="max-w-md whitespace-normal">
                      <Link
                        to={`/projects/${project.id}`}
                        className="font-medium underline-offset-4 outline-none hover:underline focus-visible:underline"
                      >
                        {project.name}
                      </Link>
                    </TableCell>
                    <TableCell>{project.particulars.nh_number ? `NH-${project.particulars.nh_number}` : ""}</TableCell>
                    <TableCell>{project.reviews.length}</TableCell>
                    <TableCell className="whitespace-normal">
                      <SeverityCounts summary={latest?.summary} />
                    </TableCell>
                    <TableCell className="text-muted-foreground">{when(project.created_at)}</TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </section>
      )}
    </div>
  )
}
