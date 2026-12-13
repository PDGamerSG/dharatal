import { useEffect, useState } from "react"
import { useNavigate } from "react-router"
import {
  BoxesIcon,
  FolderKanbanIcon,
  GaugeIcon,
  GlobeIcon,
  InboxIcon,
  LayoutDashboardIcon,
  MountainIcon,
  NetworkIcon,
  ServerCogIcon,
} from "lucide-react"

import { SeverityDot } from "@/components/marks"
import { useWorkspace } from "@/components/workspace"
import { Command, CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command"
import { api, type Observation } from "@/lib/api"
import { chainage } from "@/lib/format"

const PAGES = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboardIcon },
  { to: "/board", label: "Needs decision", icon: InboxIcon },
  { to: "/map", label: "3D corridor map", icon: MountainIcon },
  { to: "/projects", label: "Projects and uploads", icon: FolderKanbanIcon },
  { to: "/insights", label: "Graph insights", icon: NetworkIcon },
  { to: "/rules", label: "Rule pack", icon: BoxesIcon },
  { to: "/proof", label: "Proof", icon: GaugeIcon },
  { to: "/services", label: "Services", icon: ServerCogIcon },
  { to: "/", label: "About Dharatal", icon: GlobeIcon },
]

/** ⌘K: jump to a page or to any finding of the review being worked on, by title, check, clause or chainage. */
export function CommandMenu({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const navigate = useNavigate()
  const { active } = useWorkspace()
  const rid = active?.review.id ?? null
  const [loaded, setLoaded] = useState<{ rid: string; items: Observation[] } | null>(null)

  useEffect(() => {
    function key(event: KeyboardEvent) {
      if (event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault()
        onOpenChange(!open)
      }
    }
    window.addEventListener("keydown", key)
    return () => window.removeEventListener("keydown", key)
  }, [open, onOpenChange])

  useEffect(() => {
    if (!open || !rid || loaded?.rid === rid) return
    let live = true
    api
      .review(rid)
      .then((row) => live && setLoaded({ rid, items: row.result?.observations ?? [] }))
      .catch(() => live && setLoaded({ rid, items: [] }))
    return () => {
      live = false
    }
  }, [open, rid, loaded])

  function go(to: string) {
    onOpenChange(false)
    navigate(to)
  }

  const findings = loaded?.rid === rid ? loaded.items : []

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} title="Search" description="Jump to a page or a finding" className="sm:max-w-2xl">
      <Command>
        <CommandInput placeholder="Search findings by title, check, clause or chainage, or a page…" />
        <CommandList>
          <CommandEmpty>Nothing matches.</CommandEmpty>
          <CommandGroup heading="Pages">
            {PAGES.map((page) => (
              <CommandItem key={page.to} value={`page ${page.label}`} onSelect={() => go(page.to)}>
                <page.icon />
                {page.label}
              </CommandItem>
            ))}
          </CommandGroup>
          {findings.length > 0 && (
            <CommandGroup heading={`Findings in ${active?.project.name ?? "this review"} · R${active?.review.revision ?? ""}`}>
              {findings.map((o) => (
                <CommandItem
                  key={o.id}
                  value={`${o.title} ${o.check_id} ${o.requirement.ref ?? ""} ${chainage(o.chainage)} ${o.id}`}
                  onSelect={() => go(`/reviews/${rid}?o=${o.id}`)}
                >
                  <SeverityDot severity={o.severity} className="self-start mt-1.5 sm:self-center sm:mt-0" />
                  {/* On a phone the check and chainage go under the title, so the title keeps the width. */}
                  <span className="flex min-w-0 flex-1 flex-col sm:flex-row sm:items-center sm:gap-3">
                    <span className="line-clamp-2 sm:truncate">{o.title}</span>
                    <span className="shrink-0 font-mono text-[11px] text-muted-foreground sm:ml-auto">
                      {o.check_id}
                      {o.chainage !== null ? ` · ${chainage(o.chainage)}` : ""}
                    </span>
                  </span>
                </CommandItem>
              ))}
            </CommandGroup>
          )}
        </CommandList>
      </Command>
    </CommandDialog>
  )
}
