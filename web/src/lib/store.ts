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
  /** Second language for observations, letters and read-out (a Sarvam language code). */
  language: string
  /** The review the sidebar and the dashboard work on, kept across visits. */
  activeReview: string | null
  setActiveReview: (id: string | null) => void
  setFilters: (patch: Partial<Filters>) => void
  clearFilters: () => void
  select: (id: string | null) => void
  setOfficer: (name: string) => void
  setLanguage: (code: string) => void
}

const EMPTY: Filters = { severities: [], categories: [], decisions: [], search: "", window: null }

export const useWorkbench = create<Workbench>()(
  persist(
    (set) => ({
      filters: EMPTY,
      selected: null,
      officer: "",
      language: "hi-IN",
      activeReview: null,
      setActiveReview: (activeReview) => set({ activeReview }),
      setFilters: (patch) => set((state) => ({ filters: { ...state.filters, ...patch } })),
      clearFilters: () => set({ filters: EMPTY }),
      select: (id) => set({ selected: id }),
      setOfficer: (officer) => set({ officer }),
      setLanguage: (language) => set({ language }),
    }),
    { name: "dharatal-workbench", partialize: (state) => ({ officer: state.officer, language: state.language, activeReview: state.activeReview }) },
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
