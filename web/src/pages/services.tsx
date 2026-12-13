import { useState } from "react"
import { ActivityIcon, CheckIcon, MinusIcon, XIcon } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useLoad } from "@/hooks/use-load"
import { useTitle } from "@/hooks/use-title"
import { api, type Services } from "@/lib/api"
import { count } from "@/lib/format"

type Probe = { ok: boolean; ms: number; detail: string } | undefined

function State({ on, probe }: { on: boolean; probe?: Probe }) {
  if (!on)
    return (
      <span className="flex items-center gap-1.5 text-muted-foreground">
        <MinusIcon className="size-4" />
        Off
      </span>
    )
  if (probe && !probe.ok)
    return (
      <span className="flex items-center gap-1.5 text-critical">
        <XIcon className="size-4" />
        Not answering
      </span>
    )
  return (
    <span className="flex items-center gap-1.5 text-settled">
      <CheckIcon className="size-4" />
      {probe ? `Answered in ${probe.ms} ms` : "On"}
    </span>
  )
}

function rows(s: Services) {
  return [
    {
      name: "Translation into ten Indian languages",
      via: "Sarvam AI, mayura:v1",
      on: s.sarvam.translation,
      probe: s.sarvam.probe as Probe,
    },
    {
      name: "Read-out and dictation",
      via: "Sarvam AI, bulbul and saaras",
      on: s.sarvam.speech,
    },
    {
      name: "Scanned pages",
      via: `Sarvam Vision${s.sarvam.ocr_max_pages ? `, up to ${s.sarvam.ocr_max_pages} pages a review` : ""}`,
      on: s.sarvam.ocr,
    },
    {
      name: "Wording and free questions",
      via: s.language_model.provider ?? "Language model",
      on: s.language_model.configured,
      probe: s.language_model.probe as Probe,
    },
    {
      name: "Review graph, Insights, Links and Ask",
      via: s.graph.connected
        ? `Neo4j: ${count(s.graph.projects ?? 0, "project")}, ${count(s.graph.findings ?? 0, "finding")}`
        : "Neo4j",
      on: s.graph.enabled,
      probe:
        (s.graph.probe as Probe) ??
        (s.graph.enabled && !s.graph.connected
          ? { ok: false, ms: 0, detail: s.graph.error ?? "" }
          : undefined),
    },
    {
      name: "Ground layer from a map server",
      via: "Overpass",
      on: s.ground.online,
    },
    {
      name: "Sign-in",
      via: "Password on every page",
      on: s.deployment.sign_in,
    },
  ]
}

export function ServicesPage() {
  useTitle("Services")
  const [probe, setProbe] = useState(false)
  const { data, error, reload } = useLoad(
    () => api.services(probe),
    `services:${probe}`
  )
  const [busy, setBusy] = useState(false)

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1.5">
          <p className="eyebrow">System status</p>
          <h1 className="text-3xl font-semibold tracking-tight">Services</h1>
          <p className="text-sm/relaxed text-muted-foreground">
            The checks need none of these. Each one adds a feature when it is
            configured on the server.
          </p>
        </div>
        <Button
          variant="outline"
          disabled={busy}
          onClick={async () => {
            setBusy(true)
            if (probe) await reload()
            else setProbe(true)
            setBusy(false)
          }}
        >
          {busy ? (
            <Spinner data-icon="inline-start" />
          ) : (
            <ActivityIcon data-icon="inline-start" />
          )}
          Test the connections
        </Button>
      </header>
      {error && <p className="text-sm text-critical">{error}</p>}
      {!data && !error && <Skeleton className="h-72" />}
      {data && (
        <>
          <div className="surface overflow-hidden" data-testid="services">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Feature</TableHead>
                  <TableHead>Through</TableHead>
                  <TableHead>State</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows(data).map((r) => (
                  <TableRow key={r.name}>
                    <TableCell className="font-medium">{r.name}</TableCell>
                    <TableCell className="text-muted-foreground">
                      {r.via}
                    </TableCell>
                    <TableCell title={r.probe?.detail}>
                      <State on={r.on} probe={r.probe} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <div className="flex flex-wrap gap-2 text-sm">
            <Badge variant="outline">Engine {data.version}</Badge>
            {data.deployment.render && (
              <Badge variant="outline">
                Render
                {data.deployment.service ? `: ${data.deployment.service}` : ""}
                {data.deployment.commit ? ` at ${data.deployment.commit}` : ""}
              </Badge>
            )}
            <Badge variant="outline">
              Storage: {count(data.storage.projects, "project")}, {data.storage.free_gb}{" "}
              of {data.storage.total_gb} GB free
            </Badge>
          </div>
        </>
      )}
    </div>
  )
}
