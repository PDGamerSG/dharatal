import { useMemo, useRef, useState } from "react"
import { XIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { useWidth } from "@/hooks/use-width"
import type { Crossing, Entity, Observation } from "@/lib/api"
import { chainage, count, SEVERITY_LABEL } from "@/lib/format"
import { cn } from "@/lib/utils"

interface Props {
  start: number
  end: number
  crossings: Crossing[]
  entities: Entity[]
  observations: Observation[]
  /** Ids that pass the current filters; the rest are drawn faint. */
  visible: Set<string>
  selected: string | null
  window: [number, number] | null
  onWindow: (window: [number, number] | null) => void
  onSelect: (id: string) => void
}

const HEIGHT = 168
const RULER_Y = 20
const BAND_Y = 62
const BAND_H = 12
const DOT_Y = 112

const BRIDGES = new Set(["minor_bridge", "major_bridge", "rob", "flyover", "viaduct"])
const UNDERPASSES = new Set(["vup", "lvup", "svup", "pup", "cup", "underpass"])

const SEVERITY_FILL = {
  critical: "fill-critical",
  major: "fill-major",
  minor: "fill-minor",
  advisory: "fill-advisory",
} as const

/**
 * The corridor as a strip plan. Lines that cross the road come from the map;
 * marks on the road come from the DPR. A map line with no mark on the road is
 * the kind of gap the ground checks report.
 */
export function CorridorStrip({ start, end, crossings, entities, observations, visible, selected, window: picked, onWindow, onSelect }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const svg = useRef<SVGSVGElement | null>(null)
  const [drag, setDrag] = useState<[number, number] | null>(null)

  const wide = width >= 720
  const left = wide ? 128 : 12
  const right = 14
  const span = Math.max(1, end - start)
  const x = (metres: number) => left + ((metres - start) / span) * (width - left - right)
  const toChainage = (px: number) => start + ((px - left) / (width - left - right)) * span

  const ticks = useMemo(() => {
    const step = span > 80000 ? 10000 : span > 30000 ? 5000 : span > 8000 ? 1000 : 500
    const out: number[] = []
    for (let c = Math.ceil(start / step) * step; c <= end; c += step) out.push(c)
    return { step, marks: out }
  }, [start, end, span])

  const dots = useMemo(() => {
    const placed: { o: Observation; cx: number; level: number }[] = []
    const located = observations
      .filter((o) => o.chainage !== null && o.chainage >= start && o.chainage <= end)
      .sort((a, b) => (a.chainage as number) - (b.chainage as number))
    for (const o of located) {
      const cx = x(o.chainage as number)
      const last = placed.at(-1)
      const level = last && cx - last.cx < 9 ? last.level + 1 : 0
      placed.push({ o, cx: level > 0 && last ? last.cx : cx, level })
    }
    return placed
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [observations, start, end, width])

  const unlocated = observations.filter((o) => o.chainage === null).length
  const outside = observations.filter((o) => o.chainage !== null && (o.chainage < start || o.chainage > end)).length
  const proposed = entities.filter((e) => e.scope === "proposed" && e.chainage !== null)

  function pointer(event: React.PointerEvent<SVGSVGElement>) {
    const box = svg.current?.getBoundingClientRect()
    return Math.min(width - right, Math.max(left, event.clientX - (box?.left ?? 0)))
  }

  function down(event: React.PointerEvent<SVGSVGElement>) {
    if ((event.target as Element).closest("[data-dot]")) return
    event.currentTarget.setPointerCapture(event.pointerId)
    const at = pointer(event)
    setDrag([at, at])
  }

  function move(event: React.PointerEvent<SVGSVGElement>) {
    if (drag) setDrag([drag[0], pointer(event)])
  }

  function up() {
    if (!drag) return
    const [a, b] = drag[0] < drag[1] ? drag : [drag[1], drag[0]]
    setDrag(null)
    if (b - a < 5) onWindow(null)
    else onWindow([Math.round(toChainage(a)), Math.round(toChainage(b))])
  }

  const shown = drag
    ? ([Math.min(drag[0], drag[1]), Math.max(drag[0], drag[1])] as const)
    : picked
      ? ([x(picked[0]), x(picked[1])] as const)
      : null

  const label = (text: string, y: number) =>
    wide && (
      <text x={left - 14} y={y} textAnchor="end" dominantBaseline="middle" className="fill-muted-foreground text-[11px]">
        {text}
      </text>
    )

  return (
    <section aria-label="Corridor strip" className="min-w-0 overflow-hidden rounded-lg border bg-sheet">
      <div ref={ref} className="w-full">
        <svg
          ref={svg}
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={`Corridor from chainage ${chainage(start)} to ${chainage(end)} with ${crossings.length} map crossings, ${proposed.length} proposed structures and ${dots.length} located observations`}
          className="block touch-pan-y select-none"
          style={{ cursor: "crosshair" }}
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={() => setDrag(null)}
        >
          {label("Chainage, km", RULER_Y)}
          {label("Map lines, DPR marks", BAND_Y + BAND_H / 2)}
          {label("Observations", DOT_Y + 4)}

          {shown && (
            <rect x={shown[0]} y={4} width={Math.max(1, shown[1] - shown[0])} height={HEIGHT - 8} rx={3} className="fill-primary/10 stroke-primary/50" />
          )}

          {/* Ruler */}
          <line x1={left} x2={width - right} y1={RULER_Y + 10} y2={RULER_Y + 10} className="stroke-border" />
          {ticks.marks.map((c) => (
            <g key={c}>
              <line x1={x(c)} x2={x(c)} y1={RULER_Y + 5} y2={RULER_Y + 10} className="stroke-muted-foreground/60" />
              {(c / ticks.step) % (width < 520 ? 2 : 1) === 0 && (
                <text x={x(c)} y={RULER_Y - 1} textAnchor="middle" className="fill-muted-foreground text-[11px]">
                  {c / 1000}
                </text>
              )}
            </g>
          ))}

          {/* Lines on the map that cross the alignment */}
          {crossings.map((c) => {
            const cx = x(c.chainage)
            const missing = c.status === "missing"
            const water = c.kind === "waterway"
            const rail = c.kind === "railway"
            return (
              <g key={c.feature_id + c.chainage}>
                <title>
                  {`${c.name || c.ref || c.subtype} (${c.kind}) at ${chainage(c.chainage)}: ${missing ? "no structure in the DPR" : c.status === "provided" ? c.matched : "not checked"}`}
                </title>
                <line
                  x1={cx}
                  x2={cx}
                  y1={water ? BAND_Y - 22 : BAND_Y - 14}
                  y2={water ? BAND_Y + BAND_H + 22 : BAND_Y + BAND_H + 14}
                  strokeWidth={water ? 2.25 : 1.25}
                  strokeDasharray={rail ? "3 2" : undefined}
                  className={cn(missing ? "stroke-critical" : water ? "stroke-water" : rail ? "stroke-foreground" : "stroke-muted-foreground/55")}
                />
              </g>
            )
          })}

          {/* The road */}
          <rect x={left} y={BAND_Y} width={width - left - right} height={BAND_H} rx={2} className="fill-foreground" />
          <line
            x1={left + 4}
            x2={width - right - 4}
            y1={BAND_Y + BAND_H / 2}
            y2={BAND_Y + BAND_H / 2}
            strokeDasharray="7 7"
            strokeWidth={1.25}
            className="stroke-stone"
          />

          {/* Structures the DPR proposes */}
          {proposed.map((e) => {
            const cx = x(e.chainage as number)
            const title = <title>{`${e.label} at ${chainage(e.chainage)} (in the DPR)`}</title>
            if (BRIDGES.has(e.type)) {
              const w = e.type === "major_bridge" ? 8 : 5
              return (
                <rect key={e.id} x={cx - w / 2} y={BAND_Y - 2} width={w} height={BAND_H + 4} rx={1} className="fill-sheet stroke-foreground">
                  {title}
                </rect>
              )
            }
            if (UNDERPASSES.has(e.type)) {
              return (
                <rect key={e.id} x={cx - 2.5} y={BAND_Y + 2.5} width={5} height={BAND_H - 5} className="fill-stone">
                  {title}
                </rect>
              )
            }
            return (
              <line key={e.id} x1={cx} x2={cx} y1={BAND_Y + BAND_H} y2={BAND_Y + BAND_H + 5} strokeWidth={1.5} className="stroke-foreground/70">
                {title}
              </line>
            )
          })}

          {/* Crossings the DPR does not provide for */}
          {crossings
            .filter((c) => c.status === "missing")
            .map((c) => (
              <circle
                key={`ring-${c.feature_id}-${c.chainage}`}
                cx={x(c.chainage)}
                cy={BAND_Y + BAND_H / 2}
                r={10}
                fill="none"
                strokeWidth={2}
                className="stroke-critical"
              />
            ))}

          {/* Observations */}
          {dots.map(({ o, cx, level }) => {
            const active = o.id === selected
            return (
              <g key={o.id} data-dot className="cursor-pointer" onClick={() => onSelect(o.id)}>
                <title>{`${SEVERITY_LABEL[o.severity]} at ${chainage(o.chainage)}: ${o.title}`}</title>
                {active && <circle cx={cx} cy={DOT_Y + level * 9 + 4} r={7.5} fill="none" strokeWidth={1.75} className="stroke-foreground" />}
                <circle
                  cx={cx}
                  cy={DOT_Y + level * 9 + 4}
                  r={3.75}
                  className={cn(SEVERITY_FILL[o.severity], !visible.has(o.id) && "opacity-20")}
                />
              </g>
            )
          })}
        </svg>
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 border-t px-3 py-2 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-3.5 w-0.5 bg-water" /> Watercourse on the map
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-3 w-px bg-muted-foreground/70" /> Road on the map
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-3.5 w-1.5 rounded-[1px] border border-foreground bg-sheet" /> Bridge in the DPR
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block size-3 rounded-full border-2 border-critical" /> Crossing with no structure
        </span>
        <span className="ml-auto flex items-center gap-2">
          {picked ? (
            <>
              <span className="text-foreground">
                {chainage(picked[0])} to {chainage(picked[1])}
              </span>
              <Button variant="ghost" size="xs" onClick={() => onWindow(null)}>
                <XIcon data-icon="inline-start" />
                Clear stretch
              </Button>
            </>
          ) : (
            <span>Drag along the strip to pick a stretch{unlocated > 0 ? `. ${count(unlocated, "observation")} ${unlocated === 1 ? "has" : "have"} no chainage` : ""}
              {outside > 0 ? `. ${count(outside, "observation")} ${outside === 1 ? "lies" : "lie"} outside the project limits` : ""}.</span>
          )}
        </span>
      </div>
    </section>
  )
}
