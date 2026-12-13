import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts"
import { CheckIcon, MinusIcon, XIcon } from "lucide-react"

import { SeverityBadge } from "@/components/marks"
import { Badge } from "@/components/ui/badge"
import {
  type ChartConfig,
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
} from "@/components/ui/chart"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import type { ReviewResult } from "@/lib/api"
import {
  CATEGORIES,
  CATEGORY_HINT,
  CATEGORY_LABEL,
  count,
  SEVERITIES,
  SEVERITY_LABEL,
  titleCase,
} from "@/lib/format"

const chartConfig = {
  critical: { label: SEVERITY_LABEL.critical, color: "var(--critical)" },
  major: { label: SEVERITY_LABEL.major, color: "var(--major)" },
  minor: { label: SEVERITY_LABEL.minor, color: "var(--minor)" },
  advisory: { label: SEVERITY_LABEL.advisory, color: "var(--advisory)" },
} satisfies ChartConfig

function Section({
  title,
  lead,
  children,
}: {
  title: string
  lead: string
  children: React.ReactNode
}) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex max-w-3xl flex-col gap-1">
        <h2 className="text-base font-semibold">{title}</h2>
        <p className="text-sm/relaxed text-muted-foreground">{lead}</p>
      </div>
      {children}
    </section>
  )
}

/** What the engine read, what it checked, and what it could not check. */
function coverageLead(run: number, skipped: number, items: number, empty: number): string {
  const parts = [`${count(run, "check")} ran on ${items.toLocaleString("en-IN")} items.`]
  if (empty) parts.push(`${empty} of them had nothing to test in this submission.`)
  if (skipped) parts.push(`${count(skipped, "check")} did not run; the table gives the reason.`)
  parts.push("A check with nothing examined proves nothing, so it is listed and not counted as passed.")
  return parts.join(" ")
}

