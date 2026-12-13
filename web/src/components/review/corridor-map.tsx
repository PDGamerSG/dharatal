import { useEffect, useMemo, useRef, useState } from "react"
import { MapIcon, MinusIcon, PlusIcon, ScanIcon } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useWidth } from "@/hooks/use-width"
import type { Crossing, GroundPolygon, ReviewResult } from "@/lib/api"
import { chainage, titleCase } from "@/lib/format"
import { cn } from "@/lib/utils"

const HEIGHT = 560
const EARTH = 6371008.8

interface View {
  /** Centre of the view, in metres east and north of the origin. */
  x: number
  y: number
  /** Pixels per metre. */
  k: number
}

interface Props {
  result: ReviewResult
  focus: { lon: number; lat: number; at: number } | null
}

const STATUS = {
  provided: { label: "Structure in the DPR", variant: "settled" },
  missing: { label: "No structure", variant: "critical" },
  not_checked: { label: "Not checked", variant: "outline" },
} as const

const AREA_LABEL: Record<GroundPolygon["kind"], string> = {
  forest: "forest land",
  protected_area: "protected area",
  water_body: "water body",
}

function kindLabel(c: Crossing): string {
  return c.kind === "waterway" ? titleCase(c.subtype) : `${titleCase(c.subtype)} ${c.kind}`
}

function niceLength(metres: number): number {
  const steps = [50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]
  return steps.filter((s) => s <= metres).at(-1) ?? 50
}

