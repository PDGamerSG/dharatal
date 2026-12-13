import { useMemo, useState } from "react"
import { Link } from "react-router"
import { toast } from "sonner"
import {
  ArrowRightLeftIcon,
  KanbanSquareIcon,
  SearchIcon,
  SearchXIcon,
} from "lucide-react"

import { SeverityDot } from "@/components/marks"
import { POSITION_LABEL } from "@/components/review/replies"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button, buttonVariants } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { useLoad } from "@/hooks/use-load"
import { useTitle } from "@/hooks/use-title"
import {
  api,
  type Board,
  type BoardCard,
  type BoardProject,
  type Decision,
  type Severity,
} from "@/lib/api"
import {
  chainage,
  CATEGORY_LABEL,
  count,
  crore,
  DECISION_LABEL,
  SEVERITIES,
  SEVERITY_LABEL,
} from "@/lib/format"
import { useWorkbench } from "@/lib/store"
import { cn } from "@/lib/utils"

const ANY = "any"
const PAGE = 25
const COLUMNS: { status: Decision; hint: string }[] = [
  { status: "pending_review", hint: "Raised by the checks, not yet decided" },
  { status: "referred", hint: "Sent to a specialist or to site" },
  { status: "accepted", hint: "Upheld; goes to the consultant" },
  { status: "rejected", hint: "Does not hold, with the officer's remark" },
]
const MOVE_LABEL: Record<Decision, string> = {
  pending_review: "Back to review",
  referred: "Refer",
  accepted: "Accept",
  rejected: "Reject",
}

/** Card order inside a column: the most severe first, then along the highway. */
function byUrgency(a: BoardCard, b: BoardCard): number {
  const rank = SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity)
  if (rank !== 0) return rank
  return (
    (a.chainage ?? Number.POSITIVE_INFINITY) -
    (b.chainage ?? Number.POSITIVE_INFINITY)
  )
}

function cardKey(card: BoardCard): string {
  return `${card.project_id}:${card.id}`
}

function Figure({
  label,
  value,
  note,
  tone,
}: {
  label: string
  value: string
  note?: string
  tone?: "critical"
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1 bg-sheet px-4 py-3">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd
        className={cn(
          "text-2xl leading-none font-semibold tabular-nums",
          tone === "critical" && "text-critical"
        )}
      >
        {value}
      </dd>
      {note && (
        <dd className="truncate text-xs text-muted-foreground">{note}</dd>
      )}
    </div>
  )
}

function Figures({ cards }: { cards: BoardCard[] }) {
  const open = cards.filter((c) => c.status === "pending_review")
  const critical = open.filter((c) => c.severity === "critical")
  const exposed = cards.filter((c) => c.status !== "rejected" && c.cost_high)
  const low = exposed.reduce((sum, c) => sum + (c.cost_low ?? 0), 0)
  const high = exposed.reduce((sum, c) => sum + (c.cost_high ?? 0), 0)
  const decided = cards.length - open.length
  // Crossings with no structure whose cost the BOQ could not price (no rate for the structure).
  const unpriced = cards.filter(
    (c) =>
      c.status !== "rejected" &&
      !c.cost_high &&
      (c.check_id === "GT-01" || c.check_id === "GT-02")
  ).length
  // Never round up to 100% while a card still waits.
  const share = cards.length ? Math.floor((decided / cards.length) * 100) : 0
  return (
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border lg:grid-cols-4">
      <Figure
        label="Awaiting decision"
        value={open.length.toLocaleString("en-IN")}
        note={`of ${count(cards.length, "observation")}`}
      />
      <Figure
        label="Critical awaiting"
        value={critical.length.toLocaleString("en-IN")}
        tone={critical.length ? "critical" : undefined}
      />
      <Figure
        label="Decided"
        value={`${share}%`}
        note={count(decided, "decision")}
      />
      <Figure
        label="Missing structures at stake"
        value={high ? crore(high) : unpriced ? "Not priced" : "None"}
        note={
          high
            ? `${crore(low)} at the lower rate${unpriced ? `; ${count(unpriced, "crossing")} not priced` : ""}`
            : unpriced
              ? `${count(unpriced, "crossing")} without a structure; the BOQ has no rate to price them`
              : "No crossing without a structure"
        }
      />
    </dl>
  )
}

