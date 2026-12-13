import { useState } from "react"
import { ChevronDownIcon, LayersIcon } from "lucide-react"

import { Checkbox } from "@/components/ui/checkbox"
import { ScrollArea } from "@/components/ui/scroll-area"
import type { Severity } from "@/lib/api"
import { chainage, count, SEVERITIES, SEVERITY_LABEL } from "@/lib/format"
import { cn } from "@/lib/utils"

import { COLOR, RANK, type Corridor } from "./geometry"
import type { Layers } from "./corridor-3d"

interface Props {
  corridor: Corridor
  severities: Severity[]
  onSeverities: (next: Severity[]) => void
  layers: Layers
  onLayers: (next: Layers) => void
  onPick: (observationId: string) => void
  hasAreas: boolean
}

const LAYER_LABEL: Record<keyof Layers, string> = {
  terrain: "Terrain and hillshade",
  crossings: "Crossings",
  areas: "Forest, protected and water areas",
}

export function MapPanel({ corridor, severities, onSeverities, layers, onLayers, onPick, hasAreas }: Props) {
  const [open, setOpen] = useState(() => typeof window === "undefined" || !window.matchMedia("(max-width: 640px)").matches)

  const tally = SEVERITIES.map((s) => ({ s, n: corridor.placed.filter((p) => p.observation.severity === s).length }))
  const top = [...corridor.placed]
    .filter((p) => severities.includes(p.observation.severity))
    .sort((a, b) => RANK[a.observation.severity] - RANK[b.observation.severity] || (a.observation.chainage ?? 0) - (b.observation.chainage ?? 0))
    .slice(0, 12)

  const toggle = (s: Severity) => onSeverities(severities.includes(s) ? severities.filter((x) => x !== s) : SEVERITIES.filter((x) => x === s || severities.includes(x)))

  return (
    <div className="surface pointer-events-auto absolute top-3 left-3 z-10 flex w-[min(320px,calc(100%-72px))] flex-col bg-card/95 backdrop-blur">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex items-center justify-between gap-2 rounded-xl px-4 py-3 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <span className="flex items-center gap-2 text-sm font-semibold">
          <LayersIcon className="size-4 text-muted-foreground" />
          Legend and layers
        </span>
        <ChevronDownIcon className={cn("size-4 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>

      {open && (
        <div className="flex flex-col gap-4 border-t px-4 pt-3 pb-4">
          <section className="flex flex-col gap-2">
            <h2 className="eyebrow">Findings as columns</h2>
            <div className="grid grid-cols-2 gap-1.5">
              {tally.map(({ s, n }) => {
                const on = severities.includes(s)
                return (
                  <button
                    key={s}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggle(s)}
                    className={cn(
                      "flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-xs outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                      on ? "bg-background" : "bg-muted/60 text-muted-foreground opacity-60",
                    )}
                  >
                    <span className="flex items-center gap-1.5">
                      <span className="size-2.5 rounded-[3px]" style={{ background: COLOR[s] }} />
                      {SEVERITY_LABEL[s]}
                    </span>
                    <span className="font-mono">{n}</span>
                  </button>
                )
              })}
            </div>
            <p className="text-xs leading-relaxed text-muted-foreground">
              Taller columns are more serious. Each stands beside the alignment at the finding's chainage.
              {corridor.skipped > 0 && ` ${count(corridor.skipped, "finding")} with no chainage (documents, totals) are not on the map.`}
            </p>
          </section>

          <section className="flex flex-col gap-1.5">
            <h2 className="eyebrow">On the ground</h2>
            <ul className="flex flex-col gap-1 text-xs text-muted-foreground">
              <li className="flex items-center gap-2">
                <span className="h-1 w-5 rounded-full" style={{ background: COLOR.primary }} />
                Proposed alignment, with kilometre stones
              </li>
              <li className="flex items-center gap-2">
                <span className="size-2.5 rounded-full border-2 border-white ring-1 ring-black/10" style={{ background: COLOR.critical }} />
                Crossing with no structure in the DPR
              </li>
              <li className="flex items-center gap-2">
                <span className="size-2.5 rounded-full" style={{ background: COLOR.settled }} />
                Crossing with a structure
              </li>
            </ul>
            <div className="mt-1 flex flex-col gap-1.5">
              {(Object.keys(LAYER_LABEL) as (keyof Layers)[])
                .filter((k) => k !== "areas" || hasAreas)
                .map((k) => (
                  <label key={k} className="flex cursor-pointer items-center gap-2 text-xs">
                    <Checkbox checked={layers[k]} onCheckedChange={(v) => onLayers({ ...layers, [k]: Boolean(v) })} />
                    {LAYER_LABEL[k]}
                  </label>
                ))}
            </div>
          </section>

          {top.length > 0 && (
            <section className="flex flex-col gap-1.5">
              <h2 className="eyebrow">Go to a finding</h2>
              <ScrollArea className="-mx-2 h-48">
                <ul className="flex flex-col px-2">
                  {top.map(({ observation: o }) => (
                    <li key={o.id}>
                      <button
                        type="button"
                        onClick={() => onPick(o.id)}
                        className="flex w-full items-start gap-2 rounded-md px-1.5 py-1.5 text-left text-xs outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
                      >
                        <span className="mt-1 size-2 shrink-0 rounded-[2px]" style={{ background: COLOR[o.severity] }} />
                        <span className="min-w-0 flex-1 leading-snug">
                          <span className="line-clamp-2">{o.title}</span>
                          <span className="font-mono text-[11px] text-muted-foreground">km {chainage(o.chainage)}</span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </ScrollArea>
            </section>
          )}
        </div>
      )}
    </div>
  )
}
