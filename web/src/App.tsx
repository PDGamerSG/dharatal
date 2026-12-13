import { useEffect } from "react"
import { Link, Navigate, Route, Routes, useLocation, useNavigationType } from "react-router"

import { AppShell } from "@/components/app-shell"
import { buttonVariants } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { useTitle } from "@/hooks/use-title"
import { BoardPage } from "@/pages/board"
import { InsightsPage } from "@/pages/insights"
import { ProjectPage } from "@/pages/project"
import { ProjectsPage } from "@/pages/projects"
import { ReviewPage } from "@/pages/review"
import { ProofPage } from "@/pages/proof"
import { RulesPage } from "@/pages/rules"
import { ServicesPage } from "@/pages/services"

function NotFound() {
  useTitle("Page not found")
  return (
    <Empty>
      <EmptyHeader>
        <EmptyTitle>This page does not exist</EmptyTitle>
        <EmptyDescription>The address may be mistyped, or the project may have been deleted.</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Link to="/" className={buttonVariants()}>
          Go to the project list
        </Link>
      </EmptyContent>
    </Empty>
  )
}

/** A new page starts at the top. Tabs and the open observation change only the query, so they keep the place;
 * the back and forward buttons leave the browser's own scroll alone. */
function ScrollToTop() {
  const { pathname } = useLocation()
  const how = useNavigationType()
  useEffect(() => {
    if (how !== "POP") window.scrollTo(0, 0)
  }, [pathname, how])
  return null
}

export default function App() {
  return (
    <AppShell>
      <ScrollToTop />
      <Routes>
        <Route path="/" element={<ProjectsPage />} />
        <Route path="/board" element={<BoardPage />} />
        <Route path="/projects" element={<Navigate to="/" replace />} />
        <Route path="/projects/:pid" element={<ProjectPage />} />
        <Route path="/reviews" element={<Navigate to="/" replace />} />
        <Route path="/reviews/:rid" element={<ReviewPage />} />
        <Route path="/insights" element={<InsightsPage />} />
        <Route path="/rules" element={<RulesPage />} />
        <Route path="/proof" element={<ProofPage />} />
        <Route path="/rule-pack" element={<Navigate to="/rules" replace />} />
        <Route path="/services" element={<ServicesPage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AppShell>
  )
}
