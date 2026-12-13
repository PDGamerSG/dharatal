import { useEffect } from "react"
import { Link, useNavigate, useParams } from "react-router"
import { toast } from "sonner"
import { ShieldAlertIcon, ShieldCheckIcon, Trash2Icon } from "lucide-react"

import { DecisionBadge } from "@/components/marks"
import { UploadDialog } from "@/components/project-form"
import { SeverityCounts } from "@/pages/projects"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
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
import { Progress } from "@/components/ui/progress"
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
import { api, type ReviewRow } from "@/lib/api"
import { chainage, day, nhNumber, titleCase, when } from "@/lib/format"

function ReviewState({ review }: { review: ReviewRow }) {
  if (review.status === "done")
    return <SeverityCounts summary={review.summary} />
  if (review.status === "failed") {
    return (
      <span className="text-destructive">Review failed: {review.message}</span>
    )
  }
  return (
    <Progress
      value={Math.round(review.progress * 100)}
      className="max-w-56"
      aria-label="Review progress"
    >
      <span className="text-xs text-muted-foreground">
        {review.message || "Waiting"}
      </span>
    </Progress>
  )
}

/** One project particular as an engineer writes it: "NH-753B", "4-lane", "Start chainage 12+500". */
function particular(key: string, value: unknown): string {
  const text = String(value)
  switch (key) {
    case "nh_number":
      return `NH-${nhNumber(text)}`
    case "lanes":
      return `${text}-lane`
    case "terrain":
      return `Terrain: ${titleCase(text)}`
    case "consultant":
      return `Consultant: ${text}`
    case "start_chainage_km":
      return `Start chainage ${chainage(Number(value) * 1000)}`
    case "length_km":
      return `Length ${Number(value).toLocaleString("en-IN")} km`
    case "alignment_reversed":
      return "Alignment drawn end to start"
    case "dpr_date":
      return `DPR date: ${day(text)}`
    default:
      return `${titleCase(key)}: ${text}`
  }
}

