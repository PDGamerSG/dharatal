import { create } from "zustand"
import { persist } from "zustand/middleware"

import type { Category, Decision, Severity } from "@/lib/api"

interface Filters {
  severities: Severity[]
  categories: Category[]
  decisions: Decision[]
  search: string
  /** Chainage window in metres, picked on the corridor strip. */
  window: [number, number] | null
}

interface Workbench {
  filters: Filters
  selected: string | null
  officer: string
  setFilters: (patch: Partial<Filters>) => void
  clearFilters: () => void
  select: (id: string | null) => void
  setOfficer: (name: string) => void
}

const EMPTY: Filters = { severities: [], categories: [], decisions: [], search: "", window: null }

export const useWorkbench = create<Workbench>()(
  persist(
    (set) => ({
      filters: EMPTY,
      selected: null,
      officer: "",
      setFilters: (patch) => set((state) => ({ filters: { ...state.filters, ...patch } })),
      clearFilters: () => set({ filters: EMPTY }),
      select: (id) => set({ selected: id }),
      setOfficer: (officer) => set({ officer }),
    }),
    { name: "dharatal-workbench", partialize: (state) => ({ officer: state.officer }) },
  ),
)

export function activeFilterCount(filters: Filters): number {
  return (
    filters.severities.length +
    filters.categories.length +
    filters.decisions.length +
    (filters.search.trim() ? 1 : 0) +
    (filters.window ? 1 : 0)
  )
}
