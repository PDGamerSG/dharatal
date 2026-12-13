import { useEffect, useState, type ReactNode } from "react"
import { Link } from "react-router"
import {
  ArrowRightIcon,
  BookOpenCheckIcon,
  CheckIcon,
  CornerDownRightIcon,
  FileStackIcon,
  FileTextIcon,
  GitCompareArrowsIcon,
  LandmarkIcon,
  MapPinnedIcon,
  PauseIcon,
  PlayIcon,
  ScaleIcon,
  ScrollTextIcon,
  XIcon,
} from "lucide-react"

import { SeverityBadge } from "@/components/marks"
import type { Observation, ReviewResult } from "@/lib/api"
import { chainage, crore } from "@/lib/format"
import { cn } from "@/lib/utils"

interface Step {
  key: string
  icon: typeof FileStackIcon
  title: string
  text: string
  panel: ReactNode
}

function pick(result: ReviewResult | undefined, test: (o: Observation) => boolean): Observation | undefined {
  return result?.observations.filter(test).sort((a, b) => (a.severity === "critical" ? -1 : 0) - (b.severity === "critical" ? -1 : 0))[0]
}

function DocChip({ name, page }: { name: string | null; page: number | null }) {
  return (
    <span className="inline-flex max-w-full items-center gap-1.5 rounded-md border bg-background px-2 py-1 font-mono text-[11px] text-muted-foreground">
      <FileTextIcon className="size-3 shrink-0" />
      <span className="truncate" title={name ?? undefined}>
        {name ?? "Open map"}
      </span>
      {page ? <span className="shrink-0">· p. {page}</span> : null}
    </span>
  )
}

const FORMAT_TONE: Record<string, string> = {
  pdf: "bg-critical/10 text-critical",
  xlsx: "bg-settled/10 text-settled",
  xls: "bg-settled/10 text-settled",
  kml: "bg-water/10 text-water",
  kmz: "bg-water/10 text-water",
}

function extent(d: ReviewResult["documents"][number]): string {
  if (d.sheets.length) return `${d.sheets.length} ${d.sheets.length === 1 ? "sheet" : "sheets"}`
  if (d.pages) return `${d.pages} ${d.pages === 1 ? "page" : "pages"}`
  return d.records ? `${d.records} rows` : "geometry"
}

