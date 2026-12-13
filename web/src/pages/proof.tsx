import { useEffect, useMemo, useState } from "react"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { useLoad } from "@/hooks/use-load"
import { useTitle } from "@/hooks/use-title"
import { api, type Category, type ProofCheck } from "@/lib/api"
import { CATEGORY_HINT, CATEGORY_LABEL, count } from "@/lib/format"

const ORDER: Category[] = [
  "arithmetic",
  "cross_document",
  "code",
  "completeness",
  "ground",
]

function span([low, high]: [number, number], digits: number): string {
  const f = (n: number) =>
    n.toLocaleString("en-IN", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    })
  return f(low) === f(high) ? f(low) : `${f(low)}–${f(high)}`
}

function Figure({ value, label }: { value: string; label: string }) {
  return (
    <div className="flex flex-col gap-0.5 rounded-lg border bg-sheet px-4 py-3">
      <span className="text-2xl font-semibold tabular-nums">{value}</span>
      <span className="text-xs text-muted-foreground">{label}</span>
    </div>
  )
}

function Score({ c }: { c: ProofCheck }) {
  if (!c.seeded)
    return (
      <span className="text-xs text-muted-foreground">No planted error</span>
    )
  const all = c.detected === c.seeded
  return (
    <Badge variant={all ? "settled" : "critical"}>
      {c.detected} of {c.seeded} found
    </Badge>
  )
}

/** Every check the engine runs, the clause it relies on, and how it scores on planted errors. */
export function ProofPage() {
  useTitle("Proof")
  const { data, error, loading, reload } = useLoad(api.proof, "proof")
  const [category, setCategory] = useState<Category | "all">("all")

  // The first visit after a deploy starts the benchmark on the server; ask again until it is done.
  useEffect(() => {
    if (data?.status !== "running" && data?.status !== "idle") return
    const t = window.setTimeout(() => void reload(), 2500)
    return () => window.clearTimeout(t)
  }, [data, reload])

  const checks = useMemo(() => {
    if (data?.status !== "done") return []
    return [...data.checks]
      .filter((c) => category === "all" || c.category === category)
      .sort(
        (a, b) =>
          ORDER.indexOf(a.category) - ORDER.indexOf(b.category) ||
          a.check_id.localeCompare(b.check_id, "en", { numeric: true })
      )
  }, [data, category])

  return (
    <div className="flex flex-col gap-8">
      <div className="flex max-w-3xl flex-col gap-2">
        <p className="eyebrow">Benchmark</p>
        <h1 className="text-3xl leading-tight font-semibold tracking-tight">
          Proof
        </h1>
        <p className="text-base/relaxed text-muted-foreground">
          The engine writes synthetic DPRs, plants known errors in a copy of
          each, and reviews both. A check passes when it finds its planted error
          with evidence in the right document and raises nothing on the clean
          copy. This page runs that benchmark on the server and lists every
          check with the clause it relies on.
        </p>
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTitle>The benchmark did not run</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {loading && <Skeleton className="h-96" />}
      {data && data.status !== "done" && (
        <div
          className="flex items-center gap-2 text-sm text-muted-foreground"
          role="status"
        >
          <Spinner />
          Running the benchmark: four synthetic DPRs with planted errors and
          four clean ones. This takes about half a minute.
        </div>
      )}

      {data?.status === "done" && (
        <>
          <section
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5"
            aria-label="Benchmark"
            data-testid="proof-figures"
          >
            <Figure
              value={`${data.detected} of ${data.seeded_errors}`}
              label={`planted errors found (${data.packages} packages, ${data.errors_per_package} each)`}
            />
            <Figure
              value={`${data.evidence_located}`}
              label="cite the document that holds the error"
            />
            <Figure
              value={`${data.false_alarms_on_clean}`}
              label={`findings on the ${data.packages} clean packages`}
            />
            <Figure
              value={`${data.checks.length}`}
              label="checks run on every submission"
            />
            <Figure
              value={
                data.review_seconds ? `${span(data.review_seconds, 1)} s` : "-"
              }
              label={
                data.items_examined
                  ? `per review, ${span(data.items_examined, 0)} items examined`
                  : "per review"
              }
            />
          </section>

          <section className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold">
                The checks{" "}
                <span className="font-normal text-muted-foreground">
                  ({count(checks.length, "check")})
                </span>
              </h2>
              <ToggleGroup
                value={[category]}
                onValueChange={(v) =>
                  setCategory((v[0] as Category | "all" | undefined) ?? "all")
                }
                variant="outline"
                size="sm"
                spacing={1}
                aria-label="Category"
                className="flex-wrap"
              >
                <ToggleGroupItem value="all">All</ToggleGroupItem>
                {ORDER.map((c) => (
                  <ToggleGroupItem key={c} value={c} title={CATEGORY_HINT[c]}>
                    {CATEGORY_LABEL[c]}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
            </div>
            <div className="surface overflow-hidden">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Check</TableHead>
                    <TableHead>Relies on</TableHead>
                    <TableHead>Planted errors</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {checks.map((c) => (
                    <TableRow key={c.check_id} data-testid="proof-check">
                      <TableCell className="max-w-sm min-w-44 align-top whitespace-normal">
                        <div className="font-medium">{c.title}</div>
                        <div className="mt-0.5 text-xs text-muted-foreground">
                          {c.check_id}, {CATEGORY_LABEL[c.category]}
                        </div>
                      </TableCell>
                      <TableCell className="max-w-md min-w-44 align-top text-sm whitespace-normal">
                        {c.clause ?? "-"}
                        {c.clause_status === "to_verify" && (
                          <Badge variant="major" className="ml-1.5">
                            Clause number to verify
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell className="max-w-sm min-w-44 align-top whitespace-normal">
                        <Score c={c} />
                        {c.errors.length > 0 && (
                          <ul className="mt-1 flex flex-col gap-0.5 text-xs text-muted-foreground">
                            {c.errors.slice(0, 3).map((e) => (
                              <li key={e}>{e}</li>
                            ))}
                          </ul>
                        )}
                        {c.false_alarms > 0 && (
                          <div className="mt-1 text-xs text-critical">
                            {count(c.false_alarms, "finding")} on clean packages
                          </div>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            <p className="text-xs text-muted-foreground">
              The benchmark shows that each check works as designed on documents
              of a known layout. Accuracy on a real DPR, whose layout and
              wording vary, is measured by the officer's decisions on the Rule
              pack page.
            </p>
          </section>
        </>
      )}
    </div>
  )
}
