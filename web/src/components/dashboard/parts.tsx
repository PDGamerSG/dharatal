import type { ReactNode } from "react"
import NumberFlow from "@number-flow/react"

import type { Severity } from "@/lib/api"
import { SEVERITIES, SEVERITY_LABEL } from "@/lib/format"
import { cn } from "@/lib/utils"

/** One block of the dashboard: a small label, a heading, and a sentence that says what the block means. */
export function Section({
  id,
  eyebrow,
  title,
  lead,
  aside,
  children,
}: {
  id?: string
  eyebrow: string
  title: string
  lead: ReactNode
  aside?: ReactNode
  children: ReactNode
}) {
  return (
    <section id={id} aria-labelledby={id ? `${id}-title` : undefined} className="flex flex-col gap-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex max-w-2xl flex-col gap-1.5">
          <span className="eyebrow">{eyebrow}</span>
          <h2 id={id ? `${id}-title` : undefined} className="text-xl font-semibold tracking-tight">
            {title}
          </h2>
          <p className="text-sm/relaxed text-muted-foreground">{lead}</p>
        </div>
        {aside && <div className="shrink-0">{aside}</div>}
      </div>
      {children}
    </section>
  )
}

/** A headline figure with the sentence that explains it. */
export function Kpi({
  label,
  value,
  prefix,
  suffix,
  digits = 0,
  text,
  tone,
  note,
  children,
}: {
  label: string
  value?: number
  prefix?: string
  suffix?: string
  digits?: number
  /** Shown instead of an animated number when the figure is not a single value. */
  text?: string
  tone?: "critical" | "settled" | "major"
  note: ReactNode
  children?: ReactNode
}) {
  return (
    <div className="surface flex flex-col gap-2 p-4">
      <span className="eyebrow">{label}</span>
      <span
        className={cn(
          "font-mono text-[1.65rem] leading-none font-semibold tracking-tight tabular-nums",
          tone === "critical" && "text-critical",
          tone === "settled" && "text-settled",
          tone === "major" && "text-[color-mix(in_oklch,var(--major),var(--foreground)_25%)]",
        )}
      >
        {text ?? (
          <NumberFlow
            value={value ?? 0}
            locales="en-IN"
            prefix={prefix}
            suffix={suffix}
            format={{ minimumFractionDigits: digits, maximumFractionDigits: digits }}
          />
        )}
      </span>
      {children}
      <p className="mt-auto text-xs/relaxed text-muted-foreground">{note}</p>
    </div>
  )
}

/** The share of each severity as one thin bar. */
export function SeverityBar({ counts, className }: { counts: Partial<Record<Severity, number>>; className?: string }) {
  const total = SEVERITIES.reduce((n, s) => n + (counts[s] ?? 0), 0)
  if (!total) return null
  return (
    <div className={cn("flex h-1.5 w-full overflow-hidden rounded-full bg-muted", className)} role="img" aria-label={SEVERITIES.map((s) => `${counts[s] ?? 0} ${SEVERITY_LABEL[s].toLowerCase()}`).join(", ")}>
      {SEVERITIES.map((s) =>
        counts[s] ? (
          <span
            key={s}
            style={{ width: `${((counts[s] ?? 0) / total) * 100}%` }}
            className={cn(
              s === "critical" && "bg-critical",
              s === "major" && "bg-major",
              s === "minor" && "bg-minor",
              s === "advisory" && "bg-advisory",
            )}
          />
        ) : null,
      )}
    </div>
  )
}

/** A small figure inside a section card. */
export function Stat({ value, label, tone }: { value: string; label: string; tone?: "critical" | "settled" }) {
  return (
    <div className="flex flex-col gap-1 rounded-lg border bg-sheet px-4 py-3">
      <span className={cn("font-mono text-xl font-semibold tabular-nums", tone === "critical" && "text-critical", tone === "settled" && "text-settled")}>{value}</span>
      <span className="text-xs text-muted-foreground">{label}</span>
    </div>
  )
}
