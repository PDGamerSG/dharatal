import { SeverityBadge } from "@/components/marks"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { AgreementNote } from "@/components/officer-feedback"
import { useLoad } from "@/hooks/use-load"
import { useTitle } from "@/hooks/use-title"
import { api } from "@/lib/api"
import { titleCase } from "@/lib/format"

/** The rule pack as data: every threshold, its clause, and whether the clause was cross-checked. */
export function RulesPage() {
  useTitle("Rule pack")
  const { data, error, loading } = useLoad(api.rules, "rules")
  const { data: feedback } = useLoad(api.feedback, "feedback")
  const agreement = new Map(
    (feedback?.checks ?? []).map((c) => [c.check_id, c])
  )

  return (
    <div className="flex flex-col gap-8">
      <div className="flex max-w-3xl flex-col gap-2">
        <p className="eyebrow">IRC · MoRTH</p>
        <h1 className="text-3xl leading-tight font-semibold tracking-tight">
          Rule pack
        </h1>
        <p className="text-base/relaxed text-muted-foreground">
          Design rules live in a data file, not in code. Each rule names the
          clause it relies on. A clause marked "to verify" has a value taken
          from practice notes and must be confirmed against the printed code
          before the observation goes to a consultant.
        </p>
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTitle>The rule pack did not load</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {loading && <Skeleton className="h-96" />}

      {data && (
        <>
          <section className="flex flex-col gap-3">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <h2 className="text-base font-semibold">Design rules</h2>
              <span className="text-sm text-muted-foreground">
                Pack {data.rules.pack}, version {data.rules.version},{" "}
                {data.rules.rules.length} rules, clauses checked on{" "}
                {data.rules.checked_on}
              </span>
            </div>
            <div className="surface overflow-hidden">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Rule</TableHead>
                    <TableHead>Test</TableHead>
                    <TableHead>Clause relied on</TableHead>
                    <TableHead>Severity</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.rules.rules.map((rule) => (
                    <TableRow key={rule.id}>
                      <TableCell className="max-w-xs align-top whitespace-normal">
                        <div className="font-medium">{rule.title}</div>
                        <div className="mt-0.5 text-xs text-muted-foreground">
                          {rule.id}, applies to each{" "}
                          {titleCase(rule.target).toLowerCase()}
                          {rule.applies
                            ? `, when ${Object.entries(rule.applies)
                                .map(
                                  ([key, values]) =>
                                    `${key} is ${values.map((v) => titleCase(String(v)).toLowerCase()).join(" or ")}`
                                )
                                .join(" and ")}`
                            : ""}
                        </div>
                        <div className="mt-1">
                          <AgreementNote feedback={agreement.get(rule.id)} />
                        </div>
                      </TableCell>
                      <TableCell className="align-top">
                        <code className="rounded-sm bg-muted px-1.5 py-0.5 font-sans text-[0.8rem]">
                          {rule.test}
                        </code>
                      </TableCell>
                      <TableCell className="max-w-md align-top whitespace-normal">
                        <div>
                          {rule.clause.code}, {rule.clause.ref}
                        </div>
                        {rule.in_force_from && (
                          <div className="mt-0.5 text-xs text-muted-foreground">
                            In force from{" "}
                            {rule.in_force_from.endsWith("-01-01")
                              ? rule.in_force_from.slice(0, 4)
                              : rule.in_force_from}
                            {rule.in_force_to ? ` to ${rule.in_force_to}` : ""}
                          </div>
                        )}
                        <div className="mt-0.5 text-xs/relaxed text-muted-foreground">
                          {rule.clause.text}
                        </div>
                        <Badge
                          variant={
                            rule.status === "cross_checked"
                              ? "settled"
                              : "major"
                          }
                          className="mt-1.5"
                        >
                          {rule.status === "cross_checked"
                            ? "Clause cross-checked"
                            : "Clause number to verify"}
                        </Badge>
                      </TableCell>
                      <TableCell className="align-top">
                        <SeverityBadge severity={rule.severity} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </section>

          <section className="flex flex-col gap-3">
            <div className="flex flex-col gap-1">
              <h2 className="text-base font-semibold">
                Required documents and chapters
              </h2>
              <p className="max-w-3xl text-sm/relaxed text-muted-foreground">
                Basis: {data.completeness.basis.ref}.
              </p>
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="surface overflow-hidden">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Document</TableHead>
                      <TableHead>If missing</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.completeness.required_documents.map((doc) => (
                      <TableRow key={doc.kind}>
                        <TableCell className="whitespace-normal">
                          {doc.label}
                        </TableCell>
                        <TableCell>
                          <SeverityBadge severity={doc.severity} />
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
              <div className="surface overflow-hidden">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Chapter of the main report</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.completeness.main_report_sections.map((section) => (
                      <TableRow key={section.label}>
                        <TableCell className="whitespace-normal">
                          {section.label}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  )
}
