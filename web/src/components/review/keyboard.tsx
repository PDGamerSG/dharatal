import { useEffect, useRef, useState } from "react"
import { KeyboardIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import type { Decision, Observation } from "@/lib/api"

export const KEYS: { keys: string[]; what: string }[] = [
  { keys: ["j"], what: "Next observation in the list" },
  { keys: ["k"], what: "Previous observation" },
  { keys: ["a"], what: "Accept the open observation" },
  { keys: ["f"], what: "Refer it for a second opinion" },
  { keys: ["r"], what: "Write a remark (needed to reject)" },
  { keys: ["u"], what: "Undo the decision" },
  { keys: ["?"], what: "Show these keys" },
]

function typing(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null
  if (!el) return false
  return el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) || el.getAttribute("role") === "combobox"
}

/** Keys for working down the observation list without the mouse. Off while typing or while a dialog is open. */
export function useTriageKeys({
  active,
  shown,
  selected,
  select,
  decide,
}: {
  active: boolean
  shown: Observation[]
  selected: string | null
  select: (id: string | null) => void
  decide: (ids: string[], status: Decision, remark: string) => Promise<boolean>
}) {
  const [help, setHelp] = useState(false)
  const state = useRef({ shown, selected, select, decide })
  useEffect(() => {
    state.current = { shown, selected, select, decide }
  })

  useEffect(() => {
    if (!active) return
    function onKey(event: KeyboardEvent) {
      if (event.metaKey || event.ctrlKey || event.altKey || typing(event.target)) return
      if (document.querySelector("[role=dialog], [role=alertdialog], [role=menu]")) return
      const { shown, selected, select, decide } = state.current
      const at = shown.findIndex((o) => o.id === selected)
      const current = at >= 0 ? shown[at] : null
      const move = (step: number) => {
        if (!shown.length) return
        const next = shown[at < 0 ? 0 : Math.min(shown.length - 1, Math.max(0, at + step))]
        select(next.id)
        requestAnimationFrame(() =>
          document.querySelector(`[data-observation="${next.id}"]`)?.scrollIntoView({ block: "nearest" }),
        )
      }
      switch (event.key) {
        case "j":
          move(1)
          break
        case "k":
          move(-1)
          break
        case "a":
          if (current) void decide([current.id], "accepted", "").then((ok) => ok && move(1))
          break
        case "f":
          if (current) void decide([current.id], "referred", "").then((ok) => ok && move(1))
          break
        case "u":
          if (current && current.status !== "pending_review") void decide([current.id], "pending_review", "")
          break
        case "r":
          document.getElementById("remark")?.focus()
          break
        case "?":
          setHelp(true)
          break
        default:
          return
      }
      event.preventDefault()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [active])

  return { help, setHelp }
}

export function KeyboardHelp({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <>
      <Button variant="ghost" size="sm" onClick={() => onOpenChange(true)} aria-label="Keyboard shortcuts">
        <KeyboardIcon data-icon="inline-start" />
        Keys
      </Button>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Keyboard shortcuts</DialogTitle>
            <DialogDescription>Work down the list without the mouse. Keys do nothing while you type.</DialogDescription>
          </DialogHeader>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm" data-testid="keyboard-help">
            {KEYS.map((k) => (
              <div key={k.what} className="contents">
                <dt>
                  {k.keys.map((key) => (
                    <kbd key={key} className="rounded border bg-muted px-1.5 py-0.5 font-mono text-xs">
                      {key}
                    </kbd>
                  ))}
                </dt>
                <dd className="text-muted-foreground">{k.what}</dd>
              </div>
            ))}
          </dl>
        </DialogContent>
      </Dialog>
    </>
  )
}
