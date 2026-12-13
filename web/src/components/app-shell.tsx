import { useState, type ReactNode } from "react"
import { Link, useLocation } from "react-router"
import { ArrowRightIcon, SearchIcon } from "lucide-react"

import { AppSidebar } from "@/components/app-sidebar"
import { CommandMenu } from "@/components/command-menu"
import { KmStone } from "@/components/marks"
import { useWorkspace, WorkspaceProvider } from "@/components/workspace"
import { Button, buttonVariants } from "@/components/ui/button"
import { Kbd } from "@/components/ui/kbd"
import { Separator } from "@/components/ui/separator"
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar"
import { cn } from "@/lib/utils"

const TITLES: [RegExp, string][] = [
  [/^\/dashboard/, "Dashboard"],
  [/^\/board/, "Needs decision"],
  [/^\/map/, "3D corridor map"],
  [/^\/projects\/./, "Project"],
  [/^\/projects/, "Projects and uploads"],
  [/^\/reviews\//, "Review"],
  [/^\/insights/, "Graph insights"],
  [/^\/rules/, "Rule pack"],
  [/^\/proof/, "Proof"],
  [/^\/services/, "Services"],
]

function TopBar({ onSearch }: { onSearch: () => void }) {
  const { pathname } = useLocation()
  const { active } = useWorkspace()
  const title = TITLES.find(([test]) => test.test(pathname))?.[1] ?? "Dharatal"
  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-2 rounded-t-xl border-b bg-background/85 px-3 backdrop-blur-md sm:px-4">
      <SidebarTrigger className="-ml-1" />
      <Separator orientation="vertical" className="mx-1 data-[orientation=vertical]:h-4" />
      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-sm">
        {active && (
          <>
            <span className="hidden min-w-0 truncate text-muted-foreground lg:inline">{active.project.name}</span>
            <span className="hidden shrink-0 text-muted-foreground lg:inline">/</span>
          </>
        )}
        <span className="shrink-0 font-medium whitespace-nowrap">{title}</span>
      </nav>
      <Button variant="outline" size="sm" onClick={onSearch} aria-label="Search findings and pages" className="ml-auto w-9 shrink-0 justify-start px-2 text-muted-foreground lg:w-64">
        <SearchIcon data-icon="inline-start" />
        <span className="hidden lg:inline">Search findings…</span>
        <Kbd className="ml-auto hidden lg:inline-flex">⌘K</Kbd>
      </Button>
    </header>
  )
}

/** The workbench: a left sidebar with every page, a top bar with search, and the page. */
export function AppShell({ children }: { children: ReactNode }) {
  const [searching, setSearching] = useState(false)
  return (
    <WorkspaceProvider>
      <SidebarProvider>
        <AppSidebar onSearch={() => setSearching(true)} />
        <SidebarInset className="min-w-0">
          <TopBar onSearch={() => setSearching(true)} />
          <div className="mx-auto flex w-full max-w-[1400px] flex-1 flex-col px-4 py-6 sm:px-6 lg:py-8">{children}</div>
        </SidebarInset>
        <CommandMenu open={searching} onOpenChange={setSearching} />
      </SidebarProvider>
    </WorkspaceProvider>
  )
}

/** The public website: a light header that sends people into the workbench. */
export function SiteShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="sticky top-0 z-40 border-b bg-background/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 w-full max-w-[1280px] items-center gap-6 px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <KmStone className="size-7" />
            <span className="text-[17px] font-semibold tracking-tight">Dharatal</span>
            <span lang="hi" className="hidden text-sm text-muted-foreground sm:inline">
              धरातल
            </span>
          </Link>
          <nav aria-label="Site" className="hidden items-center gap-6 text-sm text-muted-foreground md:flex">
            <a href="#checks" className="hover:text-foreground">
              What it checks
            </a>
            <a href="#how" className="hover:text-foreground">
              How it works
            </a>
            <a href="#trust" className="hover:text-foreground">
              Trust
            </a>
          </nav>
          <Link to="/dashboard" className={cn(buttonVariants(), "ml-auto")}>
            Open the dashboard
            <ArrowRightIcon data-icon="inline-end" />
          </Link>
        </div>
      </header>
      <main className="flex flex-1 flex-col">{children}</main>
      <footer className="border-t">
        <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-2 px-4 py-8 text-sm text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <span>Dharatal · automated DPR review for the NHAI Innovation Hackathon 8.0</span>
          <span>Every finding is machine-generated and waits for the officer's decision.</span>
        </div>
      </footer>
    </div>
  )
}
