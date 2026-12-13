import { useEffect, useMemo, useRef, useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router"
import { MapIcon, PauseIcon, PlayIcon, SkipForwardIcon } from "lucide-react"

import {
  Corridor3D,
  type CorridorHandle,
  type Layers,
} from "@/components/map3d/corridor-3d"
import { buildCorridor, hasWebGL } from "@/components/map3d/geometry"
import { MapPanel } from "@/components/map3d/panel"
import { Button, buttonVariants } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useWorkspace } from "@/components/workspace"
import { useTitle } from "@/hooks/use-title"
import { api, type Project, type ReviewResult, type Severity } from "@/lib/api"
import { chainage, km, nhNumber, SEVERITIES } from "@/lib/format"

interface Choice {
  value: string
  label: string
  created: string
  revision: number
}

function choices(projects: Project[]): Choice[] {
  return projects.flatMap((p) =>
    p.reviews
      .filter((r) => r.status === "done")
      .map((r) => ({
        value: r.id,
        label: `R${r.revision} · ${p.name}`,
        created: p.created_at,
        revision: r.revision,
      }))
  )
}

function reducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  )
}

export default function Map3DPage() {
  useTitle("3D map")
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [list, setList] = useState<Choice[] | null>(null)
  const [loaded, setLoaded] = useState<{
    id: string
    result: ReviewResult
  } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [glFailed, setGlFailed] = useState(() => !hasWebGL())
  const [severities, setSeverities] = useState<Severity[]>(SEVERITIES)
  const [layers, setLayers] = useState<Layers>({
    terrain: true,
    crossings: true,
    areas: true,
  })
  const [flight, setFlight] = useState<{
    progress: number | null
    at: number | null
  }>({ progress: null, at: null })
  const handle = useRef<CorridorHandle | null>(null)
  const still = reducedMotion()

  useEffect(() => {
    let live = true
    api
      .projects()
      .then((projects) => {
        if (!live) return
        const all = choices(projects)
        // Newest project first, then its latest submission.
        all.sort(
          (a, b) =>
            b.created.localeCompare(a.created) || a.revision - b.revision
        )
        setList(all)
      })
      .catch((e: Error) => live && setError(e.message))
    return () => {
      live = false
    }
  }, [])

  const workspace = useWorkspace()
  const chosen =
    params.get("review") ??
    workspace.active?.review.id ??
    list?.[0]?.value ??
    null

  useEffect(() => {
    if (!chosen) return
    let live = true
    api
      .review(chosen)
      .then((row) => {
        if (!live) return
        if (row.result) setLoaded({ id: chosen, result: row.result })
        else setError("This submission has no review result yet.")
      })
      .catch((e: Error) => live && setError(e.message))
    return () => {
      live = false
    }
  }, [chosen])

  const result = loaded && loaded.id === chosen ? loaded.result : null
  const corridor = useMemo(
    () => (result ? buildCorridor(result) : null),
    [result]
  )

  const nh = result?.project.nh_number
    ? `NH-${nhNumber(result.project.nh_number)}`
    : null
  const missing =
    result?.crossings.filter((c) => c.status === "missing").length ?? 0
  const flying = flight.progress !== null

  if (error) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyTitle>The map could not be loaded</EmptyTitle>
          <EmptyDescription>{error}</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Link
            to="/projects"
            className={buttonVariants({ variant: "outline" })}
          >
            Go to the project list
          </Link>
        </EmptyContent>
      </Empty>
    )
  }

  if (list && list.length === 0) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <MapIcon />
          </EmptyMedia>
          <EmptyTitle>No reviewed DPR to show</EmptyTitle>
          <EmptyDescription>
            Load the demo project or upload a DPR; its alignment and findings
            then appear here in 3D.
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

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex max-w-3xl flex-col gap-2">
          <span className="eyebrow">3D corridor</span>
          <h1 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
            {result ? (
              `${nh ?? "The corridor"} in three dimensions`
            ) : (
              <Skeleton className="h-10 w-80" />
            )}
          </h1>
          <p className="text-sm leading-relaxed text-pretty text-muted-foreground sm:text-base">
            The terrain from elevation data, the proposed alignment with its
            kilometre stones, every finding raised as a column at its chainage,
            the rivers, roads and railways it crosses, and the forest, protected
            and water areas it passes through.
          </p>
          {corridor && result && (
            <div className="mt-1 flex flex-wrap gap-2">
              <Chip value={km(corridor.length)} label="on the alignment" />
              <Chip
                value={String(corridor.placed.length)}
                label="findings placed"
              />
              <Chip
                value={String(missing)}
                label={
                  missing === 1
                    ? "crossing without a structure"
                    : "crossings without a structure"
                }
                tone={missing ? "critical" : undefined}
              />
            </div>
          )}
        </div>
        {list && list.length > 1 && chosen && (
          <Select
            items={list}
            value={chosen}
            onValueChange={(value) =>
              value && setParams({ review: String(value) })
            }
          >
            <SelectTrigger
              aria-label="Submission"
              className="w-full max-w-80 lg:w-72"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent align="end">
              <SelectGroup>
                {list.map((item) => (
                  <SelectItem key={item.value} value={item.value}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        )}
      </div>

      <div className="relative h-[calc(100svh-220px)] min-h-[560px] overflow-hidden rounded-xl border bg-muted">
        {glFailed ? (
          <Empty className="h-full">
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <MapIcon />
              </EmptyMedia>
              <EmptyTitle>This browser cannot draw the 3D map</EmptyTitle>
              <EmptyDescription>
                WebGL is off or unavailable. The flat corridor map in the review
                shows the same alignment and findings.
              </EmptyDescription>
            </EmptyHeader>
            {chosen && (
              <EmptyContent>
                <Link
                  to={`/reviews/${chosen}?tab=map`}
                  className={buttonVariants({ variant: "outline" })}
                >
                  Open the corridor map
                </Link>
              </EmptyContent>
            )}
          </Empty>
        ) : !result ? (
          <Skeleton className="absolute inset-0 rounded-none" />
        ) : !corridor ? (
          <Empty className="h-full">
            <EmptyHeader>
              <EmptyTitle>This DPR has no alignment to draw</EmptyTitle>
              <EmptyDescription>
                Upload the alignment (KML, GeoJSON or a chainage table) with the
                DPR to see it here.
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : (
          <>
            <Corridor3D
              key={chosen}
              ref={handle}
              corridor={corridor}
              reviewId={chosen as string}
              severities={severities}
              layers={layers}
              onOpen={(oid) =>
                navigate(`/reviews/${chosen}?o=${encodeURIComponent(oid)}`)
              }
              onFlight={(progress, at) => setFlight({ progress, at })}
              onError={() => setGlFailed(true)}
            />
            <MapPanel
              corridor={corridor}
              severities={severities}
              onSeverities={setSeverities}
              layers={layers}
              onLayers={setLayers}
              onPick={(oid) => handle.current?.focus(oid)}
              hasAreas={corridor.geo.areas.features.length > 0}
            />
            <div className="pointer-events-none absolute inset-x-0 bottom-8 z-10 flex justify-center px-3">
              <div className="surface pointer-events-auto flex items-center gap-3 rounded-full bg-card/95 p-1.5 backdrop-blur sm:pr-4">
                {still ? (
                  <Button
                    size="sm"
                    className="rounded-full"
                    onClick={() => handle.current?.nextStone()}
                  >
                    <SkipForwardIcon data-icon="inline-start" />
                    Next kilometre stone
                  </Button>
                ) : flying ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    className="rounded-full"
                    onClick={() => handle.current?.stop()}
                  >
                    <PauseIcon data-icon="inline-start" />
                    Stop
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    className="rounded-full"
                    onClick={() => handle.current?.fly()}
                  >
                    <PlayIcon data-icon="inline-start" />
                    Fly along the corridor
                  </Button>
                )}
                <span
                  className={
                    flight.at !== null
                      ? "font-mono text-xs whitespace-nowrap text-muted-foreground tabular-nums"
                      : "hidden font-mono text-xs whitespace-nowrap text-muted-foreground tabular-nums sm:inline"
                  }
                >
                  {flight.at !== null
                    ? `km ${chainage(flight.at)}`
                    : `km ${chainage(corridor.start)} – ${chainage(corridor.start + corridor.length)}`}
                </span>
                {flying && (
                  <span
                    className="hidden h-1 w-24 overflow-hidden rounded-full bg-muted sm:block"
                    aria-hidden
                  >
                    <span
                      className="block h-full bg-primary"
                      style={{
                        width: `${Math.round((flight.progress ?? 0) * 100)}%`,
                      }}
                    />
                  </span>
                )}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

function Chip({
  value,
  label,
  tone,
}: {
  value: string
  label: string
  tone?: "critical"
}) {
  return (
    <span className="inline-flex items-baseline gap-1.5 rounded-full border bg-card px-3 py-1 text-xs text-muted-foreground">
      <span
        className={
          tone === "critical"
            ? "font-mono text-sm font-semibold text-critical"
            : "font-mono text-sm font-semibold text-foreground"
        }
      >
        {value}
      </span>
      {label}
    </span>
  )
}