function RejectDialog({
  card,
  onClose,
  onReject,
}: {
  card: BoardCard | null
  onClose: () => void
  onReject: (card: BoardCard, remark: string) => Promise<void>
}) {
  const [remark, setRemark] = useState("")
  const [busy, setBusy] = useState(false)

  async function submit() {
    if (!card || !remark.trim()) return
    setBusy(true)
    await onReject(card, remark.trim())
    setBusy(false)
    setRemark("")
  }

  return (
    <Dialog
      open={card !== null}
      onOpenChange={(open) => {
        if (!open) {
          setRemark("")
          onClose()
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Reject the observation</DialogTitle>
          <DialogDescription>{card?.title}</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-2">
          <Label htmlFor="board-remark">Why does it not hold?</Label>
          <Textarea
            id="board-remark"
            value={remark}
            placeholder="The remark goes into the hash-chained decision log"
            onChange={(event) => setRemark(event.target.value)}
          />
        </div>
        <DialogFooter>
          <DialogClose render={<Button variant="outline" />}>
            Cancel
          </DialogClose>
          <Button disabled={!remark.trim() || busy} onClick={submit}>
            {busy && <Spinner data-icon="inline-start" />}
            Reject
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function Card({
  card,
  project,
  showProject,
  busy,
  onMove,
}: {
  card: BoardCard
  project: BoardProject | undefined
  showProject: boolean
  busy: boolean
  onMove: (card: BoardCard, status: Decision) => void
}) {
  const at = chainage(card.chainage)
  return (
    <li
      className={cn(
        "group/card relative flex flex-col gap-2 rounded-md border bg-sheet p-3 transition-[border-color,opacity] hover:border-ring/60",
        card.severity === "critical" && "border-l-3 border-l-critical",
        busy && "opacity-60"
      )}
    >
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <SeverityDot severity={card.severity} />
        <span className="font-medium text-foreground">
          {SEVERITY_LABEL[card.severity]}
        </span>
        <span className="truncate">{CATEGORY_LABEL[card.category]}</span>
        {at && (
          <span className="ml-auto shrink-0 font-mono tabular-nums">
            Ch. {at}
          </span>
        )}
      </div>
      <Link
        to={`/reviews/${card.review_id}?o=${encodeURIComponent(card.id)}`}
        className="line-clamp-3 text-sm/snug font-medium underline-offset-4 outline-none after:absolute after:inset-0 hover:underline focus-visible:underline"
      >
        {card.title}
      </Link>
      {(card.cost_high || card.reply_position) && (
        <div className="flex flex-wrap gap-1.5">
          {card.cost_high ? (
            <Badge variant="stone">{crore(card.cost_high)} at stake</Badge>
          ) : null}
          {card.reply_position && (
            <Badge variant="outline">
              Consultant: {POSITION_LABEL[card.reply_position].toLowerCase()}
            </Badge>
          )}
        </div>
      )}
      {card.status !== "pending_review" && (card.officer || card.remark) && (
        <p className="text-xs text-muted-foreground">
          {DECISION_LABEL[card.status]}
          {card.officer && ` by ${card.officer}`}
          {card.remark && (
            <span className="block truncate italic">“{card.remark}”</span>
          )}
        </p>
      )}
      <div className="flex items-center gap-2 border-t pt-2 text-xs text-muted-foreground">
        <span className="min-w-0 truncate">
          {showProject && project ? `${project.name} · ` : ""}R
          {project?.revision ?? ""} · {card.check_id}
        </span>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button
                variant="ghost"
                size="icon-sm"
                className="relative z-10 ml-auto shrink-0"
                aria-label={`Move observation: ${card.title}`}
                disabled={busy}
              />
            }
          >
            {busy ? <Spinner /> : <ArrowRightLeftIcon />}
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-44">
            <DropdownMenuGroup>
              <DropdownMenuLabel>Move to</DropdownMenuLabel>
              {COLUMNS.filter((column) => column.status !== card.status).map(
                (column) => (
                  <DropdownMenuItem
                    key={column.status}
                    onClick={() => onMove(card, column.status)}
                  >
                    {MOVE_LABEL[column.status]}
                    {column.status === "rejected" && "…"}
                  </DropdownMenuItem>
                )
              )}
            </DropdownMenuGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </li>
  )
}

function Column({
  status,
  hint,
  cards,
  projects,
  showProject,
  busy,
  onMove,
}: {
  status: Decision
  hint: string
  cards: BoardCard[]
  projects: Map<string, BoardProject>
  showProject: boolean
  busy: Set<string>
  onMove: (card: BoardCard, status: Decision) => void
}) {
  const [limit, setLimit] = useState(PAGE)
  const id = `column-${status}`
  return (
    <section
      aria-labelledby={id}
      className="flex min-w-0 flex-col gap-3 rounded-lg border bg-muted/50 p-2.5"
    >
      <header className="flex items-baseline gap-2 px-1">
        <h2 id={id} className="text-sm font-semibold">
          {DECISION_LABEL[status]}
        </h2>
        <span
          className="text-sm text-muted-foreground tabular-nums"
          data-testid={`${id}-count`}
        >
          {cards.length}
        </span>
        <span className="ml-auto hidden truncate text-xs text-muted-foreground 2xl:inline">
          {hint}
        </span>
      </header>
      {cards.length === 0 ? (
        <p className="rounded-md border border-dashed px-3 py-6 text-center text-xs text-muted-foreground">
          Nothing here
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {cards.slice(0, limit).map((card) => (
            <Card
              key={cardKey(card)}
              card={card}
              project={projects.get(card.project_id)}
              showProject={showProject}
              busy={busy.has(cardKey(card))}
              onMove={onMove}
            />
          ))}
        </ul>
      )}
      {cards.length > limit && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setLimit((n) => n + PAGE * 2)}
        >
          Show {Math.min(cards.length - limit, PAGE * 2)} more
        </Button>
      )}
    </section>
  )
}

export function BoardPage() {
  useTitle("Board")
  const { data, error, loading, setData } = useLoad(api.board, "board")
  const { officer, setOfficer } = useWorkbench()
  const [search, setSearch] = useState("")
  const [severities, setSeverities] = useState<Severity[]>([])
  const [projectId, setProjectId] = useState<string>(ANY)
  const [rejecting, setRejecting] = useState<BoardCard | null>(null)
  const [busy, setBusy] = useState<Set<string>>(new Set())

  const projects = useMemo(
    () => new Map((data?.projects ?? []).map((p) => [p.id, p])),
    [data]
  )
  const scoped = useMemo(
    () =>
      (data?.cards ?? []).filter(
        (c) => projectId === ANY || c.project_id === projectId
      ),
    [data, projectId]
  )
  const shown = useMemo(() => {
    const words = search.trim().toLowerCase()
    return scoped
      .filter((c) => severities.length === 0 || severities.includes(c.severity))
      .filter(
        (c) =>
          !words ||
          `${c.title} ${c.check_id} ${chainage(c.chainage)} ${projects.get(c.project_id)?.name ?? ""}`
            .toLowerCase()
            .includes(words)
      )
      .sort(byUrgency)
  }, [scoped, severities, search, projects])

  const projectItems = useMemo(
    () => [
      { value: ANY, label: "Every project" },
      ...(data?.projects ?? []).map((p) => ({ value: p.id, label: p.name })),
    ],
    [data]
  )

  async function decide(card: BoardCard, status: Decision, remark = "") {
    const key = cardKey(card)
    setBusy((was) => new Set(was).add(key))
    try {
      const { decisions } = await api.decide(card.review_id, {
        observation_ids: [card.id],
        status,
        remark,
        officer: officer.trim(),
      })
      const done = decisions[0]
      setData((current: Board | null) =>
        current
          ? {
              ...current,
              cards: current.cards.map((c) =>
                cardKey(c) === key
                  ? {
                      ...c,
                      status,
                      remark: done?.remark ?? remark,
                      officer: done?.officer ?? officer,
                      decided_at: done?.decided_at ?? null,
                    }
                  : c
              ),
            }
          : current
      )
      toast.success(`${DECISION_LABEL[status]}: ${card.title}`)
    } catch (cause) {
      toast.error(
        cause instanceof Error ? cause.message : "The decision was not recorded"
      )
    } finally {
      setBusy((was) => {
        const next = new Set(was)
        next.delete(key)
        return next
      })
    }
  }

  function move(card: BoardCard, status: Decision) {
    if (status === "rejected") setRejecting(card)
    else void decide(card, status)
  }

  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="flex max-w-2xl flex-col gap-2">
          <p className="eyebrow">Decisions</p>
          <h1 className="text-3xl leading-tight font-semibold tracking-tight">
            Board
          </h1>
          <p className="text-base/relaxed text-muted-foreground">
            Every observation in the latest submission of each project, from the
            check that raised it to the officer's decision. The most severe come
            first. Open a card to see its evidence; move it to record the
            decision.
          </p>
        </div>
        <div className="flex w-full flex-col gap-1.5 md:w-60">
          <Label htmlFor="board-officer">Officer</Label>
          <Input
            id="board-officer"
            placeholder="Name and designation"
            value={officer}
            onChange={(e) => setOfficer(e.target.value)}
          />
        </div>
      </section>

      {error && (
        <Alert variant="destructive">
          <AlertTitle>The board did not load</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {loading && (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-20" />
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            {COLUMNS.map((c) => (
              <Skeleton key={c.status} className="h-64" />
            ))}
          </div>
        </div>
      )}

      {data && data.cards.length === 0 && (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <KanbanSquareIcon />
            </EmptyMedia>
            <EmptyTitle>No reviewed submission yet</EmptyTitle>
            <EmptyDescription>
              Observations appear here once a submission has been reviewed.
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Link
              to="/projects"
              className={buttonVariants({ variant: "outline" })}
            >
              Go to the projects
            </Link>
          </EmptyContent>
        </Empty>
      )}

      {data && data.cards.length > 0 && (
        <>
          <Figures cards={scoped} />

          <div className="flex flex-col gap-2 lg:flex-row lg:items-center">
            <div className="relative lg:w-96 lg:shrink-0">
              <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                type="search"
                aria-label="Search the board"
                placeholder="Search word, check, chainage, project"
                value={search}
                className="pl-8"
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
            <ToggleGroup
              multiple
              variant="outline"
              size="sm"
              spacing={1}
              aria-label="Severity"
              value={severities}
              onValueChange={(value) => setSeverities(value as Severity[])}
              className="flex-wrap"
            >
              {SEVERITIES.map((severity) => (
                <ToggleGroupItem key={severity} value={severity}>
                  <SeverityDot severity={severity} />
                  {SEVERITY_LABEL[severity]}
                  <span className="text-muted-foreground">
                    {scoped.filter((c) => c.severity === severity).length}
                  </span>
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
            {data.projects.length > 1 && (
              <Select
                items={projectItems}
                value={projectId}
                onValueChange={(value) => setProjectId(String(value ?? ANY))}
              >
                <SelectTrigger
                  size="sm"
                  aria-label="Project"
                  className="lg:ml-auto lg:max-w-72"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {projectItems.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            )}
          </div>

          {shown.length === 0 ? (
            <Empty className="border">
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <SearchXIcon />
                </EmptyMedia>
                <EmptyTitle>No observation matches</EmptyTitle>
                <EmptyDescription>
                  Clear the search or the severity filter.
                </EmptyDescription>
              </EmptyHeader>
              <EmptyContent>
                <Button
                  variant="outline"
                  onClick={() => {
                    setSearch("")
                    setSeverities([])
                  }}
                >
                  Clear filters
                </Button>
              </EmptyContent>
            </Empty>
          ) : (
            <div className="grid items-start gap-3 md:grid-cols-2 xl:grid-cols-4">
              {COLUMNS.map((column) => (
                <Column
                  key={column.status}
                  status={column.status}
                  hint={column.hint}
                  cards={shown.filter((c) => c.status === column.status)}
                  projects={projects}
                  showProject={projectId === ANY && data.projects.length > 1}
                  busy={busy}
                  onMove={move}
                />
              ))}
            </div>
          )}
        </>
      )}

      <RejectDialog
        card={rejecting}
        onClose={() => setRejecting(null)}
        onReject={async (card, remark) => {
          setRejecting(null)
          await decide(card, "rejected", remark)
        }}
      />
    </div>
  )
}
