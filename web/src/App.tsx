import { lazy, Suspense, useEffect } from "react"
import { Link, Navigate, Outlet, Route, Routes, useLocation, useNavigationType } from "react-router"

import { AppShell, SiteShell } from "@/components/app-shell"
import { buttonVariants } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { useTitle } from "@/hooks/use-title"
import { Spinner } from "@/components/ui/spinner"
import { BoardPage } from "@/pages/board"
import { DashboardPage } from "@/pages/dashboard"
import { HomePage } from "@/pages/home"
import { InsightsPage } from "@/pages/insights"
import { ProjectPage } from "@/pages/project"
import { ProjectsPage } from "@/pages/projects"
import { ReviewPage } from "@/pages/review"
import { ProofPage } from "@/pages/proof"
import { RulesPage } from "@/pages/rules"
import { ServicesPage } from "@/pages/services"

// The map library is large: load it only on the map page.
const Map3DPage = lazy(() => import("@/pages/map3d"))

function NotFound() {
  useTitle("Page not found")
  return (
    <Empty>
      <EmptyHeader>
        <EmptyTitle>This page does not exist</EmptyTitle>
        <EmptyDescription>The address may be mistyped, or the project may have been deleted.</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Link to="/projects" className={buttonVariants()}>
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

function Workbench() {
  return (
    <AppShell>
      <Outlet />
    </AppShell>
  )
}

export default function App() {
  return (
    <>
      <ScrollToTop />
      <Routes>
        <Route
          path="/"
          element={
            <SiteShell>
              <HomePage />
            </SiteShell>
          }
        />
        <Route element={<Workbench />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route
            path="/map"
            element={
              <Suspense fallback={<div className="flex flex-1 items-center justify-center py-24"><Spinner /></div>}>
                <Map3DPage />
              </Suspense>
            }
          />
          <Route path="/board" element={<BoardPage />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/projects/:pid" element={<ProjectPage />} />
          <Route path="/reviews" element={<Navigate to="/projects" replace />} />
          <Route path="/reviews/:rid" element={<ReviewPage />} />
          <Route path="/insights" element={<InsightsPage />} />
          <Route path="/rules" element={<RulesPage />} />
          <Route path="/proof" element={<ProofPage />} />
          <Route path="/rule-pack" element={<Navigate to="/rules" replace />} />
          <Route path="/services" element={<ServicesPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </>
  )
}
