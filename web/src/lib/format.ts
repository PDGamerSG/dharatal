import type { Category, Decision, Severity } from "@/lib/api"

export const SEVERITIES: Severity[] = ["critical", "major", "minor", "advisory"]
export const CATEGORIES: Category[] = ["ground", "code", "cross_document", "arithmetic", "completeness"]
export const DECISIONS: Decision[] = ["pending_review", "accepted", "rejected", "referred"]

export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "Critical",
  major: "Major",
  minor: "Minor",
  advisory: "Advisory",
}

export const CATEGORY_LABEL: Record<Category, string> = {
  ground: "Ground",
  code: "Codes",
  cross_document: "Across documents",
  arithmetic: "Arithmetic",
  completeness: "Completeness",
}

export const CATEGORY_HINT: Record<Category, string> = {
  ground: "The alignment laid over map features",
  code: "Values tested against the rule pack",
  cross_document: "The same fact stated in two places",
  arithmetic: "Totals, lengths and amounts recomputed",
  completeness: "Documents and chapters that must be present",
}

export const DECISION_LABEL: Record<Decision, string> = {
  pending_review: "To review",
  accepted: "Accepted",
  rejected: "Rejected",
  referred: "Referred",
}

/** 5293 → "5+293", the way a chainage is written on a drawing. */
export function chainage(metres: number | null | undefined): string {
  if (metres === null || metres === undefined || Number.isNaN(metres)) return ""
  const whole = Math.round(Math.abs(metres))
  const km = Math.floor(whole / 1000)
  const m = whole - km * 1000
  return `${metres < 0 && whole > 0 ? "-" : ""}${km}+${String(m).padStart(3, "0")}`
}

export function km(metres: number, digits = 1): string {
  return `${(metres / 1000).toFixed(digits)} km`
}

export function count(n: number, one: string, many?: string): string {
  return `${n.toLocaleString("en-IN")} ${n === 1 ? one : (many ?? `${one}s`)}`
}

export function when(iso: string | undefined): string {
  if (!iso) return ""
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })
}

export function titleCase(value: string): string {
  const text = value.replace(/_/g, " ")
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** Rupees in crore, as estimates are read in India. */
/** Rupees in the unit an estimate uses: crore, lakh, or plain rupees for small sums. */
export function rupees(value: number): string {
  const v = Math.abs(value)
  if (v >= 1e7) return crore(v)
  if (v >= 1e5) return `₹ ${(v / 1e5).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} lakh`
  return `₹ ${Math.round(v).toLocaleString("en-IN")}`
}

export function crore(value: number): string {
  return `₹ ${(value / 1e7).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} crore`
}

/** "NH-753B", "nh 753b" and "753B" are one highway: "753B". */
export function nhNumber(value: string): string {
  return value.replace(/^\s*N\.?\s*H\.?\s*[-:]?\s*/i, "").trim().toUpperCase()
}

/** "2024-03-01" → "1 Mar 2024". */
export function day(iso: string): string {
  const date = new Date(`${iso.slice(0, 10)}T00:00:00`)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })
}