export function CorridorMap({ result, focus }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>(900)
  const frame = useRef<SVGSVGElement | null>(null)
  const [view, setView] = useState<View | null>(null)
  const [picked, setPicked] = useState<string | null>(null)
  const drag = useRef<{ px: number; py: number; view: View } | null>(null)

  const alignment = result.alignment
  const origin = useMemo(() => {
    const pts = alignment?.points ?? []
    if (pts.length === 0) return { lon: 0, lat: 0, cos: 1 }
    const lon = pts.reduce((s, p) => s + p[0], 0) / pts.length
    const lat = pts.reduce((s, p) => s + p[1], 0) / pts.length
    return { lon, lat, cos: Math.cos((lat * Math.PI) / 180) }
  }, [alignment])

  const metres = (lon: number, lat: number): [number, number] => [
    ((lon - origin.lon) * Math.PI * EARTH * origin.cos) / 180,
    ((lat - origin.lat) * Math.PI * EARTH) / 180,
  ]

  const line = useMemo(() => (alignment?.points ?? []).map(([lon, lat]) => metres(lon, lat)), [alignment, origin]) // eslint-disable-line react-hooks/exhaustive-deps

  const fit = useMemo<View | null>(() => {
    if (line.length < 2) return null
    const xs = line.map((p) => p[0])
    const ys = line.map((p) => p[1])
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
    const k = Math.min((width - 80) / Math.max(1, x1 - x0), (HEIGHT - 110) / Math.max(1, y1 - y0))
    return { x: (x0 + x1) / 2, y: (y0 + y1) / 2, k }
  }, [line, width])

  const stones = useMemo(() => {
    if (!alignment || line.length < 2) return []
    const cumulative = [0]
    for (let i = 1; i < line.length; i++) {
      cumulative.push(cumulative[i - 1] + Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]))
    }
    const total = cumulative.at(-1) as number
    const scale = total / alignment.length_m
    const step = alignment.length_m > 80000 ? 10000 : 5000
    const out: { km: number; p: [number, number] }[] = []
    const first = Math.ceil(alignment.start_chainage / step) * step
    for (let c = first; c <= alignment.start_chainage + alignment.length_m; c += step) {
      const along = (c - alignment.start_chainage) * scale
      const i = Math.max(1, cumulative.findIndex((d) => d >= along))
      const t = (along - cumulative[i - 1]) / Math.max(1e-9, cumulative[i] - cumulative[i - 1])
      out.push({
        km: c / 1000,
        p: [line[i - 1][0] + t * (line[i][0] - line[i - 1][0]), line[i - 1][1] + t * (line[i][1] - line[i - 1][1])],
      })
    }
    return out
  }, [alignment, line])

  const current = view ?? fit
  // Centre on a point picked elsewhere (an observation's ground evidence).
  const [seen, setSeen] = useState<number | null>(null)
  if (focus && fit && focus.at !== seen) {
    const [x, y] = metres(focus.lon, focus.lat)
    setSeen(focus.at)
    setView({ x, y, k: Math.max(fit.k * 6, 0.12) })
  }

  useEffect(() => {
    const node = frame.current
    if (!node) return
    function wheel(event: WheelEvent) {
      event.preventDefault()
      setView((v) => {
        const base = v ?? fit
        if (!base || !node) return v
        const box = node.getBoundingClientRect()
        const sx = event.clientX - box.left - box.width / 2
        const sy = event.clientY - box.top - box.height / 2
        const factor = Math.exp(-event.deltaY * 0.0015)
        const k = Math.min(2, Math.max((fit?.k ?? base.k) * 0.6, base.k * factor))
        // Keep the point under the pointer where it is.
        return { k, x: base.x + sx / base.k - sx / k, y: base.y - sy / base.k + sy / k }
      })
    }
    node.addEventListener("wheel", wheel, { passive: false })
    return () => node.removeEventListener("wheel", wheel)
  }, [fit])

  if (!alignment || !current) {
    return (
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <MapIcon />
          </EmptyMedia>
          <EmptyTitle>No alignment in this submission</EmptyTitle>
          <EmptyDescription>
            Upload the centre line as KML or KMZ with the next submission. The ground checks lay it over waterways,
            railways and roads on the map.
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  const sx = (p: [number, number]) => width / 2 + (p[0] - current.x) * current.k
  const sy = (p: [number, number]) => HEIGHT / 2 - (p[1] - current.y) * current.k
  const path = (pts: [number, number][]) => pts.map((p, i) => `${i ? "L" : "M"}${sx(p).toFixed(1)},${sy(p).toFixed(1)}`).join("")
  const zoom = (factor: number) => setView({ ...current, k: Math.min(2, Math.max((fit?.k ?? current.k) * 0.6, current.k * factor)) })

  const lines = result.ground?.lines ?? []
  const polygons = result.ground?.polygons ?? []
  const clearances = [...(result.clearances ?? [])].sort((a, b) => (a.chainage_from ?? 1e12) - (b.chainage_from ?? 1e12))
  const places = result.ground?.places ?? []
  const crossings = [...result.crossings].sort((a, b) => a.chainage - b.chainage)
  const key = (c: Crossing) => `${c.feature_id}:${Math.round(c.chainage)}`
  const bar = niceLength(140 / current.k)

  return (
    <div className="flex flex-col gap-3">
      {result.ground?.note && (
        <Alert>
          <AlertTitle>The ground checks did not run</AlertTitle>
          <AlertDescription>{result.ground.note}</AlertDescription>
        </Alert>
      )}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_440px]">
        <div className="flex flex-col gap-1.5">
          <div ref={ref} className="relative overflow-hidden rounded-lg border bg-sheet">
            <svg
              ref={frame}
              width={width}
              height={HEIGHT}
              role="img"
              aria-label={`Plan of the alignment, ${(alignment.length_m / 1000).toFixed(1)} km, with ${crossings.length} crossings of map features`}
              className="block cursor-grab touch-none select-none active:cursor-grabbing"
              onPointerDown={(event) => {
                event.currentTarget.setPointerCapture(event.pointerId)
                drag.current = { px: event.clientX, py: event.clientY, view: current }
              }}
              onPointerMove={(event) => {
                const d = drag.current
                if (!d) return
                setView({ k: d.view.k, x: d.view.x - (event.clientX - d.px) / d.view.k, y: d.view.y + (event.clientY - d.py) / d.view.k })
              }}
              onPointerUp={() => (drag.current = null)}
              onPointerCancel={() => (drag.current = null)}
            >
              {polygons.map((poly) => {
                const ring = (pts: [number, number][]) => `${path(pts.map(([lon, lat]) => metres(lon, lat)))}Z`
                const tone =
                  poly.kind === "forest"
                    ? "fill-settled/15 stroke-settled/60"
                    : poly.kind === "water_body"
                      ? "fill-water/25 stroke-water/70"
                      : "fill-critical/5 stroke-critical/60"
                return (
                  <path
                    key={poly.id}
                    d={[ring(poly.coords), ...poly.holes.map(ring)].join("")}
                    fillRule="evenodd"
                    strokeWidth={1.5}
                    strokeDasharray={poly.kind === "protected_area" ? "5 3" : undefined}
                    className={tone}
                  >
                    <title>{`${poly.name || titleCase(poly.subtype)} (${AREA_LABEL[poly.kind]})`}</title>
                  </path>
                )
              })}

              {lines.map((l, index) => {
                const pts = l.coords.map(([lon, lat]) => metres(lon, lat))
                const water = l.kind === "waterway"
                const rail = l.kind === "railway"
                const main = ["motorway", "trunk", "primary", "river"].includes(l.subtype)
                return (
                  <path
                    key={index}
                    d={path(pts)}
                    fill="none"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={water ? (main ? 3 : 1.5) : main ? 2 : 1}
                    strokeDasharray={rail ? "6 4" : undefined}
                    className={cn(water ? "stroke-water/80" : rail ? "stroke-foreground/70" : "stroke-muted-foreground/45")}
                  >
                    <title>{`${l.name || titleCase(l.subtype)} (${l.kind})`}</title>
                  </path>
                )
              })}

              <path d={path(line)} fill="none" strokeWidth={8} strokeLinejoin="round" className="stroke-sheet" />
              <path d={path(line)} fill="none" strokeWidth={5} strokeLinejoin="round" className="stroke-foreground" />
              <path d={path(line)} fill="none" strokeWidth={1} strokeDasharray="6 6" className="stroke-stone" />

              {places.map((p) => {
                const at = metres(p.lon, p.lat)
                return (
                  <text key={p.name + p.lon} x={sx(at)} y={sy(at)} textAnchor="middle" className="fill-muted-foreground text-[11px]" paintOrder="stroke" stroke="var(--sheet)" strokeWidth={3}>
                    {p.name}
                  </text>
                )
              })}

              {stones.map((s) => (
                <g key={s.km} transform={`translate(${sx(s.p).toFixed(1)},${sy(s.p).toFixed(1)})`}>
                  <rect x={-11} y={-25} width={22} height={15} rx={3} className="fill-stone stroke-foreground" />
                  <text y={-14} textAnchor="middle" className="fill-stone-foreground text-[10px] font-semibold">
                    {s.km}
                  </text>
                  <line y1={-10} y2={-3} className="stroke-foreground" />
                </g>
              ))}

              {crossings.map((c) => {
                const at = metres(c.lon, c.lat)
                const active = picked === key(c)
                return (
                  <g key={key(c)} className="cursor-pointer" onClick={() => setPicked(key(c))}>
                    <title>{`${c.name || c.ref || titleCase(c.subtype)} at ${chainage(c.chainage)}: ${STATUS[c.status].label}`}</title>
                    {active && <circle cx={sx(at)} cy={sy(at)} r={13} fill="none" strokeWidth={1.5} className="stroke-foreground" />}
                    {c.status === "missing" ? (
                      <circle cx={sx(at)} cy={sy(at)} r={8} strokeWidth={2.5} className="fill-sheet stroke-critical" />
                    ) : c.status === "provided" ? (
                      <circle cx={sx(at)} cy={sy(at)} r={4.5} strokeWidth={1.5} className="fill-settled stroke-sheet" />
                    ) : (
                      <circle cx={sx(at)} cy={sy(at)} r={3.5} strokeWidth={1.5} className="fill-sheet stroke-muted-foreground" />
                    )}
                  </g>
                )
              })}

              <g transform={`translate(16,${HEIGHT - 18})`}>
                <line x1={0} x2={bar * current.k} y1={0} y2={0} strokeWidth={2} className="stroke-foreground" />
                <line x1={0} x2={0} y1={-4} y2={0} strokeWidth={2} className="stroke-foreground" />
                <line x1={bar * current.k} x2={bar * current.k} y1={-4} y2={0} strokeWidth={2} className="stroke-foreground" />
                <text x={bar * current.k + 6} y={3} className="fill-foreground text-[11px]">
                  {bar >= 1000 ? `${bar / 1000} km` : `${bar} m`}
                </text>
              </g>
              <g transform={`translate(${width - 28},30)`} aria-hidden="true">
                <path d="M0,-14 L5,6 L0,2 L-5,6 Z" className="fill-foreground" />
                <text y={20} textAnchor="middle" className="fill-foreground text-[11px] font-semibold">
                  N
                </text>
              </g>
            </svg>
            <div className="absolute bottom-3 right-3 flex flex-col gap-1">
              <Button variant="outline" size="icon-sm" aria-label="Zoom in" onClick={() => zoom(1.5)}>
                <PlusIcon />
              </Button>
              <Button variant="outline" size="icon-sm" aria-label="Zoom out" onClick={() => zoom(1 / 1.5)}>
                <MinusIcon />
              </Button>
              <Button variant="outline" size="icon-sm" aria-label="Show the whole corridor" onClick={() => setView(null)}>
                <ScanIcon />
              </Button>
            </div>
          </div>
          <p className="text-xs text-muted-foreground">
            {result.ground?.attribution ?? "No map layer was used."}
            {result.ground?.fetched_at ? ` Map layer of ${result.ground.fetched_at}.` : ""} The map can be out of date or
            incomplete; confirm each crossing on site or on survey drawings.
          </p>
          {clearances.length > 0 && (
            <section className="flex flex-col gap-2" aria-label="Clearances along the alignment">
              <h3 className="text-sm font-semibold">Clearances along the alignment</h3>
              <p className="text-xs text-muted-foreground">
                Forest land, protected areas and water bodies the alignment passes through or near, with the corridor area for the
                right of way. Each one needs a clearance or a structure, and the DPR should address it.
              </p>
              <div className="rounded-lg border bg-sheet" data-testid="clearances">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Area</TableHead>
                      <TableHead>Chainage</TableHead>
                      <TableHead className="text-right">Inside the corridor</TableHead>
                      <TableHead>In the DPR</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {clearances.map((c) => (
                      <TableRow key={`${c.feature_id}:${c.chainage_from}`}>
                        <TableCell className="whitespace-normal">
                          {c.name}
                          <div className="text-xs text-muted-foreground">{titleCase(AREA_LABEL[c.kind])}</div>
                        </TableCell>
                        <TableCell className="whitespace-normal">
                          {c.chainage_from === null || c.chainage_to === null
                            ? "–"
                            : c.length_m > 0
                              ? `${chainage(c.chainage_from)} to ${chainage(c.chainage_to)}`
                              : `Nearest at ${chainage(c.chainage_from)}`}
                          {c.distance_m > 0 && <div className="text-xs text-muted-foreground">{Math.round(c.distance_m)} m away</div>}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {c.length_m > 0 ? `${Math.round(c.length_m)} m, ${c.corridor_area_ha.toFixed(2)} ha` : "Near, not crossed"}
                        </TableCell>
                        <TableCell>
                          {c.kind === "water_body" && !c.mentioned_in_dpr && c.length_m > 0 && c.length_m <= 30 ? (
                            <Badge variant="outline">30 m or less: no structure required</Badge>
                          ) : (
                            <Badge variant={c.mentioned_in_dpr ? "settled" : "critical"}>
                              {c.mentioned_in_dpr ? "Addressed" : "Not addressed"}
                            </Badge>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </section>
          )}
        </div>

        <ScrollArea className="h-[560px] rounded-lg border bg-sheet">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Chainage</TableHead>
                <TableHead>On the map</TableHead>
                <TableHead>In the DPR</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {crossings.map((c) => (
                <TableRow
                  key={key(c)}
                  data-state={picked === key(c) ? "selected" : undefined}
                  className="cursor-pointer"
                  onClick={() => {
                    setPicked(key(c))
                    const [x, y] = metres(c.lon, c.lat)
                    setView({ x, y, k: Math.max(current.k, (fit?.k ?? current.k) * 5) })
                  }}
                >
                  <TableCell className="align-top font-medium">{chainage(c.chainage)}</TableCell>
                  <TableCell className="align-top whitespace-normal">
                    {c.name || c.ref || kindLabel(c)}
                    {(c.name || c.ref) && <div className="text-xs text-muted-foreground">{kindLabel(c)}</div>}
                  </TableCell>
                  <TableCell className="align-top whitespace-normal">
                    <Badge variant={STATUS[c.status].variant}>{STATUS[c.status].label}</Badge>
                    {c.matched && <div className="mt-1 text-xs text-muted-foreground">{c.matched}</div>}
                  </TableCell>
                </TableRow>
              ))}
              {crossings.length === 0 && (
                <TableRow>
                  <TableCell colSpan={3} className="whitespace-normal text-muted-foreground">
                    The alignment crosses no waterway, railway or road in the map layer.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </ScrollArea>
      </div>
    </div>
  )
}
