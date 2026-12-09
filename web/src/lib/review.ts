import type { Observation, Severity } from "@/lib/api"
import type { useWorkbench } from "@/lib/store"

type Filters = ReturnType<typeof useWorkbench.getState>["filters"]

const RANK: Record<Severity, number> = { critical: 0, major: 1, minor: 2, advisory: 3 }

/** Most severe first; within a severity, in order along the road. */
export function sortObservations(observations: Observation[]): Observation[] {
  return [...observations].sort((a, b) => {
    if (RANK[a.severity] !== RANK[b.severity]) return RANK[a.severity] - RANK[b.severity]
    const ca = a.chainage ?? Number.POSITIVE_INFINITY
    const cb = b.chainage ?? Number.POSITIVE_INFINITY
    if (ca !== cb) return ca - cb
    return a.check_id.localeCompare(b.check_id)
  })
}

export function applyFilters(observations: Observation[], filters: Filters): Observation[] {
  const needle = filters.search.trim().toLowerCase()
  return observations.filter((o) => {
    if (filters.severities.length && !filters.severities.includes(o.severity)) return false
    if (filters.categories.length && !filters.categories.includes(o.category)) return false
    if (filters.decisions.length && !filters.decisions.includes(o.status)) return false
    if (filters.window) {
      if (o.chainage === null) return false
      if (o.chainage < filters.window[0] || o.chainage > filters.window[1]) return false
    }
    if (needle) {
      const hay = `${o.title} ${o.detail} ${o.check_id} ${o.requirement.ref ?? ""}`.toLowerCase()
      if (!hay.includes(needle)) return false
    }
    return true
  })
}
