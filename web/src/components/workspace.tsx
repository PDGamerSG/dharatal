import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from "react"
import { useLocation } from "react-router"

import { useLoad } from "@/hooks/use-load"
import { api, type Board, type Project, type ReviewRow } from "@/lib/api"
import { useWorkbench } from "@/lib/store"

export interface ReviewChoice {
  project: Project
  review: ReviewRow
}

interface Workspace {
  projects: Project[] | null
  board: Board | null
  /** Every finished review, newest project first, submissions in order. */
  choices: ReviewChoice[]
  active: ReviewChoice | null
  setActive: (rid: string) => void
  /** Observations across projects still waiting for the officer. */
  pending: number
  reload: () => void
}

const Context = createContext<Workspace | null>(null)

function isDemo(project: Project): boolean {
  return project.name.startsWith("Demo:")
}

/** Shares the project list, the board counts and the review being worked on with the sidebar and the pages. */
export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const { pathname } = useLocation()
  const projects = useLoad(api.projects, "projects")
  const board = useLoad(api.board, "board")
  const { activeReview, setActiveReview } = useWorkbench()

  // Projects and decisions change on other pages: refresh the counts when the page changes.
  const reloadProjects = projects.reload
  const reloadBoard = board.reload
  useEffect(() => {
    void reloadProjects()
    void reloadBoard()
  }, [pathname, reloadProjects, reloadBoard])

  const choices = useMemo<ReviewChoice[]>(
    () =>
      [...(projects.data ?? [])]
        // The demo project leads, so a first visit opens on it; then the newest first.
        .sort((a, b) => Number(isDemo(b)) - Number(isDemo(a)) || b.created_at.localeCompare(a.created_at))
        .flatMap((project) =>
          project.reviews
            .filter((r) => r.status === "done")
            .sort((a, b) => a.revision - b.revision)
            .map((review) => ({ project, review })),
        ),
    [projects.data],
  )

  // The review open in the address bar wins, then the one kept from last time, then the newest project's first submission.
  const fromPath = pathname.match(/^\/reviews\/([a-f0-9]+)/)?.[1] ?? null
  const active = useMemo(
    () =>
      choices.find((c) => c.review.id === fromPath) ??
      choices.find((c) => c.review.id === activeReview) ??
      choices[0] ??
      null,
    [choices, fromPath, activeReview],
  )

  useEffect(() => {
    if (fromPath && active?.review.id === fromPath && activeReview !== fromPath) setActiveReview(fromPath)
  }, [fromPath, active, activeReview, setActiveReview])

  const reload = useCallback(() => {
    void reloadProjects()
    void reloadBoard()
  }, [reloadProjects, reloadBoard])

  const pending = (board.data?.cards ?? []).filter((c) => c.status === "pending_review").length

  return (
    <Context.Provider
      value={{ projects: projects.data, board: board.data, choices, active, setActive: setActiveReview, pending, reload }}
    >
      {children}
    </Context.Provider>
  )
}

export function useWorkspace(): Workspace {
  const value = useContext(Context)
  if (!value) throw new Error("useWorkspace is used outside WorkspaceProvider")
  return value
}

export function reviewLabel(choice: ReviewChoice): string {
  return `R${choice.review.revision}`
}
