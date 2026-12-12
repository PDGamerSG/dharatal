import { useMemo, useRef, useState } from "react"
import { InteractiveNvlWrapper } from "@neo4j-nvl/react"
import type { NVL, Node, Relationship } from "@neo4j-nvl/base"
import { WaypointsIcon } from "lucide-react"

import { SeverityDot } from "@/components/marks"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useLoad } from "@/hooks/use-load"
import { api, type GraphNode, type ReviewGraph } from "@/lib/api"
import { chainage, count } from "@/lib/format"
import { cn } from "@/lib/utils"

/** A CSS colour token as rgb(), which the canvas renderer draws reliably. */
function tokenColor(name: string, fallback: string): string {
  if (typeof document === "undefined") return fallback
  const probe = document.createElement("span")
  probe.style.color = `var(${name})`
  document.body.appendChild(probe)
  const value = getComputedStyle(probe).color
  probe.remove()
  const canvas = document.createElement("canvas")
  canvas.width = canvas.height = 1
  const ctx = canvas.getContext("2d")
  if (!ctx || !value) return fallback
  ctx.fillStyle = value
  ctx.fillRect(0, 0, 1, 1)
  const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data
  return `rgb(${r}, ${g}, ${b})`
}

const LEGEND = [
  { type: "document", label: "Document" },
  { type: "finding", label: "Finding (colour by severity)" },
  { type: "check", label: "Check" },
  { type: "structure", label: "Structure" },
] as const

function useColors() {
  return useMemo(
    () => ({
      document: tokenColor("--primary", "#1f6b52"),
      check: tokenColor("--muted-foreground", "#5b6b73"),
      structure: tokenColor("--stone", "#e2c13a"),
      critical: tokenColor("--critical", "#c0392b"),
      major: tokenColor("--major", "#d9822b"),
      minor: tokenColor("--minor", "#3d6fb6"),
      advisory: tokenColor("--advisory", "#8a969c"),
      edge: tokenColor("--border", "#c9d3d1"),
    }),
    [],
  )
}

function toNvl(network: ReviewGraph["network"], colors: ReturnType<typeof useColors>) {
  const size = { document: 34, finding: 18, check: 24, structure: 22 }
  const nodes: Node[] = network.nodes.map((n) => ({
    id: n.id,
    caption: n.type === "finding" ? "" : n.type === "structure" && n.chainage != null ? `${n.label} ${chainage(n.chainage)}` : n.label,
    size: size[n.type],
    color: n.type === "finding" ? colors[n.severity ?? "advisory"] : colors[n.type],
  }))
  const rels: Relationship[] = network.edges.map((e, i) => ({
    id: `e${i}`,
    from: e.from,
    to: e.to,
    color: colors.edge,
    width: e.type === "CITES" ? 1.5 : 1,
  }))
  return { nodes, rels }
}

interface Props {
  reviewId: string
  onOpenObservation: (id: string) => void
}

