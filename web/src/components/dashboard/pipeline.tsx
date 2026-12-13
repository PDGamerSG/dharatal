import { FileSearchIcon, FileTextIcon, MapIcon, RulerIcon, SigmaIcon } from "lucide-react"

import type { ReviewResult } from "@/lib/api"
import { count } from "@/lib/format"

/** The five steps of a review, each with what it did on this DPR. */
export function Pipeline({ result }: { result: ReviewResult }) {
  const c = result.coverage
  const missing = result.crossings.filter((x) => x.status === "missing").length
  const steps = [
    {
      icon: FileSearchIcon,
      title: "Read the volumes",
      text: `Opened ${count(c.files, "file")}: ${count(c.pdf_pages_read, "PDF page")} and ${count(c.sheets, "sheet")}, ${c.tables_understood} of ${count(c.tables, "table")} understood.`,
    },
    {
      icon: SigmaIcon,
      title: "Rebuild the figures",
      text: `Turned the tables into ${count(c.records, "record")} and recomputed every total, length and amount from them.`,
    },
    {
      icon: RulerIcon,
      title: "Test against the rule pack",
      text: `Ran ${count(c.checks_run, "check")} over ${count(c.items_examined, "item")}, each tied to an IRC or MoRTH clause.`,
    },
    {
      icon: MapIcon,
      title: "Lay the alignment over the map",
      text: result.alignment
        ? `Compared ${count(result.crossings.length, "crossing")} on the open map with the structure list; ${missing} have no structure.`
        : "No alignment file came with this DPR, so the ground checks were skipped.",
    },
    {
      icon: FileTextIcon,
      title: "Write the letter",
      text: `Grouped ${count(result.summary.total, "observation")} into a register and a covering letter, each pointing at its page.`,
    },
  ]
  return (
    <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
      {steps.map((s, i) => (
        <li key={s.title} className="surface relative flex flex-col gap-3 p-4">
          <div className="flex items-center justify-between">
            <span className="flex size-8 items-center justify-center rounded-lg bg-accent text-accent-foreground">
              <s.icon className="size-4" aria-hidden />
            </span>
            <span className="font-mono text-xs text-muted-foreground">0{i + 1}</span>
          </div>
          <span className="font-medium">{s.title}</span>
          <p className="text-xs/relaxed text-muted-foreground">{s.text}</p>
        </li>
      ))}
    </ol>
  )
}