export function ProjectPage() {
  const { pid = "" } = useParams()
  const navigate = useNavigate()
  const {
    data: project,
    error,
    loading,
    reload,
  } = useLoad(() => api.project(pid), `project:${pid}`)
  useTitle(project?.name ?? (error ? "Project not found" : "Project"))

  const running = project?.reviews.some(
    (review) => review.status === "running" || review.status === "uploaded"
  )
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => void reload(), 1200)
    return () => window.clearInterval(timer)
  }, [running, reload])

  async function remove() {
    try {
      await api.deleteProject(pid)
      toast.success("Project deleted")
      // Replace the address: going back must not land on the deleted project.
      navigate("/projects", { replace: true })
    } catch (cause) {
      toast.error(
        cause instanceof Error ? cause.message : "The project was not deleted"
      )
    }
  }

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>The project did not load</AlertTitle>
        <AlertDescription>
          {error}. <Link to="/projects">Go to the project list</Link>
        </AlertDescription>
      </Alert>
    )
  }
  if (loading || !project) {
    return (
      <div className="flex flex-col gap-3">
        <Skeleton className="h-8 w-1/2" />
        <Skeleton className="h-40" />
      </div>
    )
  }

  const done = project.reviews.filter((review) => review.status === "done")
  const particulars = Object.entries(project.particulars)

  return (
    <div className="flex flex-col gap-8">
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
              <BreadcrumbPage>Project</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
        <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
          <div className="flex flex-col gap-2">
            <h1 className="max-w-3xl text-3xl leading-tight font-semibold tracking-tight">
              {project.name}
            </h1>
            <div className="flex flex-wrap gap-1.5">
              {particulars
                .filter(
                  ([key, value]) => !(key === "alignment_reversed" && !value)
                )
                .map(([key, value]) => (
                  <Badge key={key} variant="secondary">
                    {particular(key, value)}
                  </Badge>
                ))}
            </div>
          </div>
          <div className="flex shrink-0 gap-2">
            <AlertDialog>
              <AlertDialogTrigger
                render={
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label="Delete project"
                  />
                }
              >
                <Trash2Icon />
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Delete this project?</AlertDialogTitle>
                  <AlertDialogDescription>
                    Its submissions, reviews and officer decisions are removed
                    from this server. This cannot be undone.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Keep project</AlertDialogCancel>
                  <AlertDialogAction variant="destructive" onClick={remove}>
                    Delete project
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
            <UploadDialog
              projectId={project.id}
              nextRevision={project.reviews.length + 1}
              onUploaded={() => void reload()}
            />
          </div>
        </div>
      </div>

      <section className="flex flex-col gap-3">
        <h2 className="text-base font-semibold">Submissions</h2>
        {project.reviews.length === 0 ? (
          <p className="max-w-xl text-sm text-muted-foreground">
            Nothing is uploaded yet. Upload the first submission to start a
            review.
          </p>
        ) : (
          <div className="surface overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Submission</TableHead>
                  <TableHead>Observations</TableHead>
                  <TableHead>Uploaded</TableHead>
                  <TableHead className="text-right">Open</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {project.reviews.map((review, index) => {
                  const previous = done
                    .filter((other) => other.revision < review.revision)
                    .at(-1)
                  return (
                    <TableRow key={review.id}>
                      <TableCell className="max-w-sm min-w-44 font-medium whitespace-normal">
                        {review.label}
                      </TableCell>
                      <TableCell className="min-w-44 whitespace-normal">
                        <ReviewState review={review} />
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {when(review.created_at)}
                      </TableCell>
                      <TableCell>
                        <div className="flex justify-end gap-2">
                          {review.status === "done" &&
                            previous &&
                            index > 0 && (
                              <Button
                                variant="outline"
                                size="sm"
                                nativeButton={false}
                                render={
                                  <Link
                                    to={`/reviews/${review.id}?tab=changes`}
                                  />
                                }
                              >
                                Changes since R{previous.revision}
                              </Button>
                            )}
                          {review.status === "done" && (
                            <Button
                              size="sm"
                              nativeButton={false}
                              render={<Link to={`/reviews/${review.id}`} />}
                            >
                              Open review
                            </Button>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          </div>
        )}
      </section>

      {(!project.decision_log || project.decision_log.length === 0) && (
        <section className="flex flex-col gap-2 rounded-xl border border-dashed p-5">
          <h2 className="text-base font-semibold">Decision log and letters</h2>
          <p className="text-sm text-muted-foreground">
            No decision yet. Each accept, reject or refer, and every letter issued, is entered here in a hash-chained log, so a later
            change shows. Open a submission and decide its findings, or start from the dashboard's Review next.
          </p>
        </section>
      )}

      {project.decision_log && project.decision_log.length > 0 && (
        <section className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold">Decision log</h2>
            {project.decision_log.length > 50 && (
              <span className="text-xs text-muted-foreground">
                Latest 50 of{" "}
                {project.decision_log.length.toLocaleString("en-IN")}
              </span>
            )}
            {project.log_check &&
              (project.log_check.ok ? (
                <Badge
                  variant="settled"
                  title={`Chain head ${project.log_check.head ?? ""}`}
                >
                  <ShieldCheckIcon data-icon="inline-start" />
                  Hash chain intact: {project.log_check.chained}{" "}
                  {project.log_check.chained === 1 ? "entry" : "entries"}
                </Badge>
              ) : (
                <Badge variant="destructive">
                  <ShieldAlertIcon data-icon="inline-start" />
                  Hash chain broken at entry {project.log_check.broken_at}: the
                  log was changed outside the workbench
                </Badge>
              ))}
          </div>
          <p className="text-xs text-muted-foreground">
            Every decision carries the hash of the one before it. The exported
            register records the latest hash, so a later change to the log
            shows.
          </p>
          <div className="surface overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>When</TableHead>
                  <TableHead>Officer</TableHead>
                  <TableHead>Decision</TableHead>
                  <TableHead>Observation</TableHead>
                  <TableHead>Remark</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {project.decision_log.slice(0, 50).map((entry) => (
                  <TableRow key={entry.id}>
                    <TableCell className="text-muted-foreground">
                      {when(entry.decided_at)}
                    </TableCell>
                    <TableCell>{entry.officer}</TableCell>
                    <TableCell>
                      {entry.status === "issued" ? (
                        <Badge variant="settled">Letter issued</Badge>
                      ) : (
                        <DecisionBadge status={entry.status} />
                      )}
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {entry.observation_id}
                    </TableCell>
                    <TableCell className="max-w-md min-w-44 whitespace-normal">
                      {entry.remark}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </section>
      )}
    </div>
  )
}
