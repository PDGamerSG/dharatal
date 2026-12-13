import { useState } from "react"
import { toast } from "sonner"
import { ExternalLinkIcon, FileTextIcon, MapPinIcon, MousePointerClickIcon, SheetIcon } from "lucide-react"

import { EvidencePage } from "@/components/review/evidence-page"
import { DictateButton, LanguagePanel } from "@/components/review/language-panel"
import { ReplyNote } from "@/components/review/replies"
import { DecisionBadge, SeverityBadge } from "@/components/marks"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Separator } from "@/components/ui/separator"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { api, type Decision, type DocumentInfo, type Evidence, type Observation } from "@/lib/api"
import { CATEGORY_HINT, CATEGORY_LABEL, chainage, crore, DECISION_LABEL, rupees, when } from "@/lib/format"
import { useWorkbench } from "@/lib/store"
import { cn } from "@/lib/utils"

interface Props {
  reviewId: string
  observation: Observation | null
  documents: DocumentInfo[]
  languageModel: boolean
  languages: boolean
  onDecide: (ids: string[], status: Decision, remark: string) => Promise<boolean>
  onShowOnMap: (lon: number, lat: number) => void
}

function place(e: Evidence): string {
  if (e.kind === "ground") return "Open map data"
  const parts = [e.doc_name ?? ""]
  if (e.page) parts.push(`page ${e.page}`)
  if (e.sheet) parts.push(`sheet ${e.sheet}`)
  if (e.cell) parts.push(`cell ${e.cell}`)
  return parts.filter(Boolean).join(", ")
}

const CLAUSE_NOTE = {
  cross_checked: { label: "Clause cross-checked", variant: "settled" },
  to_verify: { label: "Clause number to verify", variant: "major" },
} as const