export function Links({ reviewId, onOpenObservation }: Props) {
  const { data, error, loading } = useLoad(() => api.reviewGraph(reviewId), `graph:${reviewId}`)
  const [picked, setPicked] = useState<GraphNode | null>(null)
  const [structure, setStructure] = useState<string | null>(null)
  const colors = useColors()
  const nvl = useRef<NVL>(null)
  const graph = useMemo(() => (data ? toNvl(data.network, colors) : null), [data, colors])
  const byId = useMemo(() => new Map((data?.network.nodes ?? []).map((n) => [n.id, n])), [data])

  if (error) {
    return (
      <Alert>
        <AlertTitle>The review graph is not available</AlertTitle>
        <AlertDescription>{error} The review itself is not affected.</AlertDescription>
      </Alert>
    )
  }
  if (loading || !data || !graph) return <Skeleton className="h-[520px]" />
  if (!data.network.nodes.length) {
    return (
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <WaypointsIcon />
          </EmptyMedia>
          <EmptyTitle>Nothing in the graph for this review yet</EmptyTitle>
          <EmptyDescription>Rebuild the graph from the Insights page.</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  function pick(id: string) {
    const node = byId.get(id) ?? null
    setPicked(node)
    if (node?.type === "structure") setStructure(node.ref)
  }

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
      <section className="flex flex-col gap-2">
        <div className="relative h-[520px] overflow-hidden rounded-lg border bg-sheet" data-testid="review-graph">
          <InteractiveNvlWrapper
            ref={nvl}
            nvlCallbacks={{ onLayoutDone: () => nvl.current?.fit([]) }}
            nodes={graph.nodes}
            rels={graph.rels}
            nvlOptions={{ initialZoom: 0.8, renderer: "canvas", disableTelemetry: true, layout: "forceDirected" }}
            interactionOptions={{ selectOnClick: true }}
            mouseEventCallbacks={{
              onNodeClick: (node) => pick(node.id),
              onCanvasClick: () => setPicked(null),
              onZoomAndPan: true,
              onPan: true,
              onDrag: true,
            }}
          />
          <ul className="pointer-events-none absolute top-2 left-2 flex flex-col gap-1 rounded-md border bg-sheet/90 px-2 py-1.5 text-xs">
            {LEGEND.map((l) => (
              <li key={l.type} className="flex items-center gap-1.5">
                <span className="size-2.5 rounded-full" style={{ background: l.type === "finding" ? colors.major : colors[l.type] }} />
                {l.label}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-muted-foreground">
          Findings, the documents they cite, the checks they fail and the structures they concern, from the Neo4j review graph. Drag to
          move, scroll to zoom, click a node.
        </p>
        {picked && (
          <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted px-3 py-2 text-sm">
            <Badge variant="outline">{picked.type}</Badge>
            {picked.severity && <SeverityDot severity={picked.severity} />}
            <span className="min-w-0 flex-1">{picked.label}</span>
            {picked.type === "finding" && (
              <button type="button" className="text-sm font-medium underline underline-offset-2" onClick={() => onOpenObservation(picked.ref)}>
                Open the observation
              </button>
            )}
          </div>
        )}
      </section>

      <aside className="flex flex-col gap-4">
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">Where the findings are</h3>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Document</TableHead>
                <TableHead className="text-right">Findings</TableHead>
                <TableHead className="text-right">Critical or major</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.documents.map((d) => (
                <TableRow key={d.doc_id}>
                  <TableCell className="max-w-56 truncate" title={d.name}>
                    {d.name}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{d.findings}</TableCell>
                  <TableCell className="text-right tabular-nums">{d.serious}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </section>

        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">Structures with findings</h3>
          <ul className="divide-y rounded-lg border bg-sheet">
            {data.structures.map((s) => (
              <li key={s.entity_id}>
                <button
                  type="button"
                  onClick={() => setStructure(s.entity_id)}
                  aria-pressed={structure === s.entity_id}
                  className={cn(
                    "flex w-full items-baseline justify-between gap-2 px-2.5 py-2 text-left text-sm outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50",
                    structure === s.entity_id && "bg-muted",
                  )}
                >
                  <span>
                    {s.label}
                    {s.chainage != null && <span className="text-muted-foreground"> at {chainage(s.chainage)}</span>}
                  </span>
                  <span className="text-xs text-muted-foreground tabular-nums">
                    {count(s.findings, "finding")}, {count(s.documents, "list")}
                  </span>
                </button>
              </li>
            ))}
            {data.structures.length === 0 && <li className="px-2.5 py-2 text-sm text-muted-foreground">None</li>}
          </ul>
        </section>

        {structure && <Trace key={structure} reviewId={reviewId} entityId={structure} onOpenObservation={onOpenObservation} />}
      </aside>
    </div>
  )
}

function Trace({ reviewId, entityId, onOpenObservation }: { reviewId: string; entityId: string; onOpenObservation: (id: string) => void }) {
  const { data, error } = useLoad(() => api.structure(reviewId, entityId), `structure:${reviewId}:${entityId}`)
  if (error) return <p className="text-sm text-muted-foreground">{error}</p>
  if (!data) return <Skeleton className="h-40" />
  return (
    <section className="flex flex-col gap-2 rounded-lg border bg-sheet p-3" aria-label="Structure trace">
      <h3 className="text-sm font-semibold">
        {data.label}
        {data.chainage != null && ` at ${chainage(data.chainage)}`}
      </h3>
      <div className="flex flex-col gap-1">
        <span className="text-xs text-muted-foreground">Listed in</span>
        <ul className="flex flex-col gap-0.5 text-sm">
          {data.listed.map((l, i) => (
            <li key={i}>
              {l.name}
              <span className="text-muted-foreground">
                {l.page ? `, page ${l.page}` : ""}
                {l.sheet ? `, sheet ${l.sheet}` : ""}
                {l.span ? `, ${l.span}` : ""}
                {l.chainage != null ? `, at ${chainage(l.chainage)}` : ""}
              </span>
            </li>
          ))}
        </ul>
      </div>
      {data.crossings.length > 0 && (
        <div className="flex flex-col gap-1">
          <span className="text-xs text-muted-foreground">Carries the road over</span>
          <ul className="text-sm">
            {data.crossings.map((c, i) => (
              <li key={i}>
                {c.name || c.subtype} ({c.kind}) at {chainage(c.chainage)}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex flex-col gap-1">
        <span className="text-xs text-muted-foreground">Findings about it</span>
        <ul className="flex flex-col gap-1">
          {data.findings.map((f) => (
            <li key={f.id}>
              <button type="button" className="flex items-start gap-2 text-left text-sm hover:underline" onClick={() => onOpenObservation(f.id)}>
                <SeverityDot severity={f.severity} className="mt-1.5" />
                {f.title}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
