import { useState } from "react"
import { Link, useNavigate } from "react-router"
import { toast } from "sonner"
import NumberFlow from "@number-flow/react"
import {
  ArrowRightIcon,
  BoxesIcon,
  CalculatorIcon,
  CheckCheckIcon,
  FileSearchIcon,
  FilesIcon,
  GaugeIcon,
  KanbanSquareIcon,
  LandmarkIcon,
  LanguagesIcon,
  LayoutDashboardIcon,
  MapIcon,
  MountainIcon,
  NetworkIcon,
  ScaleIcon,
  ScrollTextIcon,
  ServerCogIcon,
  ShieldCheckIcon,
  SparklesIcon,
} from "lucide-react"

import { ReviewPreview } from "@/components/home/preview"
import { Button, buttonVariants } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { useLoad } from "@/hooks/use-load"
import { useTitle } from "@/hooks/use-title"
import { api, type Project, type ReviewRow } from "@/lib/api"
import { crore } from "@/lib/format"
import { cn } from "@/lib/utils"

/** The newest project's first finished review (the submission as it came in), with its full result. */
async function loadShowcase(): Promise<{ project: Project; review: ReviewRow } | null> {
  const projects = await api.projects()
  for (const project of [...projects].sort((a, b) => b.created_at.localeCompare(a.created_at))) {
    const done = project.reviews.find((r) => r.status === "done")
    if (done) return { project, review: await api.review(done.id) }
  }
  return null
}

function DemoButton({ className }: { className?: string }) {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  async function load() {
    setBusy(true)
    try {
      const project = await api.demo()
      toast.success("Demo project loaded")
      navigate(project.reviews[0] ? `/reviews/${project.reviews[0].id}` : `/projects/${project.id}`)
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "The demo project was not loaded")
      setBusy(false)
    }
  }
  return (
    <Button size="lg" disabled={busy} onClick={load} className={className}>
      {busy && <Spinner data-icon="inline-start" />}
      {busy ? "Loading the demo" : "Load the demo DPR"}
    </Button>
  )
}

const CHECKS = [
  {
    icon: CalculatorIcon,
    title: "Rebuilds every figure",
    text: "Bills of quantities, abstracts and cost estimates are recomputed line by line. Totals that do not add up, repeated rows and wrong rates are flagged with the rupee effect.",
  },
  {
    icon: FilesIcon,
    title: "Reads across documents",
    text: "The same bridge, culvert or junction is traced through the main report, drawings and schedules. When two volumes disagree, both pages are shown side by side.",
  },
  {
    icon: ScaleIcon,
    title: "Tests the codes",
    text: "Radii, gradients, superelevation, lane and shoulder widths and pavement layers are tested against IRC and MoRTH clauses, each quoted with its clause number.",
  },
  {
    icon: MountainIcon,
    title: "Checks the ground",
    text: "The alignment is laid over the open map. Rivers, railways and roads crossed without a structure, and forest or protected land without a clearance, are found and costed.",
  },
  {
    icon: ScrollTextIcon,
    title: "Writes the letter",
    text: "Accepted findings become a numbered observation letter, a register and a site-visit sheet. Each issue is entered in a hash-chained decision log.",
  },
  {
    icon: LanguagesIcon,
    title: "Speaks Indian languages",
    text: "Findings are translated and read aloud in Indian languages with Sarvam AI, and officers can ask the review graph questions by voice.",
  },
]

const STEPS = [
  { title: "Read the volumes", text: "PDF, scanned pages, Excel and drawings are read; tables are recognised and every value keeps its page and cell." },
  { title: "Rebuild the figures", text: "Quantities, rates and totals are recomputed, and every structure is traced across documents." },
  { title: "Test the rule pack", text: "Design values are tested against IRC and MoRTH clauses for the terrain and lane count." },
  { title: "Lay it over the ground", text: "The alignment is checked against open-map rivers, railways, roads, forests and settlements." },
  { title: "Decide and issue", text: "The officer accepts, rejects or refers each finding; the letter and the register follow." },
]

