import { useState, type ReactNode } from "react"
import { Link, NavLink, useLocation } from "react-router"
import { ArrowUpRightIcon, MenuIcon, XIcon } from "lucide-react"

import { KmStone } from "@/components/marks"
import { buttonVariants } from "@/components/ui/button"
import { cn } from "@/lib/utils"

const NAV: { to: string; label: string; also?: string[] }[] = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/map", label: "3D map" },
  { to: "/projects", label: "Projects", also: ["/projects/", "/reviews/"] },
  { to: "/board", label: "Board" },
  { to: "/insights", label: "Insights" },
  { to: "/rules", label: "Rule pack" },
  { to: "/proof", label: "Proof" },
  { to: "/services", label: "Services" },
]

function TopLink({ to, also = [], children, onClick }: { to: string; also?: string[]; children: ReactNode; onClick?: () => void }) {
  const { pathname } = useLocation()
  const within = also.some((prefix) => pathname.startsWith(prefix))
  return (
    <NavLink
      to={to}
      onClick={onClick}
      className={({ isActive }) =>
        cn(
          "shrink-0 rounded-md px-2.5 py-1.5 text-sm whitespace-nowrap text-muted-foreground transition-colors outline-none hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50",
          (isActive || within) && "bg-muted text-foreground",
        )
      }
    >
      {children}
    </NavLink>
  )
}

function Brand() {
  return (
    <Link to="/" className="flex shrink-0 items-center gap-2.5 rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
      <KmStone className="size-7" />
      <span className="flex items-baseline gap-2">
        <span className="text-[17px] leading-none font-semibold tracking-tight">Dharatal</span>
        <span lang="hi" className="hidden text-sm leading-none text-muted-foreground sm:inline">
          धरातल
        </span>
      </span>
    </Link>
  )
}

const FOOTER: { title: string; links: { to: string; label: string }[] }[] = [
  {
    title: "Product",
    links: [
      { to: "/dashboard", label: "Dashboard" },
      { to: "/map", label: "3D corridor map" },
      { to: "/projects", label: "Projects and reviews" },
      { to: "/board", label: "Decision board" },
    ],
  },
  {
    title: "Evidence",
    links: [
      { to: "/proof", label: "Benchmark and proof" },
      { to: "/rules", label: "IRC and MoRTH rule pack" },
      { to: "/insights", label: "Review graph insights" },
      { to: "/services", label: "Connected services" },
    ],
  },
]

export function AppShell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  // The home page draws its own full-width bands.
  const bleed = pathname === "/"

  return (
    <div className="flex min-h-svh flex-col">
      <header className="sticky top-0 z-40 border-b bg-background/80 backdrop-blur-md supports-[backdrop-filter]:bg-background/70">
        <div className="mx-auto flex h-14 w-full max-w-[1480px] items-center gap-4 px-4 sm:px-6">
          <Brand />
          <nav aria-label="Main" className="hidden min-w-0 flex-1 items-center gap-0.5 overflow-x-auto [scrollbar-width:none] lg:flex">
            {NAV.map((item) => (
              <TopLink key={item.to} to={item.to} also={item.also}>
                {item.label}
              </TopLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Link to="/dashboard" className={cn(buttonVariants({ size: "sm" }), "hidden sm:inline-flex")}>
              Open the demo
              <ArrowUpRightIcon data-icon="inline-end" />
            </Link>
            <button
              type="button"
              aria-label={open ? "Close the menu" : "Open the menu"}
              aria-expanded={open}
              onClick={() => setOpen((was) => !was)}
              className="inline-flex size-9 items-center justify-center rounded-md border bg-card lg:hidden"
            >
              {open ? <XIcon className="size-4" /> : <MenuIcon className="size-4" />}
            </button>
          </div>
        </div>
        {open && (
          <nav aria-label="Menu" className="grid grid-cols-2 gap-1 border-t px-4 py-3 sm:grid-cols-4 lg:hidden">
            {NAV.map((item) => (
              <TopLink key={item.to} to={item.to} also={item.also} onClick={() => setOpen(false)}>
                {item.label}
              </TopLink>
            ))}
          </nav>
        )}
      </header>
      <main className={cn("flex w-full flex-1 flex-col", !bleed && "mx-auto max-w-[1480px] px-4 py-8 sm:px-6")}>{children}</main>
      <footer className="border-t bg-sheet">
        <div className="mx-auto grid w-full max-w-[1480px] gap-10 px-4 py-12 sm:px-6 md:grid-cols-[1.4fr_1fr_1fr]">
          <div className="flex max-w-sm flex-col gap-3">
            <Brand />
            <p className="text-sm text-muted-foreground">
              Automated review of highway Detailed Project Reports, built for the NHAI Innovation Hackathon 8.0.
            </p>
            <p className="text-xs text-muted-foreground">Every finding is machine-generated and waits for the officer's decision.</p>
          </div>
          {FOOTER.map((group) => (
            <div key={group.title} className="flex flex-col gap-3">
              <p className="eyebrow">{group.title}</p>
              <ul className="flex flex-col gap-2 text-sm">
                {group.links.map((link) => (
                  <li key={link.to}>
                    <Link to={link.to} className="text-muted-foreground transition-colors hover:text-foreground">
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </footer>
    </div>
  )
}