function Volumes({ result }: { result?: ReviewResult }) {
  const docs = result?.documents ?? []
  const c = result?.coverage
  if (!docs.length) return <Placeholder />
  return (
    <div className="flex flex-col gap-4">
      <ul className="grid gap-2 sm:grid-cols-2">
        {docs.map((d) => {
          const ext = (d.format || d.name.split(".").pop() || "").toLowerCase()
          // "Schedule A (Site of the Project).pdf" is already its kind; say only how long it is.
          const redundant = d.name.toLowerCase().startsWith(d.kind_label.toLowerCase().slice(0, 10))
          return (
            <li key={d.id} className="flex min-w-0 items-center gap-3 rounded-lg border bg-background px-3 py-2.5">
              <span
                className={cn(
                  "flex h-9 w-10 shrink-0 items-center justify-center rounded-md font-mono text-[10px] font-semibold uppercase",
                  FORMAT_TONE[ext] ?? "bg-muted text-muted-foreground",
                )}
              >
                {ext || "doc"}
              </span>
              <span className="flex min-w-0 flex-col">
                <span className="truncate text-sm font-medium" title={d.name}>
                  {d.name.replace(/\.[a-z0-9]+$/i, "")}
                </span>
                <span className="truncate text-xs text-muted-foreground" title={d.kind_label}>
                  {redundant ? extent(d) : `${d.kind_label} · ${extent(d)}`}
                </span>
              </span>
            </li>
          )
        })}
      </ul>
      {c && (
        <div className="grid grid-cols-3 gap-2 text-center">
          {[
            [c.files, "files read"],
            [`${c.tables_understood}/${c.tables}`, "tables understood"],
            [c.records, "rows rebuilt"],
          ].map(([n, label]) => (
            <div key={label} className="rounded-lg border bg-background py-2.5">
              <div className="font-mono text-lg font-semibold">{n}</div>
              <div className="text-[11px] text-muted-foreground">{label}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function Conflict({ o }: { o?: Observation }) {
  if (!o) return <Placeholder />
  const [a, b] = o.evidence
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-start gap-2">
        <SeverityBadge severity={o.severity} />
        <p className="text-sm font-medium">{o.title}</p>
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        {[a, b].filter(Boolean).map((e, i) => (
          <div key={i} className="flex min-w-0 flex-col gap-2 rounded-lg border bg-background p-3">
            <span className="eyebrow">{i === 0 ? "One volume says" : "Another volume says"}</span>
            <span className="text-sm">{e.label}</span>
            {e.value && <code className="truncate rounded bg-muted px-1.5 py-1 font-mono text-[11px]" title={e.value}>{e.value}</code>}
            <DocChip name={e.doc_name} page={e.page} />
          </div>
        ))}
      </div>
    </div>
  )
}

function Clause({ o }: { o?: Observation }) {
  if (!o) return <Placeholder />
  const e = o.evidence[0]
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-start gap-2">
        <SeverityBadge severity={o.severity} />
        <p className="text-sm font-medium">{o.title}</p>
      </div>
      <div className="grid items-stretch gap-2 sm:grid-cols-[1fr_auto_1fr]">
        <div className="flex min-w-0 flex-col gap-1 rounded-lg border bg-background p-3">
          <span className="eyebrow">In the DPR</span>
          <span className="font-mono text-2xl font-semibold text-critical">{e?.value ?? "–"}</span>
          <DocChip name={e?.doc_name ?? null} page={e?.page ?? null} />
        </div>
        <div className="flex items-center justify-center text-muted-foreground">
          <ScaleIcon className="size-5" />
        </div>
        <div className="flex min-w-0 flex-col gap-1 rounded-lg border bg-background p-3">
          <span className="eyebrow">The code</span>
          <span className="text-sm font-medium">{o.requirement.ref}</span>
          {o.requirement.text && <span className="line-clamp-3 text-xs text-muted-foreground">{o.requirement.text}</span>}
        </div>
      </div>
    </div>
  )
}

function Ground({ o }: { o?: Observation }) {
  if (!o) return <Placeholder />
  const cost = o.cost
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-start gap-2">
        <SeverityBadge severity={o.severity} />
        <p className="text-sm font-medium">{o.title}</p>
      </div>
      <div className="relative h-36 overflow-hidden rounded-lg border bg-[linear-gradient(135deg,color-mix(in_oklch,var(--settled)_10%,var(--background)),var(--background))]">
        <svg viewBox="0 0 400 140" className="absolute inset-0 size-full" aria-hidden="true">
          <path d="M0 95 C 80 80, 140 110, 220 85 S 340 60, 400 70" className="fill-none stroke-foreground" strokeWidth="5" strokeLinecap="round" />
          <path d="M235 0 C 225 40, 250 70, 228 140" className="fill-none stroke-water" strokeWidth="4" strokeDasharray="0" opacity="0.8" />
          <circle cx="231" cy="83" r="11" className="fill-none stroke-critical" strokeWidth="3" />
          <circle cx="300" cy="72" r="5" className="fill-settled" />
        </svg>
        <span className="absolute top-2 left-2 rounded bg-background/90 px-1.5 py-0.5 font-mono text-[11px]">km {chainage(o.chainage)}</span>
        <span className="absolute right-2 bottom-2 rounded bg-background/90 px-1.5 py-0.5 text-[11px] text-muted-foreground">river · no structure</span>
      </div>
      {cost && (
        <p className="text-sm">
          Added during construction, it would cost <strong className="font-mono">{crore(cost.low)}</strong>
          {cost.high !== cost.low && (
            <>
              {" "}
              to <strong className="font-mono">{crore(cost.high)}</strong>
            </>
          )}{" "}
          at the DPR's own rates.
        </p>
      )}
    </div>
  )
}

function Decide({ o }: { o?: Observation }) {
  if (!o) return <Placeholder />
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-2 rounded-lg border bg-background p-3">
        <span className="flex items-start gap-2">
          <SeverityBadge severity={o.severity} />
          <span className="text-sm font-medium">{o.title}</span>
        </span>
        <span className="flex items-start gap-1.5 text-xs text-muted-foreground">
          <CornerDownRightIcon className="mt-0.5 size-3 shrink-0" />
          {o.action}
        </span>
      </div>
      <div className="grid grid-cols-3 gap-2">
        <span className="flex items-center justify-center gap-1.5 rounded-lg border border-settled/40 bg-settled/10 py-2 text-sm font-medium text-settled">
          <CheckIcon className="size-4" /> Accept
        </span>
        <span className="flex items-center justify-center gap-1.5 rounded-lg border py-2 text-sm">
          <ArrowRightIcon className="size-4" /> Refer
        </span>
        <span className="flex items-center justify-center gap-1.5 rounded-lg border py-2 text-sm">
          <XIcon className="size-4" /> Reject
        </span>
      </div>
      <p className="text-xs text-muted-foreground">The officer decides. A rejection keeps its remark; every decision is signed and chained in the log.</p>
    </div>
  )
}

function Letter({ result }: { result?: ReviewResult }) {
  const nh = result?.project.nh_number ?? "753B"
  return (
    <div className="relative mx-auto w-full max-w-sm rounded-lg border bg-card p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col">
          <span className="font-mono text-[11px] text-muted-foreground">DPR/NH-{nh}/R1/01</span>
          <span className="text-sm font-semibold">Observations on the Detailed Project Report</span>
        </div>
        <LandmarkIcon className="size-5 shrink-0 text-primary" />
      </div>
      <div className="mt-4 flex flex-col gap-1.5">
        {[0.95, 0.8, 0.88, 0.6, 0.75].map((w, i) => (
          <span key={i} className="h-1.5 rounded bg-muted" style={{ width: `${w * 100}%` }} />
        ))}
      </div>
      <div className="mt-4 flex items-end justify-between gap-3">
        <span className="truncate font-mono text-[10px] text-muted-foreground">SHA-256 9f3c…e81a · entered in the log</span>
        <span className="shrink-0 font-[cursive] text-sm text-primary italic">signed</span>
      </div>
    </div>
  )
}

function Placeholder() {
  return <div className="h-40 rounded-lg border border-dashed" />
}

/** One DPR through Dharatal, step by step, with findings from the live demo review. */
export function Story({ result }: { result?: ReviewResult }) {
  const conflict = pick(result, (o) => o.category === "cross_document" && o.evidence.length >= 2 && o.chainage !== null)
  const clause = pick(result, (o) => o.category === "code" && !!o.requirement.ref && o.evidence[0]?.value !== null)
  const ground = pick(result, (o) => o.category === "ground" && !!o.cost)
  const decide = conflict ?? clause

  const steps: Step[] = [
    {
      key: "read",
      icon: FileStackIcon,
      title: "A DPR arrives in many volumes",
      text: "Main report, schedules, drawings, quantities and the estimate: Dharatal reads every page, sheet and table, and keeps where each value came from.",
      panel: <Volumes result={result} />,
    },
    {
      key: "compare",
      icon: GitCompareArrowsIcon,
      title: "The volumes are compared",
      text: "Every structure, length and quantity is traced across documents. When two volumes disagree, both pages are put side by side.",
      panel: <Conflict o={conflict} />,
    },
    {
      key: "code",
      icon: BookOpenCheckIcon,
      title: "The design is tested against the codes",
      text: "Radii, gradients, clearances, widths and layers are tested against IRC and MoRTH clauses, quoted by number.",
      panel: <Clause o={clause} />,
    },
    {
      key: "ground",
      icon: MapPinnedIcon,
      title: "The alignment is laid over the ground",
      text: "Rivers, railways, roads, forests and protected areas on the open map are checked against the DPR, and what is missing is priced.",
      panel: <Ground o={ground} />,
    },
    {
      key: "decide",
      icon: ScaleIcon,
      title: "The officer decides",
      text: "Each finding carries its evidence and a suggested action. Nothing goes out until an officer accepts it.",
      panel: <Decide o={decide} />,
    },
    {
      key: "letter",
      icon: ScrollTextIcon,
      title: "The letter goes out",
      text: "Accepted findings become a numbered observation letter and a register; the file's SHA-256 is entered in the decision log.",
      panel: <Letter result={result} />,
    },
  ]

  const [at, setAt] = useState(0)
  // On a phone the panel opens inside the list, so the tour waits for a tap instead of moving the page.
  const [playing, setPlaying] = useState(() => typeof window === "undefined" || window.matchMedia("(min-width: 1024px)").matches)
  const [hovered, setHovered] = useState(false)
  const [reduced] = useState(() => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches)

  useEffect(() => {
    if (!playing || hovered || reduced) return
    const timer = window.setTimeout(() => setAt((i) => (i + 1) % steps.length), 6500)
    return () => window.clearTimeout(timer)
  }, [at, playing, hovered, reduced, steps.length])

  const step = steps[at]

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]" onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}>
      <ol className="flex flex-col gap-1" aria-label="Steps">
        {steps.map((s, i) => (
          <li key={s.key}>
            <button
              type="button"
              onClick={() => {
                setAt(i)
                setPlaying(false)
              }}
              aria-current={i === at ? "step" : undefined}
              className={cn(
                "group relative flex w-full items-start gap-3 overflow-hidden rounded-xl px-4 py-3 text-left transition-colors",
                i === at ? "bg-card shadow-sm ring-1 ring-border" : "hover:bg-muted/60",
              )}
            >
              <span
                className={cn(
                  "mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg border",
                  i === at ? "border-primary bg-primary text-primary-foreground" : i < at ? "text-settled" : "text-muted-foreground",
                )}
              >
                <s.icon className="size-4" />
              </span>
              <span className="flex min-w-0 flex-col gap-0.5">
                <span className="flex items-baseline gap-2">
                  <span className="font-mono text-[11px] text-muted-foreground">0{i + 1}</span>
                  <span className="font-medium">{s.title}</span>
                </span>
                {i === at && <span className="text-sm/relaxed text-muted-foreground">{s.text}</span>}
              </span>
              {i === at && playing && !hovered && !reduced && (
                <span key={`bar-${at}`} className="absolute inset-x-0 bottom-0 h-0.5 origin-left animate-[story-progress_6.5s_linear] bg-primary/60" />
              )}
            </button>
            {i === at && (
              <div key={`m-${s.key}`} className="surface mt-2 p-4 animate-in fade-in duration-300 lg:hidden">
                {s.panel}
              </div>
            )}
          </li>
        ))}
        <li className="mt-2 flex items-center gap-3 px-4">
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
          >
            {playing ? <PauseIcon className="size-3.5" /> : <PlayIcon className="size-3.5" />}
            {playing ? "Pause the tour" : "Play the tour"}
          </button>
          <Link to="/dashboard" className="ml-auto inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
            Try it on the demo DPR <ArrowRightIcon className="size-3.5" />
          </Link>
        </li>
      </ol>
      <div className="surface relative hidden min-h-[22rem] flex-col gap-4 overflow-hidden p-5 sm:p-6 lg:flex">
        <div className="flex items-center justify-between gap-3">
          <span className="eyebrow">
            Step 0{at + 1} · {step.title}
          </span>
          {result && <span className="shrink-0 font-mono text-[11px] text-muted-foreground">live demo data</span>}
        </div>
        <div key={step.key} className="flex flex-1 flex-col justify-center animate-in fade-in slide-in-from-bottom-2 duration-500">
          {step.panel}
        </div>
      </div>
    </div>
  )
}