export function ObservationDetail(props: Props) {
  if (!props.observation) {
    return (
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <MousePointerClickIcon />
          </EmptyMedia>
          <EmptyTitle>Pick an observation</EmptyTitle>
          <EmptyDescription>
            The page it came from opens here, with the cited row outlined, next to the requirement and the action.
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }
  // Keyed, so the remark and the evidence in view start afresh for each observation.
  return <Detail key={props.observation.id} {...props} observation={props.observation} />
}

function Detail({ reviewId, observation, documents, languageModel, languages, onDecide, onShowOnMap }: Props & { observation: Observation }) {
  const { officer, setOfficer } = useWorkbench()
  const [focus, setFocus] = useState(0)
  const [remark, setRemark] = useState(observation.remark ?? "")
  const [needRemark, setNeedRemark] = useState(false)
  const [busy, setBusy] = useState<Decision | null>(null)
  const [wording, setWording] = useState<{ text: string | null; reason: string } | null>(null)
  const [wordingBusy, setWordingBusy] = useState(false)
  const [kept, setKept] = useState<string | null>(observation.wording ?? null)

  const o = observation
  const evidence = o.evidence
  const current = evidence[Math.min(focus, evidence.length - 1)]
  const doc = current?.doc_id ? documents.find((d) => d.id === current.doc_id) : undefined
  const samePage = current ? evidence.filter((e) => e.doc_id === current.doc_id && e.page === current.page) : []
  const clause = o.requirement.status !== "n/a" ? CLAUSE_NOTE[o.requirement.status] : null

  async function decide(status: Decision) {
    if (status === "rejected" && !remark.trim()) {
      setNeedRemark(true)
      return
    }
    setBusy(status)
    const ok = await onDecide([o.id], status, remark.trim())
    setBusy(null)
    if (ok && status === "pending_review") setRemark("")
  }

  async function reword() {
    setWordingBusy(true)
    try {
      const answer = await api.wording(reviewId, o.id)
      setWording({ text: answer.accepted ? answer.wording : null, reason: answer.reason })
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "The wording was not drafted")
    } finally {
      setWordingBusy(false)
    }
  }

  async function keep(text: string) {
    try {
      const answer = await api.keepWording(reviewId, o.id, text)
      setKept(answer.wording)
      if (answer.wording) setWording(null)
      toast.success(answer.wording ? "The letter will use this wording" : "The letter will use the title")
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "The wording was not saved")
    }
  }

  return (
    <article className="flex flex-col gap-5 rounded-lg border bg-sheet p-4 sm:p-5">
      <header className="flex flex-col gap-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <SeverityBadge severity={o.severity} />
          <Badge variant="outline" title={CATEGORY_HINT[o.category]}>
            {CATEGORY_LABEL[o.category]}
          </Badge>
          <Badge variant="outline">{o.check_id}</Badge>
          {o.chainage !== null && <Badge variant="stone">Ch. {chainage(o.chainage)}</Badge>}
          <DecisionBadge status={o.status} />
        </div>
        <h2 className="text-lg/snug font-semibold text-balance">{o.title}</h2>
        {o.detail !== o.title && <p className="max-w-[72ch] text-sm/relaxed">{o.detail}</p>}
      </header>

      <dl className="grid gap-x-8 gap-y-4 md:grid-cols-2">
        <div className="flex flex-col gap-1">
          <dt className="text-xs text-muted-foreground">Requirement</dt>
          <dd className="flex flex-col gap-1.5 text-sm/relaxed">
            {o.requirement.ref && <span className="font-medium">{o.requirement.ref}</span>}
            {o.requirement.text && <span>{o.requirement.text}</span>}
            {!o.requirement.ref && !o.requirement.text && (
              <span>
                {o.requirement.basis === "arithmetic"
                  ? "The figure must equal the sum or product of its parts."
                  : o.requirement.basis === "ground"
                    ? "Every watercourse, railway and road the alignment crosses needs a structure or a stated treatment."
                    : "The same fact must read the same in every volume."}
              </span>
            )}
            {clause && <Badge variant={clause.variant}>{clause.label}</Badge>}
          </dd>
        </div>
        <div className="flex flex-col gap-1">
          <dt className="text-xs text-muted-foreground">Action for the consultant</dt>
          <dd className="text-sm/relaxed">{o.action}</dd>
        </div>
      </dl>

      <section className="flex flex-col gap-2.5">
        <h3 className="text-sm font-semibold">Evidence</h3>
        <ul className="flex flex-col gap-1">
          {evidence.map((e, index) => {
            const Icon = e.kind === "ground" ? MapPinIcon : e.sheet ? SheetIcon : FileTextIcon
            return (
              <li key={index}>
                <button
                  type="button"
                  onClick={() => setFocus(index)}
                  aria-pressed={index === focus}
                  className={cn(
                    "flex w-full items-start gap-2.5 rounded-md border border-transparent px-2.5 py-2 text-left text-sm outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50",
                    index === focus && "border-border bg-muted",
                  )}
                >
                  <Icon className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                  <span className="flex min-w-0 flex-col gap-0.5">
                    <span>
                      {e.label}
                      {e.value && e.kind !== "ground" && <span className="font-semibold">: {e.value}</span>}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {place(e)}
                      {e.caption ? `. ${e.caption}` : ""}
                    </span>
                  </span>
                </button>
              </li>
            )
          })}
        </ul>

        {current?.kind === "document" && current.page && doc?.meta?.ocr_pages?.includes(current.page) && (
          <p className="text-xs text-muted-foreground">
            This page is a scan. Its text was read by OCR (Sarvam Vision): check the value against the image.
          </p>
        )}
        {current?.kind === "document" && doc?.format === "pdf" && current.page && (
          <EvidencePage key={`${doc.id}:${current.page}`} reviewId={reviewId} document={doc} page={current.page} marks={samePage} focus={current} />
        )}
        {current?.kind === "document" && current.sheet && (
          <div className="rounded-lg border bg-muted p-3 text-sm">
            <div className="text-xs text-muted-foreground">
              {current.doc_name}, sheet {current.sheet}
              {current.caption ? `, ${current.caption}` : ""}
            </div>
            <div className="mt-2 inline-flex items-stretch overflow-hidden rounded-sm border bg-sheet">
              <span className="border-r bg-secondary px-2.5 py-1.5 text-xs font-medium text-muted-foreground">{current.cell ?? `Row ${current.row}`}</span>
              <span className="px-3 py-1.5 font-medium outline-2 -outline-offset-2 outline-stone">{current.value ?? current.snippet}</span>
            </div>
          </div>
        )}
        {current?.kind === "ground" && current.lat !== null && current.lon !== null && (
          <div className="flex flex-col gap-2 rounded-lg border bg-muted p-3 text-sm">
            <p>{current.value}</p>
            <p className="text-xs text-muted-foreground">{current.snippet}</p>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" size="sm" onClick={() => onShowOnMap(current.lon as number, current.lat as number)}>
                <MapPinIcon data-icon="inline-start" />
                Show on the corridor map
              </Button>
              {current.url && (
                <Button variant="ghost" size="sm" nativeButton={false} render={<a href={current.url} target="_blank" rel="noreferrer" />}>
                  <ExternalLinkIcon data-icon="inline-start" />
                  Open the map feature
                </Button>
              )}
            </div>
          </div>
        )}
      </section>

      {languageModel && (
        <section className="flex flex-col gap-2">
          <div className="flex items-center gap-3">
            <h3 className="text-sm font-semibold">Wording for the letter</h3>
            <Button variant="outline" size="xs" disabled={wordingBusy} onClick={reword}>
              {wordingBusy && <Spinner data-icon="inline-start" />}
              Draft wording
            </Button>
          </div>
          {kept && (
            <div className="flex flex-col items-start gap-1.5" data-testid="kept-wording">
              <p className="max-w-[72ch] text-sm/relaxed">
                <span className="font-medium">In the letter: </span>
                {kept}
              </p>
              <Button variant="ghost" size="xs" onClick={() => keep("")}>
                Use the title instead
              </Button>
            </div>
          )}
          {wording && (
            <div className="flex flex-col items-start gap-1.5">
              <p className="max-w-[72ch] text-sm/relaxed">
                {wording.text ?? `No wording was drafted. ${wording.reason}`}
              </p>
              {wording.text && (
                <Button variant="outline" size="xs" onClick={() => keep(wording.text as string)}>
                  Use in the letter
                </Button>
              )}
            </div>
          )}
        </section>
      )}

      {languages && <LanguagePanel reviewId={reviewId} observationId={o.id} />}

      {o.reply && <ReplyNote reply={o.reply} />}

      {o.impact && Math.round(o.impact.amount) !== 0 && (
        <p className="text-sm" data-testid="impact">
          <span className="font-medium">Effect on the estimate:</span> {o.impact.amount > 0 ? "overstated" : "understated"} by{" "}
          {rupees(o.impact.amount)} ({o.impact.how}).
        </p>
      )}

      {o.cost && (
        <section className="flex flex-col gap-1.5 rounded-lg border border-critical/30 bg-critical/5 p-3" aria-label="Cost of the omission">
          <h3 className="text-sm font-semibold">
            Cost if added during construction: {o.cost.low === o.cost.high ? crore(o.cost.low) : `${crore(o.cost.low)} to ${crore(o.cost.high)}`}
          </h3>
          <ul className="flex flex-col gap-0.5 text-xs text-muted-foreground">
            {o.cost.options.map((x) => (
              <li key={x.structure}>
                As a {x.structure}: {crore(x.cost)}, from “{x.item}” in {x.doc_name} ({x.how}).
              </li>
            ))}
          </ul>
        </section>
      )}

      <Separator />

      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-sm font-semibold">Officer's decision</h3>
          {o.decided_at && o.status !== "pending_review" && (
            <span className="text-xs text-muted-foreground">
              {DECISION_LABEL[o.status]} by {o.officer} on {when(o.decided_at)}
            </span>
          )}
        </div>
        <FieldGroup className="grid gap-3 md:grid-cols-[220px_1fr]">
          <Field>
            <FieldLabel htmlFor="officer">Officer</FieldLabel>
            <Input id="officer" value={officer} placeholder="Name and designation" onChange={(event) => setOfficer(event.target.value)} />
          </Field>
          <Field data-invalid={needRemark || undefined}>
            <div className="flex items-center justify-between gap-2">
              <FieldLabel htmlFor="remark">Remark</FieldLabel>
              {languages && (
                <DictateButton
                  onText={(text) => {
                    setRemark((before) => (before.trim() ? `${before.trim()} ${text}` : text))
                    setNeedRemark(false)
                  }}
                />
              )}
            </div>
            <Textarea
              id="remark"
              rows={2}
              value={remark}
              aria-invalid={needRemark || undefined}
              placeholder="Needed when you reject an observation"
              onChange={(event) => {
                setRemark(event.target.value)
                setNeedRemark(false)
              }}
            />
            {needRemark && <FieldDescription>Say why the observation does not hold, then reject it.</FieldDescription>}
          </Field>
        </FieldGroup>
        <div className="flex flex-wrap gap-2">
          <Button disabled={busy !== null} onClick={() => decide("accepted")}>
            {busy === "accepted" && <Spinner data-icon="inline-start" />}
            Accept
          </Button>
          <Button variant="outline" disabled={busy !== null} onClick={() => decide("rejected")}>
            {busy === "rejected" && <Spinner data-icon="inline-start" />}
            Reject
          </Button>
          <Button variant="outline" disabled={busy !== null} onClick={() => decide("referred")}>
            {busy === "referred" && <Spinner data-icon="inline-start" />}
            Refer
          </Button>
          {o.status !== "pending_review" && (
            <Button variant="ghost" disabled={busy !== null} onClick={() => decide("pending_review")}>
              Undo decision
            </Button>
          )}
        </div>
        <p className="text-xs text-muted-foreground">{o.note} A rejected observation is left out of the letter to the consultant.</p>
      </section>
    </article>
  )
}