const PAGES = [
  { to: "/dashboard", icon: LayoutDashboardIcon, title: "Dashboard", text: "One review explained: where the problems are, what kind, and what they cost." },
  { to: "/map", icon: MapIcon, title: "3D corridor map", text: "The alignment over real terrain, with every finding raised at its chainage." },
  { to: "/projects", icon: FileSearchIcon, title: "Review workbench", text: "Each finding with the page it came from, the clause, and the officer's decision." },
  { to: "/board", icon: KanbanSquareIcon, title: "Decision board", text: "Every open finding across projects, from review to decision." },
  { to: "/insights", icon: NetworkIcon, title: "Graph insights", text: "Findings carried over between submissions and repeated by consultants, from Neo4j." },
  { to: "/rules", icon: BoxesIcon, title: "Rule pack", text: "The IRC and MoRTH clauses the checks rely on, with their status." },
  { to: "/proof", icon: GaugeIcon, title: "Proof", text: "Seeded-error benchmark: what each check finds, and false alarms on clean data." },
  { to: "/services", icon: ServerCogIcon, title: "Services", text: "Live status of the language model, OCR and the review graph." },
]

export function HomePage() {
  useTitle("")
  const showcase = useLoad(loadShowcase, "showcase")
  const proof = useLoad(api.proof, "proof")
  const languages = useLoad(api.languages, "languages")

  const review = showcase.data?.review ?? null
  const result = review?.result
  const p = proof.data?.status === "done" ? proof.data : null
  const empty = showcase.data === null && !showcase.loading && !showcase.error

  const stats = [
    { value: result?.checks.length ?? p?.checks.length ?? 0, label: "checks on every DPR", suffix: "" },
    { value: p ? Math.round(p.recall * 100) : 0, label: p ? `of ${p.seeded_errors} seeded errors found` : "of seeded errors found", suffix: "%" },
    { value: p?.false_alarms_on_clean ?? 0, label: "false alarms on clean packages", suffix: "" },
    {
      value: p?.review_seconds ? Number(p.review_seconds[1].toFixed(1)) : result ? Number(result.duration_s.toFixed(1)) : 0,
      label: "seconds to review a package",
      suffix: " s",
    },
    { value: languages.data?.languages.length ?? 0, label: "Indian languages", suffix: "" },
  ]

  return (
    <div className="flex flex-col">
      {/* Hero */}
      <section className="relative overflow-hidden border-b">
        <div className="sheet-grid pointer-events-none absolute inset-0 [mask-image:radial-gradient(ellipse_at_top,black_30%,transparent_75%)]" />
        <div className="relative mx-auto grid w-full max-w-[1280px] items-center gap-12 px-4 pt-16 pb-20 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:pt-24 lg:pb-28">
          <div className="flex flex-col items-start gap-6">
            <Link
              to="/proof"
              className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1 text-xs text-muted-foreground shadow-xs transition-colors hover:text-foreground"
            >
              <span className="rounded-full bg-stone px-1.5 py-0.5 font-mono text-[10px] font-semibold text-stone-foreground">NHAI 8.0</span>
              Innovation Hackathon · automated DPR review
              <ArrowRightIcon className="size-3" />
            </Link>
            <h1 className="max-w-[16ch] text-4xl leading-[1.05] font-semibold tracking-[-0.035em] text-balance sm:text-5xl lg:text-6xl">
              Review a highway DPR in minutes, not months.
            </h1>
            <p className="max-w-[56ch] text-lg leading-relaxed text-muted-foreground">
              Dharatal reads every volume of a Detailed Project Report, rebuilds its figures, tests each design value against IRC and MoRTH
              clauses and lays the alignment over the real ground. Every finding points to the page it came from, and the officer decides.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              {empty ? (
                <DemoButton />
              ) : (
                <Link to="/dashboard" className={buttonVariants({ size: "lg" })}>
                  Open the live dashboard
                  <ArrowRightIcon data-icon="inline-end" />
                </Link>
              )}
              <Link to="/map" className={buttonVariants({ size: "lg", variant: "outline" })}>
                <MapIcon data-icon="inline-start" />
                See it in 3D
              </Link>
              {review && (
                <Link to={`/reviews/${review.id}`} className={cn(buttonVariants({ size: "lg", variant: "ghost" }))}>
                  Open the review
                </Link>
              )}
            </div>
            <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-muted-foreground">
              {["Evidence on every finding", "Officer stays in charge", "Hash-chained decision log"].map((item) => (
                <li key={item} className="flex items-center gap-1.5">
                  <CheckCheckIcon className="size-4 text-settled" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
          <div className="relative">
            <div className="absolute -inset-6 -z-10 rounded-[2rem] bg-gradient-to-br from-primary/10 via-transparent to-stone/20 blur-2xl" />
            {empty ? (
              <div className="surface flex flex-col items-start gap-3 p-6">
                <SparklesIcon className="size-5 text-primary" />
                <p className="font-semibold tracking-tight">No review yet</p>
                <p className="text-sm text-muted-foreground">Load the synthetic demo DPR to see a full review in about a minute.</p>
                <DemoButton />
              </div>
            ) : (
              <ReviewPreview review={review} />
            )}
          </div>
        </div>
      </section>

      {/* Figures */}
      <section aria-label="In figures" className="border-b bg-sheet">
        <dl className="mx-auto grid w-full max-w-[1280px] grid-cols-2 divide-x divide-y px-0 sm:grid-cols-3 md:divide-y-0 lg:grid-cols-5">
          {stats.map((s) => (
            <div key={s.label} className="flex flex-col gap-1 px-6 py-7">
              <dd className="font-mono text-3xl font-semibold tracking-tight">
                <NumberFlow value={s.value} suffix={s.suffix} />
              </dd>
              <dt className="text-sm text-muted-foreground">{s.label}</dt>
            </div>
          ))}
        </dl>
      </section>

      {/* The problem */}
      <section className="mx-auto grid w-full max-w-[1280px] gap-10 px-4 py-20 sm:px-6 lg:grid-cols-[1fr_1.2fr] lg:py-28">
        <div className="flex flex-col gap-4">
          <p className="eyebrow">The problem</p>
          <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">A DPR runs to thousands of pages. Errors hide between the volumes.</h2>
        </div>
        <div className="flex flex-col gap-5 text-lg leading-relaxed text-muted-foreground">
          <p>
            A highway Detailed Project Report spreads one design across a main report, drawings, schedules, quantities and an estimate.
            A bridge named in one volume is missing from another; a total is carried forward wrong; a curve is sharper than the code allows;
            a river is crossed with no culvert at all.
          </p>
          <p>
            These are found today by hand, late, or in construction, when every change costs more. Dharatal checks them all on day one and
            shows the officer exactly where to look.
          </p>
          {result && (
            <p className="rounded-xl border bg-card p-5 text-base text-foreground">
              In the demo DPR, Dharatal raised <strong className="font-semibold">{result.summary.total} observations</strong>
              {result.summary.by_severity.critical ? ` (${result.summary.by_severity.critical} critical)` : ""}
              {result.summary.omission_cost?.high
                ? `, and found crossings without a structure that would cost ${crore(result.summary.omission_cost.low)} to ${crore(result.summary.omission_cost.high)} if added during construction`
                : ""}
              , in {result.duration_s.toFixed(1)} seconds.
            </p>
          )}
        </div>
      </section>

      {/* What it checks */}
      <section className="border-y bg-sheet">
        <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-12 px-4 py-20 sm:px-6 lg:py-28">
          <div className="flex max-w-2xl flex-col gap-4">
            <p className="eyebrow">What it checks</p>
            <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">Six reviews in one pass, each with its evidence.</h2>
          </div>
          <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-3">
            {CHECKS.map((c) => (
              <div key={c.title} className="flex flex-col gap-3 bg-card p-7">
                <span className="flex size-10 items-center justify-center rounded-lg border bg-background">
                  <c.icon className="size-5 text-primary" />
                </span>
                <h3 className="text-lg font-semibold tracking-tight">{c.title}</h3>
                <p className="text-sm leading-relaxed text-muted-foreground">{c.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section className="mx-auto flex w-full max-w-[1280px] flex-col gap-12 px-4 py-20 sm:px-6 lg:py-28">
        <div className="flex max-w-2xl flex-col gap-4">
          <p className="eyebrow">How it works</p>
          <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">From upload to an issued letter.</h2>
        </div>
        <ol className="grid gap-4 md:grid-cols-5">
          {STEPS.map((step, i) => (
            <li key={step.title} className="relative flex flex-col gap-3 rounded-xl border bg-card p-5">
              <span className="font-mono text-xs text-muted-foreground">0{i + 1}</span>
              <h3 className="font-semibold tracking-tight">{step.title}</h3>
              <p className="text-sm leading-relaxed text-muted-foreground">{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Everything in the product */}
      <section className="border-y bg-sheet">
        <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-12 px-4 py-20 sm:px-6 lg:py-28">
          <div className="flex max-w-2xl flex-col gap-4">
            <p className="eyebrow">Inside Dharatal</p>
            <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">Everything an officer needs, on one site.</h2>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {PAGES.map((page) => (
              <Link key={page.to} to={page.to} className="surface group flex flex-col gap-3 p-5 transition-shadow hover:shadow-md">
                <span className="flex items-center justify-between">
                  <page.icon className="size-5 text-primary" />
                  <ArrowRightIcon className="size-4 -translate-x-1 text-muted-foreground opacity-0 transition-all group-hover:translate-x-0 group-hover:opacity-100" />
                </span>
                <h3 className="font-semibold tracking-tight">{page.title}</h3>
                <p className="text-sm leading-relaxed text-muted-foreground">{page.text}</p>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* Trust */}
      <section className="mx-auto grid w-full max-w-[1280px] gap-10 px-4 py-20 sm:px-6 lg:grid-cols-3 lg:py-28">
        {[
          { icon: FileSearchIcon, title: "Evidence, not opinions", text: "Every finding carries the document, page, table or cell it came from, and the clause it is tested against." },
          { icon: LandmarkIcon, title: "The officer decides", text: "Nothing is sent until an officer accepts it. Rejected and referred findings keep their remarks." },
          { icon: ShieldCheckIcon, title: "A record that holds", text: "Decisions and issued letters are entered in a SHA-256 chained log, so any later change shows." },
        ].map((item) => (
          <div key={item.title} className="flex flex-col gap-3">
            <item.icon className="size-6 text-primary" />
            <h3 className="text-lg font-semibold tracking-tight">{item.title}</h3>
            <p className="leading-relaxed text-muted-foreground">{item.text}</p>
          </div>
        ))}
      </section>

      {/* Call to action */}
      <section className="px-4 pb-20 sm:px-6">
        <div className="relative mx-auto flex w-full max-w-[1280px] flex-col items-start gap-6 overflow-hidden rounded-2xl bg-foreground px-8 py-14 text-background sm:px-12 lg:flex-row lg:items-center lg:justify-between">
          <div className="sheet-grid pointer-events-none absolute inset-0 opacity-10" />
          <div className="relative flex max-w-xl flex-col gap-3">
            <h2 className="text-3xl font-semibold tracking-tight text-balance">See a full review of the demo DPR.</h2>
            <p className="text-background/70">A synthetic DPR on the open-map centre line of NH-753B, reviewed with every check. No sign-in needed.</p>
          </div>
          <div className="relative flex flex-wrap gap-3">
            <Link to="/dashboard" className={cn(buttonVariants({ size: "lg" }), "bg-stone text-stone-foreground hover:bg-stone/90")}>
              Open the dashboard
              <ArrowRightIcon data-icon="inline-end" />
            </Link>
            <Link
              to="/map"
              className={cn(buttonVariants({ size: "lg", variant: "outline" }), "border-background/25 bg-transparent text-background hover:bg-background/10 hover:text-background")}
            >
              3D map
            </Link>
          </div>
        </div>
      </section>
    </div>
  )
}
