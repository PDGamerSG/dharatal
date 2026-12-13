import { useRef, useState } from "react"
import { toast } from "sonner"
import { MessageSquareReplyIcon } from "lucide-react"

import { SeverityDot } from "@/components/marks"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { useLoad } from "@/hooks/use-load"
import {
  api,
  type Compliance,
  type ConsultantReply,
  type ReplyPosition,
} from "@/lib/api"
import { chainage, count } from "@/lib/format"
import { cn } from "@/lib/utils"

export const POSITION_LABEL: Record<ReplyPosition, string> = {
  complied: "Complied",
  partly_complied: "Partly complied",
  not_agreed: "Not agreed",
  clarified: "Clarified",
}

/** Uploads the register the consultant returned with replies filled in. */
export function UploadReplies({
  reviewId,
  onDone,
}: {
  reviewId: string
  onDone: () => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)

  async function upload(file: File) {
    setBusy(true)
    try {
      const out = await api.uploadReplies(reviewId, file)
      toast.success(
        `${count(out.imported, "reply", "replies")} imported${out.unknown ? `, ${count(out.unknown, "row")} did not match an observation` : ""}`
      )
      onDone()
    } catch (cause) {
      toast.error(
        cause instanceof Error ? cause.message : "The replies were not imported"
      )
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ""
    }
  }

  return (
    <>
      <input
        ref={input}
        type="file"
        accept=".xlsx,.xlsm"
        className="sr-only"
        aria-label="Consultant's returned register"
        onChange={(event) => {
          const file = event.target.files?.[0]
          if (file) void upload(file)
        }}
      />
      <Button
        variant="outline"
        disabled={busy}
        onClick={() => input.current?.click()}
      >
        {busy ? (
          <Spinner data-icon="inline-start" />
        ) : (
          <MessageSquareReplyIcon data-icon="inline-start" />
        )}
        Import replies
      </Button>
    </>
  )
}

/** The consultant's reply to an observation, on the observation panel. */
export function ReplyNote({ reply }: { reply: ConsultantReply }) {
  return (
    <section
      className="flex flex-col gap-1.5 rounded-lg border bg-muted p-3"
      aria-label="Consultant's reply"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold">
          Consultant's reply to R{reply.to_revision}
        </h3>
        <Badge
          variant={
            reply.position === "complied"
              ? "settled"
              : reply.position === "not_agreed"
                ? "major"
                : "outline"
          }
        >
          {POSITION_LABEL[reply.position]}
        </Badge>
      </div>
      {reply.reply && (
        <p className="max-w-[72ch] text-sm/relaxed">{reply.reply}</p>
      )}
    </section>
  )
}

const OUTCOME: Record<
  keyof Compliance["counts"],
  { label: string; lead: string; tone?: "critical" | "settled" }
> = {
  not_borne_out: {
    label: "Claimed complied, found again",
    lead: "The consultant says these are complied with, but the checks find them in this submission.",
    tone: "critical",
  },
  disputed: {
    label: "Not agreed, found again",
    lead: "The consultant disagrees. The officer decides.",
  },
  still_open: {
    label: "Partly complied, found again",
    lead: "Part of the correction is still to come.",
  },
  no_reply: {
    label: "No reply, found again",
    lead: "Raised earlier, not answered, and still in the DPR.",
  },
  verified: {
    label: "Claims borne out",
    lead: "Replied complied and not found again.",
    tone: "settled",
  },
  resolved_anyway: {
    label: "Resolved despite the reply",
    lead: "Not agreed or clarified, but no longer found.",
  },
  resolved_without_reply: {
    label: "Resolved without a reply",
    lead: "Not answered, but no longer found.",
  },
}
const ORDER = Object.keys(OUTCOME) as (keyof Compliance["counts"])[]

/** Whether the consultant's replies to the earlier submission are borne out by this one. */
export function ComplianceCheck({
  reviewId,
  earlierId,
}: {
  reviewId: string
  earlierId: string
}) {
  const { data, error } = useLoad(
    () => api.compliance(reviewId, earlierId),
    `compliance:${reviewId}:${earlierId}`
  )
  if (error) return <p className="text-sm text-muted-foreground">{error}</p>
  if (!data) return <Skeleton className="h-32" />
  if (data.replies === 0) {
    return (
      <p className="rounded-lg border bg-sheet px-3 py-2 text-sm text-muted-foreground">
        No reply from the consultant to R{data.from.revision} is on record. Open
        R{data.from.revision} and use <b>Import replies</b> with the register
        the consultant returned.
      </p>
    )
  }
  const shown = ORDER.filter(
    (k) => (data.counts[k] ?? 0) > 0 && k !== "resolved_without_reply"
  )
  return (
    <div className="flex flex-col gap-4" data-testid="compliance">
      <p className="text-sm">
        {count(data.replies, "reply", "replies")} to R{data.from.revision}.{" "}
        {data.counts.not_borne_out ? (
          <span className="font-semibold text-critical">
            {data.counts.not_borne_out} claimed complied but found again.
          </span>
        ) : (
          "Every claim of compliance is borne out."
        )}
      </p>
      <div className="grid gap-4 lg:grid-cols-2">
        {shown.map((k) => {
          const rows = data.rows.filter((r) => r.outcome === k)
          return (
            <section key={k} className="flex min-w-0 flex-col gap-1.5">
              <h4
                className={cn(
                  "text-sm font-semibold",
                  OUTCOME[k].tone === "critical" && "text-critical",
                  OUTCOME[k].tone === "settled" && "text-settled"
                )}
              >
                {OUTCOME[k].label}: {rows.length}
              </h4>
              <p className="text-xs text-muted-foreground">{OUTCOME[k].lead}</p>
              <ul className="divide-y rounded-lg border bg-sheet">
                {rows.slice(0, 30).map((r) => (
                  <li
                    key={r.id}
                    className="flex items-start gap-2 px-2.5 py-2 text-sm/snug"
                  >
                    <SeverityDot severity={r.severity} className="mt-1.5" />
                    <span className="flex min-w-0 flex-col gap-0.5">
                      <span>{r.title}</span>
                      <span className="text-xs text-muted-foreground">
                        {r.check_id}
                        {r.chainage !== null
                          ? `, Ch. ${chainage(r.chainage)}`
                          : ""}
                        {r.reply ? `. Reply: “${r.reply.slice(0, 140)}”` : ""}
                      </span>
                    </span>
                  </li>
                ))}
              </ul>
              {rows.length > 30 && (
                <p className="text-xs text-muted-foreground">…and {rows.length - 30} more in the register.</p>
              )}
            </section>
          )
        })}
      </div>
    </div>
  )
}