export function Coverage({ result }: { result: ReviewResult }) {
  const c = result.coverage
  const data = CATEGORIES.map((category) => {
    const row: Record<string, string | number> = {
      category: CATEGORY_LABEL[category],
    }
    for (const severity of SEVERITIES) {
      row[severity] = result.observations.filter(
        (o) => o.category === category && o.severity === severity
      ).length
    }
    return row
  })
  const unread = result.documents.reduce((n, d) => n + d.unread_pages.length, 0)

  return (
    <div className="flex flex-col gap-10">
      <Section
        title="Where the observations come from"
        lead="Each observation belongs to one kind of check. Ground checks need the alignment; code checks need the rule pack."
      >
        <div className="rounded-lg border bg-sheet p-4">
          <ChartContainer
            config={chartConfig}
            className="aspect-auto h-64 w-full"
          >
            <BarChart
              accessibilityLayer
              data={data}
              layout="vertical"
              margin={{ left: 12, right: 12 }}
            >
              <CartesianGrid horizontal={false} />
              <XAxis
                type="number"
                allowDecimals={false}
                tickLine={false}
                axisLine={false}
              />
              <YAxis
                type="category"
                dataKey="category"
                tickLine={false}
                axisLine={false}
                width={120}
              />
              <ChartTooltip content={<ChartTooltipContent />} />
              <ChartLegend content={<ChartLegendContent />} />
              {SEVERITIES.map((severity) => (
                <Bar
                  key={severity}
                  dataKey={severity}
                  stackId="a"
                  fill={`var(--color-${severity})`}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          </ChartContainer>
        </div>
      </Section>

      <Section
        title="What was read"
        lead={`${c.pdf_pages_read} of ${count(c.pdf_pages, "PDF page")} and ${count(c.sheets, "sheet")} were read in ${count(c.files, "file")}. ${c.tables_understood} of ${count(c.tables, "table")} ${c.tables_understood === 1 ? "was" : "were"} understood and gave ${c.records.toLocaleString("en-IN")} records. ${c.pdf_pages_ocr ? `${count(c.pdf_pages_ocr, "scanned page")} ${c.pdf_pages_ocr === 1 ? "was" : "were"} read by OCR (Sarvam Vision). ` : ""}${unread > 0 ? `${count(unread, "page")} had no readable text and ${unread === 1 ? "needs" : "need"} a manual look.` : "No page was left unread."}`}
      >
        <div className="rounded-lg border bg-sheet">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>File</TableHead>
                <TableHead>Read as</TableHead>
                <TableHead className="text-right">Pages or sheets</TableHead>
                <TableHead className="text-right">Tables</TableHead>
                <TableHead className="text-right">Records</TableHead>
                <TableHead>Not read</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {result.documents.map((d) => (
                <TableRow key={d.id}>
                  <TableCell className="max-w-sm font-medium whitespace-normal">
                    {d.name}
                  </TableCell>
                  <TableCell>{d.kind_label}</TableCell>
                  <TableCell className="text-right">{d.pages || ""}</TableCell>
                  <TableCell className="text-right">{d.tables || ""}</TableCell>
                  <TableCell className="text-right">
                    {d.records || ""}
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {d.unread_pages.length > 0 && (
                      <Badge variant="major">
                        Pages {d.unread_pages.join(", ")}
                      </Badge>
                    )}
                    {(d.meta?.ocr_pages?.length ?? 0) > 0 && (
                      <Badge variant="outline">
                        Read by OCR: page
                        {d.meta!.ocr_pages!.length === 1 ? "" : "s"}{" "}
                        {d.meta!.ocr_pages!.join(", ")}
                      </Badge>
                    )}
                    {d.error_cells > 0 && (
                      <Badge variant="major">
                        {d.error_cells} formula error
                        {d.error_cells === 1 ? "" : "s"}
                      </Badge>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section
        title="What was checked"
        lead={coverageLead(c.checks_run, c.checks_skipped, c.items_examined, result.checks.filter((k) => !k.skipped_reason && k.examined === 0).length)}
      >
        <div className="rounded-lg border bg-sheet">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Check</TableHead>
                <TableHead>Kind</TableHead>
                <TableHead className="text-right">Examined</TableHead>
                <TableHead className="text-right">Flagged</TableHead>
                <TableHead>Result</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {result.checks.map((check) => (
                <TableRow key={check.check_id}>
                  <TableCell className="max-w-md whitespace-normal">
                    <span className="mr-2 text-muted-foreground">
                      {check.check_id}
                    </span>
                    {check.title}
                  </TableCell>
                  <TableCell title={CATEGORY_HINT[check.category]}>
                    {CATEGORY_LABEL[check.category]}
                  </TableCell>
                  <TableCell className="text-right">{check.examined}</TableCell>
                  <TableCell className="text-right">
                    {check.flagged || ""}
                  </TableCell>
                  <TableCell className="max-w-xs whitespace-normal">
                    {check.skipped_reason ? (
                      <span className="text-muted-foreground">
                        {check.skipped_reason}
                      </span>
                    ) : check.examined === 0 ? (
                      <span className="text-muted-foreground">
                        Nothing to examine in this submission.
                      </span>
                    ) : check.flagged > 0 ? (
                      <Badge variant="major">Observations raised</Badge>
                    ) : (
                      <Badge variant="settled">Passed</Badge>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section
        title="Completeness of the submission"
        lead="Documents and chapters a National Highway DPR must carry. A chapter inside the main report counts when no separate volume is filed."
      >
        <div className="rounded-lg border bg-sheet">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Required item</TableHead>
                <TableHead>If missing</TableHead>
                <TableHead>Found</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {result.completeness.map((item) => (
                <TableRow key={item.kind}>
                  <TableCell className="font-medium whitespace-normal">
                    {item.label}
                  </TableCell>
                  <TableCell>
                    <SeverityBadge severity={item.severity} />
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {item.found ? (
                      <span className="flex items-center gap-1.5">
                        <CheckIcon className="size-4 text-settled" />
                        {item.found === "document"
                          ? "Separate document"
                          : titleCase(item.found)}
                      </span>
                    ) : (
                      <span className="flex items-center gap-1.5 text-critical">
                        <XIcon className="size-4" />
                        Not found
                      </span>
                    )}
                  </TableCell>
                </TableRow>
              ))}
              {result.completeness.length === 0 && (
                <TableRow>
                  <TableCell colSpan={3} className="text-muted-foreground">
                    <span className="flex items-center gap-1.5">
                      <MinusIcon className="size-4" />
                      The completeness check did not run.
                    </span>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
      </Section>

      {result.takeoff && result.takeoff.length > 0 && (
        <Section
          title="Quantity take-off"
          lead="Each pavement layer's BOQ quantity divided by its design thickness gives the area it covers; over the project length, the paved width. The layers of one road should agree."
        >
          <div className="rounded-lg border bg-sheet" data-testid="takeoff">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Abstract</TableHead>
                  <TableHead>Layer</TableHead>
                  <TableHead className="text-right">Thickness (mm)</TableHead>
                  <TableHead className="text-right">BOQ quantity (cum)</TableHead>
                  <TableHead className="text-right">Area covered (sqm)</TableHead>
                  <TableHead className="text-right">Paved width (m)</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {result.takeoff.map((t) => (
                  <TableRow key={`${t.group}:${t.layer}`}>
                    <TableCell className="max-w-56 whitespace-normal text-muted-foreground">{t.group}</TableCell>
                    <TableCell className="font-medium">{t.label}</TableCell>
                    <TableCell className="text-right tabular-nums" title={`From ${t.thickness_from}`}>
                      {t.thickness_mm.toLocaleString("en-IN")}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{t.quantity_cum.toLocaleString("en-IN")}</TableCell>
                    <TableCell className="text-right tabular-nums">{t.area_sqm.toLocaleString("en-IN")}</TableCell>
                    <TableCell className="text-right tabular-nums">{t.width_m?.toFixed(1) ?? ""}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </Section>
      )}
    </div>
  )
}
