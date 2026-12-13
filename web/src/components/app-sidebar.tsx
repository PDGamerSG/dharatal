import type { ComponentType } from "react"
import { Link, useLocation, useNavigate, useSearchParams } from "react-router"
import {
  BoxesIcon,
  CheckIcon,
  ChevronsUpDownIcon,
  FileDiffIcon,
  FileSearchIcon,
  FolderKanbanIcon,
  GaugeIcon,
  GlobeIcon,
  InboxIcon,
  LayersIcon,
  LayoutDashboardIcon,
  ListChecksIcon,
  MapIcon,
  MountainIcon,
  NetworkIcon,
  SearchIcon,
  ServerCogIcon,
  UserRoundIcon,
} from "lucide-react"

import { KmStone } from "@/components/marks"
import { reviewLabel, useWorkspace } from "@/components/workspace"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Kbd } from "@/components/ui/kbd"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar"
import { useWorkbench } from "@/lib/store"

interface Item {
  to: string
  label: string
  icon: ComponentType
  /** Lit when the address matches this test instead of the path alone. */
  match?: (path: string, search: URLSearchParams) => boolean
  badge?: number
}

function NavGroup({ label, items }: { label: string; items: Item[] }) {
  const { pathname } = useLocation()
  const [search] = useSearchParams()
  const { isMobile, setOpenMobile } = useSidebar()
  return (
    <SidebarGroup>
      <SidebarGroupLabel>{label}</SidebarGroupLabel>
      <SidebarGroupContent>
        <SidebarMenu>
          {items.map((item) => {
            const active = item.match
              ? item.match(pathname, search)
              : pathname === item.to
            return (
              <SidebarMenuItem key={item.label}>
                <SidebarMenuButton
                  isActive={active}
                  tooltip={item.label}
                  render={
                    <Link
                      to={item.to}
                      onClick={() => isMobile && setOpenMobile(false)}
                    />
                  }
                >
                  <item.icon />
                  <span>{item.label}</span>
                </SidebarMenuButton>
                {item.badge ? (
                  <SidebarMenuBadge className="font-mono">
                    {item.badge}
                  </SidebarMenuBadge>
                ) : null}
              </SidebarMenuItem>
            )
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  )
}

/** Picks the review the whole workspace works on. */
function ReviewSwitcher() {
  const { choices, active, setActive } = useWorkspace()
  const navigate = useNavigate()
  const { pathname } = useLocation()

  function pick(rid: string) {
    setActive(rid)
    // Stay on the same kind of page, now for the other review.
    if (pathname.startsWith("/reviews/")) navigate(`/reviews/${rid}`)
    else if (pathname === "/map") navigate(`/map?review=${rid}`)
    else navigate(`/dashboard?review=${rid}`)
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <SidebarMenuButton
            size="lg"
            className="data-popup-open:bg-sidebar-accent"
          >
            <span className="flex aspect-square size-8 items-center justify-center rounded-lg bg-primary font-mono text-xs font-semibold text-primary-foreground">
              {active ? reviewLabel(active) : "–"}
            </span>
            <span className="grid flex-1 text-left leading-tight">
              <span className="truncate text-sm font-medium">
                {active?.project.name ?? "No review yet"}
              </span>
              <span className="truncate text-xs text-muted-foreground">
                {active?.review.label ?? "Load the demo or upload a DPR"}
              </span>
            </span>
            <ChevronsUpDownIcon className="ml-auto" />
          </SidebarMenuButton>
        }
      />
      <DropdownMenuContent
        className="w-80 max-w-[calc(100vw-2rem)]"
        align="start"
      >
        <DropdownMenuGroup>
          <DropdownMenuLabel>Reviews</DropdownMenuLabel>
          {choices.map((c) => (
            <DropdownMenuItem
              key={c.review.id}
              onClick={() => pick(c.review.id)}
              className="gap-2"
            >
              <span className="flex size-6 shrink-0 items-center justify-center rounded-md border font-mono text-[10px]">
                {reviewLabel(c)}
              </span>
              <span className="grid min-w-0 flex-1">
                <span className="line-clamp-2 leading-snug">{c.project.name}</span>
                <span className="truncate text-xs text-muted-foreground">
                  {c.review.label} · {c.review.summary?.total ?? 0} observations
                </span>
              </span>
              {c.review.id === active?.review.id && <CheckIcon />}
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem onClick={() => navigate("/projects")}>
            <FolderKanbanIcon />
            All projects and uploads
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export function AppSidebar({ onSearch }: { onSearch: () => void }) {
  const { active, pending } = useWorkspace()
  const officer = useWorkbench((s) => s.officer)
  const rid = active?.review.id
  const tabIs = (tab: string) => (path: string, search: URLSearchParams) =>
    path === `/reviews/${rid}` && (search.get("tab") ?? "observations") === tab

  const overview: Item[] = [
    { to: "/dashboard", label: "Dashboard", icon: LayoutDashboardIcon },
    { to: "/map", label: "3D corridor map", icon: MountainIcon },
  ]
  const review: Item[] = [
    { to: "/board", label: "Needs decision", icon: InboxIcon, badge: pending },
    ...(rid
      ? [
          {
            to: `/reviews/${rid}`,
            label: "Findings",
            icon: ListChecksIcon,
            match: tabIs("observations"),
          },
          {
            to: `/reviews/${rid}?tab=map`,
            label: "Corridor and crossings",
            icon: MapIcon,
            match: tabIs("map"),
          },
          {
            to: `/reviews/${rid}?tab=coverage`,
            label: "Documents read",
            icon: LayersIcon,
            match: tabIs("coverage"),
          },
        ]
      : []),
  ]
  const pid = active?.project.id
  const respond: Item[] = rid
    ? [
        {
          to: `/reviews/${rid}?tab=changes`,
          label: "Replies and changes",
          icon: FileDiffIcon,
          match: tabIs("changes"),
        },
        {
          to: `/projects/${pid}`,
          label: "Letters and decision log",
          icon: FileSearchIcon,
          match: (p) => p === `/projects/${pid}`,
        },
      ]
    : []
  const portfolio: Item[] = [
    {
      to: "/projects",
      label: "Projects and uploads",
      icon: FolderKanbanIcon,
      match: (p) =>
        p === "/projects" ||
        (p.startsWith("/projects/") && p !== `/projects/${pid}`),
    },
    { to: "/insights", label: "Graph insights", icon: NetworkIcon },
  ]
  const evidence: Item[] = [
    { to: "/rules", label: "Rule pack", icon: BoxesIcon },
    { to: "/proof", label: "Proof", icon: GaugeIcon },
    { to: "/services", label: "Services", icon: ServerCogIcon },
  ]

  return (
    <Sidebar collapsible="icon" variant="inset">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton
              size="lg"
              tooltip="Dharatal home"
              render={<Link to="/" />}
            >
              <KmStone className="size-8! shrink-0 group-data-[collapsible=icon]:size-4!" />
              <span className="flex items-baseline gap-2 group-data-[collapsible=icon]:hidden">
                <span className="text-base font-semibold tracking-tight">
                  Dharatal
                </span>
                <span lang="hi" className="text-xs text-muted-foreground">
                  धरातल
                </span>
              </span>
            </SidebarMenuButton>
          </SidebarMenuItem>
          <SidebarMenuItem>
            <ReviewSwitcher />
          </SidebarMenuItem>
          <SidebarMenuItem>
            <SidebarMenuButton
              tooltip="Search"
              onClick={onSearch}
              className="text-muted-foreground"
            >
              <SearchIcon />
              <span>Search</span>
              <Kbd className="ml-auto">⌘K</Kbd>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <nav aria-label="Main" className="contents">
          <NavGroup label="Overview" items={overview} />
          <NavGroup
            label={active ? `Review · ${reviewLabel(active)}` : "Review"}
            items={review}
          />
          {respond.length > 0 && <NavGroup label="Respond" items={respond} />}
          <NavGroup label="Portfolio" items={portfolio} />
          <NavGroup label="Evidence" items={evidence} />
        </nav>
      </SidebarContent>
      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton tooltip="Officer" render={<Link to="/board" />}>
              <UserRoundIcon />
              <span className="grid leading-tight">
                <span className="truncate text-sm">
                  {officer.trim() || "Officer not named"}
                </span>
                <span className="truncate text-xs text-muted-foreground">
                  PIU reviewer · signs each decision
                </span>
              </span>
            </SidebarMenuButton>
          </SidebarMenuItem>
          <SidebarMenuItem>
            <SidebarMenuButton
              tooltip="Website"
              render={<Link to="/" />}
              className="text-muted-foreground"
            >
              <GlobeIcon />
              <span>About Dharatal</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
