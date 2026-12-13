import { useState } from "react"
import { Link, useNavigate } from "react-router"
import { toast } from "sonner"
import NumberFlow from "@number-flow/react"
import {
  ArrowRightIcon,
  BanIcon,
  BuildingIcon,
  CalculatorIcon,
  ClipboardCheckIcon,
  HardHatIcon,
  UserCheckIcon,
  CheckCheckIcon,
  FileSearchIcon,
  FilesIcon,
  LandmarkIcon,
  LanguagesIcon,
  MapIcon,
  MountainIcon,
  ScaleIcon,
  ScrollTextIcon,
  ShieldCheckIcon,
  SparklesIcon,
} from "lucide-react"

import { ReviewPreview } from "@/components/home/preview"
import { Story } from "@/components/home/story"
import { Button, buttonVariants } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { useLoad } from "@/hooks/use-load"
import { useTitle } from "@/hooks/use-title"
import { api, type Project, type ReviewRow } from "@/lib/api"
import { crore } from "@/lib/format"
import { cn } from "@/lib/utils"

/** The newest project's first finished review (the submission as it came in), with its full result. */
async function loadShowcase(): Promise<{
  project: Project
  review: ReviewRow
} | null> {
  const projects = await api.projects()
  const demo = (p: Project) => Number(p.name.startsWith("Demo:"))
  for (const project of [...projects].sort(
    (a, b) => demo(b) - demo(a) || b.created_at.localeCompare(a.created_at)
  )) {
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
      navigate(
        project.reviews[0]
          ? `/reviews/${project.reviews[0].id}`
          : `/projects/${project.id}`
      )
    } catch (cause) {
      toast.error(
        cause instanceof Error
          ? cause.message
          : "The demo project was not loaded"
      )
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

const MISSION = [
  {
    goal: "Catch errors before sanction",
    today:
      "Mismatches, wrong totals and missing structures surface late: at tender, or on site as a change of scope.",
    dharatal:
      "Every volume is checked on the day it arrives, and each finding says what it would cost if left in.",
  },
  {
    goal: "Make every observation defensible",
    today:
      "Comments go back without a page, a cell or a clause, and the reply argues the comment instead of fixing the design.",
    dharatal:
      "Each observation cites the document, page, table or cell, and the IRC or MoRTH clause it is tested against.",
  },
  {
    goal: "Shorten the review cycle",
    today:
      "Each resubmission is read again from the start to see what the consultant really changed.",
    dharatal:
      'Resubmissions are compared finding by finding, and every "complied" that is not borne out is flagged.',
  },
  {
    goal: "Keep the officer in charge",
    today:
      "Automation that decides on its own cannot sign a letter or answer for it.",
    dharatal:
      "Nothing goes out until an officer accepts it, and every decision is signed and chained in a log.",
  },
]

const AUDIENCE = [
  {
    icon: UserCheckIcon,
    who: "PIU officer",
    gets: "A ranked list of what to decide, each with its evidence, and the letter written from the decisions.",
  },
  {
    icon: BuildingIcon,
    who: "Regional Officer",
    gets: "One board across projects: what is open, what is critical, and what a missing structure would cost.",
  },
  {
    icon: ClipboardCheckIcon,
    who: "HQ technical",
    gets: "Checks that fail across projects and consultants, from the review graph, and a benchmark of every check.",
  },
  {
    icon: HardHatIcon,
    who: "DPR consultant",
    gets: "Observations that point to the page and the clause, so the reply fixes the design the first time.",
  },
]

const NOT = [
  "It does not approve a DPR or replace the officer's judgement: it prepares the decision.",
  "It does not replace a site visit: it tells the officer which stretches to visit and why.",
  "The demo data is synthetic. Real submissions stay on the authority's own server.",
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
    {
      value: result?.checks.length ?? p?.checks.length ?? 0,
      label: "checks on every DPR",
      suffix: "",
    },
    {
      value: p ? Math.round(p.recall * 100) : 0,
      label: p
        ? `of ${p.seeded_errors} seeded errors found`
        : "of seeded errors found",
      suffix: "%",
    },
    {
      value: p?.false_alarms_on_clean ?? 0,
      label: "false alarms on clean packages",
      suffix: "",
    },
    {
      value: p?.review_seconds
        ? Number(p.review_seconds[1].toFixed(1))
        : result
          ? Number(result.duration_s.toFixed(1))
          : 0,
      label: "seconds to review a package",
      suffix: " s",
    },
    {
      value: languages.data?.languages.length ?? 0,
      label: "Indian languages",
      suffix: "",
    },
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
              <span className="rounded-full bg-stone px-1.5 py-0.5 font-mono text-[10px] font-semibold text-stone-foreground">
                NHAI 8.0
              </span>
              Innovation Hackathon · automated DPR review
              <ArrowRightIcon className="size-3" />
            </Link>
            <h1 className="max-w-[16ch] text-4xl leading-[1.05] font-semibold tracking-[-0.035em] text-balance sm:text-5xl lg:text-6xl">
              Review a highway DPR in minutes, not months.
            </h1>
            <p className="max-w-[56ch] text-lg leading-relaxed text-muted-foreground">
              Dharatal reads every volume of a Detailed Project Report, rebuilds
              its figures, tests each design value against IRC and MoRTH clauses
              and lays the alignment over the real ground. Every finding points
              to the page it came from, and the officer decides.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              {empty ? (
                <DemoButton />
              ) : (
                <Link
                  to="/dashboard"
                  className={buttonVariants({ size: "lg" })}
                >
                  Open the live dashboard
                  <ArrowRightIcon data-icon="inline-end" />
                </Link>
              )}
              <Link
                to="/map"
                className={buttonVariants({ size: "lg", variant: "outline" })}
              >
                <MapIcon data-icon="inline-start" />
                See it in 3D
              </Link>
            </div>
            <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-muted-foreground">
              {[
                "Evidence on every finding",
                "Officer stays in charge",
                "Hash-chained decision log",
              ].map((item) => (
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
                <p className="text-sm text-muted-foreground">
                  Load the synthetic demo DPR to see a full review in about a
                  minute.
                </p>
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

      {/* What we are trying to do */}
      <section
        id="mission"
        className="mx-auto flex w-full max-w-[1280px] scroll-mt-16 flex-col gap-12 px-4 py-20 sm:px-6 lg:py-28"
      >
        <div className="grid gap-6 lg:grid-cols-[1fr_1.1fr] lg:items-end">
          <div className="flex flex-col gap-4">
            <p className="eyebrow">What we are trying to do</p>
            <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
              A DPR fixes the cost of a highway for years. It should be right
              before anyone signs it.
            </h2>
          </div>
          <p className="text-lg leading-relaxed text-muted-foreground">
            One design is spread across a main report, schedules, drawings,
            quantities and an estimate, often thousands of pages. A bridge named
            in one volume is missing from another, a total is carried wrong, a
            curve is sharper than the code allows, a river is crossed with no
            culvert. Dharatal is built to find these on day one, show exactly
            where they are, and leave the decision with the officer.
          </p>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          {MISSION.map((m, i) => (
            <div key={m.goal} className="surface flex flex-col gap-4 p-6">
              <div className="flex items-center gap-3">
                <span className="font-mono text-xs text-muted-foreground">
                  0{i + 1}
                </span>
                <h3 className="text-lg font-semibold tracking-tight">
                  {m.goal}
                </h3>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="flex flex-col gap-1.5 rounded-lg bg-muted/60 p-3">
                  <span className="eyebrow">Today</span>
                  <p className="text-sm leading-relaxed text-muted-foreground">
                    {m.today}
                  </p>
                </div>
                <div className="flex flex-col gap-1.5 rounded-lg border border-primary/25 bg-accent/50 p-3">
                  <span className="eyebrow text-primary">With Dharatal</span>
                  <p className="text-sm leading-relaxed">{m.dharatal}</p>
                </div>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Follow one DPR */}
      <section id="how" className="scroll-mt-16 border-y bg-sheet">
        <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-12 px-4 py-20 sm:px-6 lg:py-28">
          <div className="flex max-w-2xl flex-col gap-4">
            <p className="eyebrow">How it works</p>
            <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
              Follow one DPR through Dharatal.
            </h2>
            <p className="text-lg leading-relaxed text-muted-foreground">
              Six steps from a stack of volumes to a signed letter. The findings
              below come from the live demo review.
            </p>
          </div>
          <Story result={result} />
        </div>
      </section>

      {/* What it checks */}
      <section
        id="checks"
        className="mx-auto flex w-full max-w-[1280px] scroll-mt-16 flex-col gap-12 px-4 py-20 sm:px-6 lg:py-28"
      >
        <div className="flex max-w-2xl flex-col gap-4">
          <p className="eyebrow">What it checks</p>
          <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
            Six reviews in one pass, each with its evidence.
          </h2>
        </div>
        <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-3">
          {CHECKS.map((c) => (
            <div key={c.title} className="flex flex-col gap-3 bg-card p-7">
              <span className="flex size-10 items-center justify-center rounded-lg border bg-background">
                <c.icon className="size-5 text-primary" />
              </span>
              <h3 className="text-lg font-semibold tracking-tight">
                {c.title}
              </h3>
              <p className="text-sm leading-relaxed text-muted-foreground">
                {c.text}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Who it is for */}
      <section className="border-y bg-sheet">
        <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-12 px-4 py-20 sm:px-6 lg:py-28">
          <div className="flex max-w-2xl flex-col gap-4">
            <p className="eyebrow">Who it is for</p>
            <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
              Everyone who touches a DPR gets something from it.
            </h2>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {AUDIENCE.map((a) => (
              <div
                key={a.who}
                className="flex flex-col gap-3 rounded-xl border bg-card p-6"
              >
                <a.icon className="size-6 text-primary" />
                <h3 className="font-semibold tracking-tight">{a.who}</h3>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  {a.gets}
                </p>
              </div>
            ))}
          </div>
          {result && (
            <p className="max-w-3xl text-base leading-relaxed">
              On the demo DPR:{" "}
              <strong className="font-semibold">
                {result.summary.total} observations
              </strong>
              {result.summary.by_severity.critical
                ? `, ${result.summary.by_severity.critical} of them critical`
                : ""}
              {result.summary.omission_cost?.high
                ? `; crossings without a structure worth ${crore(result.summary.omission_cost.low)} to ${crore(result.summary.omission_cost.high)} at the DPR's own rates`
                : ""}
              ; reviewed in {result.duration_s.toFixed(1)} seconds.
            </p>
          )}
        </div>
      </section>

      {/* Trust */}
      <section
        id="trust"
        className="mx-auto grid w-full max-w-[1280px] scroll-mt-16 gap-10 px-4 py-20 sm:px-6 lg:grid-cols-3 lg:py-28"
      >
        {[
          {
            icon: FileSearchIcon,
            title: "Evidence, not opinions",
            text: "Every finding carries the document, page, table or cell it came from, and the clause it is tested against.",
          },
          {
            icon: LandmarkIcon,
            title: "The officer decides",
            text: "Nothing is sent until an officer accepts it. Rejected and referred findings keep their remarks.",
          },
          {
            icon: ShieldCheckIcon,
            title: "A record that holds",
            text: "Decisions and issued letters are entered in a SHA-256 chained log, so any later change shows.",
          },
        ].map((item) => (
          <div key={item.title} className="flex flex-col gap-3">
            <item.icon className="size-6 text-primary" />
            <h3 className="text-lg font-semibold tracking-tight">
              {item.title}
            </h3>
            <p className="leading-relaxed text-muted-foreground">{item.text}</p>
          </div>
        ))}
      </section>

      {/* What it is not */}
      <section className="mx-auto w-full max-w-[1280px] px-4 pb-20 sm:px-6">
        <div className="flex flex-col gap-4 rounded-2xl border border-dashed p-6 sm:p-8">
          <p className="eyebrow">What it is not</p>
          <ul className="grid gap-3 md:grid-cols-3">
            {NOT.map((line) => (
              <li
                key={line}
                className="flex items-start gap-2.5 text-sm leading-relaxed text-muted-foreground"
              >
                <BanIcon className="mt-0.5 size-4 shrink-0" />
                {line}
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* Call to action */}
      <section className="px-4 pb-20 sm:px-6">
        <div className="relative mx-auto flex w-full max-w-[1280px] flex-col items-start gap-6 overflow-hidden rounded-2xl bg-foreground px-8 py-14 text-background sm:px-12 lg:flex-row lg:items-center lg:justify-between">
          <div className="sheet-grid pointer-events-none absolute inset-0 opacity-10" />
          <div className="relative flex max-w-xl flex-col gap-3">
            <h2 className="text-3xl font-semibold tracking-tight text-balance">
              See a full review of the demo DPR.
            </h2>
            <p className="text-background/70">
              A synthetic DPR on the open-map centre line of NH-753B, reviewed
              with every check. No sign-in needed.
            </p>
          </div>
          <div className="relative flex flex-wrap gap-3">
            <Link
              to="/dashboard"
              className={cn(
                buttonVariants({ size: "lg" }),
                "bg-stone text-stone-foreground hover:bg-stone/90"
              )}
            >
              Open the dashboard
              <ArrowRightIcon data-icon="inline-end" />
            </Link>
            <Link
              to="/map"
              className={cn(
                buttonVariants({ size: "lg", variant: "outline" }),
                "border-background/25 bg-transparent text-background hover:bg-background/10 hover:text-background"
              )}
            >
              3D map
            </Link>
          </div>
        </div>
      </section>
    </div>
  )
}
