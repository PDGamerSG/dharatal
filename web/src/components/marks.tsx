import type { ComponentProps } from "react"
import { cn } from "@/lib/utils"

import { Badge } from "@/components/ui/badge"
import type { Decision, Severity } from "@/lib/api"
import { DECISION_LABEL, SEVERITY_LABEL } from "@/lib/format"

/** The kilometre stone of a National Highway: yellow cap, white body. */
export function KmStone({ className, ...props }: ComponentProps<"svg">) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn("size-7", className)} {...props}>
      <path d="M6 30V13a10 10 0 0 1 20 0v17z" className="fill-sheet stroke-foreground" strokeWidth="2" strokeLinejoin="round" />
      <path d="M6 15v-2a10 10 0 0 1 20 0v2z" className="fill-stone stroke-foreground" strokeWidth="2" strokeLinejoin="round" />
      <path d="M11 21h10M11 25h6" className="stroke-foreground" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <Badge variant={severity}>{SEVERITY_LABEL[severity]}</Badge>
}

const DECISION_VARIANT: Record<Decision, ComponentProps<typeof Badge>["variant"]> = {
  pending_review: "outline",
  accepted: "settled",
  rejected: "secondary",
  referred: "minor",
}

export function DecisionBadge({ status }: { status: Decision }) {
  return <Badge variant={DECISION_VARIANT[status]}>{DECISION_LABEL[status]}</Badge>
}

/** A small square of the severity colour, for dense rows. */
export function SeverityDot({ severity, className }: { severity: Severity; className?: string }) {
  return (
    <span
      role="img"
      aria-label={SEVERITY_LABEL[severity]}
      className={cn(
        "inline-block size-2.5 shrink-0 rounded-[2px]",
        severity === "critical" && "bg-critical",
        severity === "major" && "bg-major",
        severity === "minor" && "bg-minor",
        severity === "advisory" && "bg-advisory",
        className,
      )}
    />
  )
}
