import type { ReactNode } from "react"
import { Link, NavLink, useLocation } from "react-router"

import { KmStone } from "@/components/marks"
import { cn } from "@/lib/utils"

function TopLink({ to, also = [], children }: { to: string; also?: string[]; children: ReactNode }) {
  const { pathname } = useLocation()
  const within = also.some((prefix) => pathname.startsWith(prefix))
  return (
    <NavLink
      to={to}
      end={to === "/"}
      className={({ isActive }) =>
        cn(
          "shrink-0 rounded-sm px-2 py-1 text-sm whitespace-nowrap text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50",
          (isActive || within) && "text-foreground",
        )
      }
    >
      {children}
    </NavLink>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="border-b bg-sheet">
        <div className="mx-auto flex h-13 w-full max-w-[1480px] items-center gap-3 px-4 sm:gap-6 sm:px-6">
          <Link to="/" className="flex shrink-0 items-center gap-2.5 rounded-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
            <KmStone />
            <span className="flex items-baseline gap-2">
              <span className="text-lg leading-none font-bold tracking-tight">Dharatal</span>
              <span lang="hi" className="hidden text-sm leading-none text-muted-foreground sm:inline">
                धरातल
              </span>
            </span>
          </Link>
          <nav aria-label="Main" className="-mr-4 flex min-w-0 items-center gap-1 overflow-x-auto pr-4 [scrollbar-width:none] sm:mr-0 sm:pr-0">
            <TopLink to="/" also={["/projects/", "/reviews/"]}>
              Projects
            </TopLink>
            <TopLink to="/board">Board</TopLink>
            <TopLink to="/insights">Insights</TopLink>
            <TopLink to="/rules">Rule pack</TopLink>
            <TopLink to="/proof">Proof</TopLink>
            <TopLink to="/services">Services</TopLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto flex w-full max-w-[1480px] flex-1 flex-col px-4 py-6 sm:px-6">{children}</main>
      <footer className="border-t">
        <div className="mx-auto w-full max-w-[1480px] px-4 py-3 text-xs text-muted-foreground sm:px-6">
          Every finding is machine-generated and waits for the officer's decision.
        </div>
      </footer>
    </div>
  )
}
