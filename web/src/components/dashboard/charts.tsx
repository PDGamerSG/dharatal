import { useMemo } from "react"
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts"

import { ChartContainer, ChartLegend, ChartLegendContent, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"
import type { Category, ReviewResult } from "@/lib/api"
import { CATEGORY_LABEL, SEVERITIES, SEVERITY_LABEL } from "@/lib/format"

const severityConfig = {
  critical: { label: SEVERITY_LABEL.critical, color: "var(--critical)" },
  major: { label: SEVERITY_LABEL.major, color: "var(--major)" },
  minor: { label: SEVERITY_LABEL.minor, color: "var(--minor)" },
  advisory: { label: SEVERITY_LABEL.advisory, color: "var(--advisory)" },
} satisfies ChartConfig

/** Observations along the road, binned by kilometre and stacked by severity. */
export function ChainageChart({ result }: { result: ReviewResult }) {
  const { rows, step, unplaced } = useMemo(() => {
    const start = result.alignment?.start_chainage ?? result.project.start_chainage_m ?? 0
    const placed = result.observations.filter((o) => o.chainage !== null)
    const end =
      result.alignment
        ? result.alignment.start_chainage + result.alignment.length_m
        : (result.project.end_chainage_m ?? Math.max(start + 1000, ...placed.map((o) => o.chainage as number)))
    const length = Math.max(1000, end - start)
    const step = length > 40000 ? 2000 : 1000
    const bins = Math.ceil(length / step)
    const rows = Array.from({ length: bins }, (_, i) => {
      const from = start + i * step
      return {
        km: `${Math.round(from / 1000)}`,
        label: `km ${Math.round(from / 1000)}–${Math.round((from + step) / 1000)}`,
        critical: 0,
        major: 0,
        minor: 0,
        advisory: 0,
      }
    })
    for (const o of placed) {
      const i = Math.min(bins - 1, Math.max(0, Math.floor(((o.chainage as number) - start) / step)))
      rows[i][o.severity] += 1
    }
    return { rows, step, unplaced: result.observations.length - placed.length }
  }, [result])

  return (
    <div className="surface p-4 sm:p-5">
      <ChartContainer config={severityConfig} className="aspect-auto h-64 w-full">
        <BarChart accessibilityLayer data={rows} margin={{ left: -16, right: 4, top: 8 }} barCategoryGap={2}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey="km" tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={18} tickFormatter={(v) => `${v}`} />
          <YAxis allowDecimals={false} tickLine={false} axisLine={false} width={40} />
          <ChartTooltip
            content={<ChartTooltipContent labelFormatter={(_, payload) => payload?.[0]?.payload?.label ?? ""} />}
          />
          <ChartLegend content={<ChartLegendContent />} itemSorter={(item) => SEVERITIES.indexOf(item.dataKey as (typeof SEVERITIES)[number])} />
          {SEVERITIES.map((s) => (
            <Bar key={s} dataKey={s} stackId="a" fill={`var(--color-${s})`} isAnimationActive={false} />
          ))}
        </BarChart>
      </ChartContainer>
      <p className="mt-3 text-xs text-muted-foreground">
        Kilometre along the design chainage, {step / 1000} km per bar.
        {unplaced > 0 && ` ${unplaced} observations concern the whole report and have no chainage, so they are not drawn.`}
      </p>
    </div>
  )
}

export const CATEGORY_PLAIN: Record<Category, string> = {
  arithmetic: "Totals, quantities and amounts that do not add up when the engine recomputes them.",
  cross_document: "The same item stated differently in two documents, such as a bridge length in the report and the drawings.",
  code: "Design values tested against IRC and MoRTH clauses in the rule pack, such as curve radii and superelevation.",
  completeness: "Documents, chapters or annexures that a DPR must contain and this one does not.",
  ground: "The alignment laid over the open map: rivers, railways and roads crossed without a structure, forests and protected areas.",
}

const ORDER: Category[] = ["arithmetic", "cross_document", "code", "completeness", "ground"]

/** One bar per kind of check, with what that kind means. */
export function CategoryBars({ result }: { result: ReviewResult }) {
  const by = result.summary.by_category
  const max = Math.max(1, ...ORDER.map((c) => by[c] ?? 0))
  return (
    <ul className="surface divide-y">
      {ORDER.map((c) => {
        const n = by[c] ?? 0
        const sev = SEVERITIES.map((s) => ({ s, n: result.observations.filter((o) => o.category === c && o.severity === s).length }))
        return (
          <li key={c} className="grid gap-3 p-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)] sm:items-center sm:gap-8 sm:px-5">
            <div className="flex min-w-0 flex-col gap-1">
              <span className="flex items-baseline gap-2">
                <span className="font-medium">{CATEGORY_LABEL[c]}</span>
                <span className="font-mono text-sm text-muted-foreground tabular-nums">{n}</span>
              </span>
              <span className="text-xs/relaxed text-muted-foreground">{CATEGORY_PLAIN[c]}</span>
            </div>
            <div className="flex h-3 w-full overflow-hidden rounded-full bg-muted" style={{ maxWidth: "100%" }}>
              <div className="flex h-full" style={{ width: `${(n / max) * 100}%` }}>
                {sev.map(({ s, n: k }) =>
                  k ? (
                    <span
                      key={s}
                      title={`${k} ${SEVERITY_LABEL[s].toLowerCase()}`}
                      style={{ width: `${(k / Math.max(1, n)) * 100}%` }}
                      className={
                        s === "critical" ? "bg-critical" : s === "major" ? "bg-major" : s === "minor" ? "bg-minor" : "bg-advisory"
                      }
                    />
                  ) : null,
                )}
              </div>
            </div>
          </li>
        )
      })}
    </ul>
  )
}
