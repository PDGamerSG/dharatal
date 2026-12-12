import { Route, Routes } from "react-router"

import { AppShell } from "@/components/app-shell"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { BoardPage } from "@/pages/board"
import { InsightsPage } from "@/pages/insights"
import { ProjectPage } from "@/pages/project"
import { ProjectsPage } from "@/pages/projects"
import { ReviewPage } from "@/pages/review"
import { RulesPage } from "@/pages/rules"
import { ServicesPage } from "@/pages/services"

function NotFound() {
  return (
    <Empty>
      <EmptyHeader>
        <EmptyTitle>This page does not exist</EmptyTitle>
        <EmptyDescription>
          <a href="/">Go to the project list</a>
        </EmptyDescription>
      </EmptyHeader>
    </Empty>
  )
}

export default function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<ProjectsPage />} />
        <Route path="/board" element={<BoardPage />} />
        <Route path="/projects/:pid" element={<ProjectPage />} />
        <Route path="/reviews/:rid" element={<ReviewPage />} />
        <Route path="/insights" element={<InsightsPage />} />
        <Route path="/rules" element={<RulesPage />} />
        <Route path="/services" element={<ServicesPage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AppShell>
  )
}
