import { useState } from "react"
import { toast } from "sonner"
import { ChevronRightIcon, MessageSquareTextIcon, SendIcon, Volume2Icon } from "lucide-react"

import { DictateButton } from "@/components/review/language-panel"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useLoad } from "@/hooks/use-load"
import { api, type AskAnswer } from "@/lib/api"
import { chainage } from "@/lib/format"
import { useWorkbench } from "@/lib/store"

function cell(column: string, value: unknown): string {
  if (value === null || value === undefined) return ""
  if (typeof value === "number" && /chainage/.test(column)) return chainage(value)
  if (Array.isArray(value)) return value.map((v) => cell("", v)).join(", ")
  if (typeof value === "object") return JSON.stringify(value)
  return String(value)
}

function heading(column: string): string {
  // from_crore -> "From (₹ crore)"; chainage_m -> "Chainage"; length_km -> "Length (km)"
  const unit = column.match(/_(crore|lakh|km|ha|pct|msa)$/)?.[1]
  const base = column.replace(/_m$/, "").replace(/_(crore|lakh|km|ha|pct|msa)$/, "").replace(/_/g, " ")
  const label = base.charAt(0).toUpperCase() + base.slice(1)
  if (!unit) return label
  const shown = { crore: "₹ crore", lakh: "₹ lakh", km: "km", ha: "ha", pct: "%", msa: "msa" }[unit]
  return `${label} (${shown})`
}

/** Questions to the Neo4j review graph: suggested ones, or free ones that the language model turns into a read-only query. */
export function AskPanel({ reviewId }: { reviewId?: string }) {
  const { language } = useWorkbench()
  const { data: health } = useLoad(api.health, "health")
  const [speaking, setSpeaking] = useState(false)

  async function listen(text: string, lang: string) {
    setSpeaking(true)
    try {
      await new Audio(URL.createObjectURL(await api.speak(text, lang))).play()
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "The read-out failed")
    } finally {
      setSpeaking(false)
    }
  }
  const { data: setup, error: setupError } = useLoad(() => api.askSuggestions(reviewId), `ask:${reviewId ?? "all"}`)
  const [question, setQuestion] = useState("")
  const [busy, setBusy] = useState<string | null>(null)
  const [answer, setAnswer] = useState<AskAnswer | null>(null)
  const [failure, setFailure] = useState<string | null>(null)

  async function run(body: { question?: string; suggestion?: string }) {
    setBusy(body.suggestion ?? "free")
    setFailure(null)
    try {
      setAnswer(await api.ask({ review: reviewId, lang: language, ...body }))
    } catch (cause) {
      setAnswer(null)
      setFailure(cause instanceof Error ? cause.message : "The question was not answered")
    } finally {
      setBusy(null)
    }
  }

  if (setupError) {
    return (
      <Alert>
        <AlertTitle>Questions are not available</AlertTitle>
        <AlertDescription>{setupError}</AlertDescription>
      </Alert>
    )
  }
  if (!setup) return <Skeleton className="h-40" />
  if (!setup.enabled) {
    return (
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <MessageSquareTextIcon />
          </EmptyMedia>
          <EmptyTitle>Questions need the review graph</EmptyTitle>
          <EmptyDescription>Set NEO4J_URI on the server to ask questions of the reviews.</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  return (
    <section className="flex flex-col gap-4" aria-label="Ask the review">
      <div className="flex flex-col gap-2">
        <span className="text-xs text-muted-foreground">Suggested questions</span>
        <div className="flex flex-wrap gap-2">
          {setup.suggestions.map((s) => (
            <Button key={s.id} variant="outline" size="sm" disabled={busy !== null} onClick={() => run({ suggestion: s.id })}>
              {busy === s.id && <Spinner data-icon="inline-start" />}
              {s.question}
            </Button>
          ))}
        </div>
      </div>

      {setup.free_questions ? (
        <form
          className="flex flex-col gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            if (question.trim()) void run({ question: question.trim() })
          }}
        >
          <label htmlFor="ask-question" className="text-xs text-muted-foreground">
            Or ask in your own words, in English or an Indian language
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <Input
              id="ask-question"
              value={question}
              maxLength={500}
              className="min-w-64 flex-1"
              placeholder={reviewId ? "Which bridges between km 10 and 20 have a finding?" : "Which consultant has the most critical findings?"}
              onChange={(event) => setQuestion(event.target.value)}
            />
            <DictateButton
              english
              label="Speak"
              ariaLabel="Speak the question"
              onText={(text) => {
                setQuestion(text)
                toast.info("Question taken from speech")
              }}
            />
            <Button type="submit" disabled={busy !== null || !question.trim()}>
              {busy === "free" ? <Spinner data-icon="inline-start" /> : <SendIcon data-icon="inline-start" />}
              Ask
            </Button>
          </div>
        </form>
      ) : (
        <p className="text-xs text-muted-foreground">Free questions need a language model (set SARVAM_API_KEY).</p>
      )}

      {failure && (
        <Alert variant="destructive">
          <AlertTitle>No answer</AlertTitle>
          <AlertDescription>{failure}</AlertDescription>
        </Alert>
      )}

      {answer && (
        <div className="flex flex-col gap-3 rounded-lg border bg-sheet p-4" data-testid="ask-answer">
          <div className="flex flex-col gap-1">
            <span className="text-xs text-muted-foreground">{answer.question}</span>
            <div className="flex items-start gap-2">
              <p className="text-sm/relaxed font-medium">{answer.answer}</p>
              {health?.languages && (
                <Button
                  variant="ghost"
                  size="xs"
                  disabled={speaking}
                  aria-label="Listen to the answer"
                  onClick={() => listen(answer.answer, answer.answer_accepted ? language : "en-IN")}
                >
                  {speaking ? <Spinner data-icon="inline-start" /> : <Volume2Icon data-icon="inline-start" />}
                  Listen
                </Button>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant="outline">{answer.source === "suggested" ? "Fixed query" : "Query written by the language model"}</Badge>
              {!answer.answer_accepted && answer.source === "model" && <Badge variant="major">{answer.answer_note}</Badge>}
              <span className="text-xs text-muted-foreground">
                {answer.rows.length} row{answer.rows.length === 1 ? "" : "s"}
                {answer.truncated ? " (first 100)" : ""}
              </span>
            </div>
          </div>
          {answer.rows.length > 0 && (
            <div className="max-h-96 overflow-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    {answer.columns.map((c) => (
                      <TableHead key={c}>{heading(c)}</TableHead>
                    ))}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {answer.rows.map((row, i) => (
                    <TableRow key={i}>
                      {row.map((value, j) => (
                        <TableCell key={j} className="max-w-md whitespace-normal">
                          {cell(answer.columns[j], value)}
                        </TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
          <details className="group text-xs">
            <summary className="flex cursor-pointer list-none items-center gap-1 text-muted-foreground">
              <ChevronRightIcon className="size-3.5 transition-transform group-open:rotate-90" />
              Cypher query
            </summary>
            <pre className="mt-2 overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs whitespace-pre-wrap">{answer.cypher}</pre>
          </details>
          <p className="text-xs text-muted-foreground">{answer.note}</p>
        </div>
      )}
    </section>
  )
}
