import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import { LanguagesIcon, MicIcon, SquareIcon, Volume2Icon } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { useLoad } from "@/hooks/use-load"
import { api, type Translation } from "@/lib/api"
import { useWorkbench } from "@/lib/store"

const FIELD_LABEL: Record<string, string> = { title: "Observation", detail: "Detail", action: "Action" }

export function useLanguages() {
  const { data } = useLoad(api.languages, "languages")
  return {
    enabled: data?.enabled ?? false,
    choices: (data?.languages ?? []).filter((l) => l.code !== "en-IN"),
  }
}

export function LanguagePicker({ className }: { className?: string }) {
  const { language, setLanguage } = useWorkbench()
  const { choices } = useLanguages()
  const items = choices.map((l) => ({ value: l.code, label: l.name }))
  if (!items.length) return null
  return (
    <Select items={items} value={language} onValueChange={(value) => value && setLanguage(value as string)}>
      <SelectTrigger aria-label="Second language" size="sm" className={className}>
        <LanguagesIcon data-icon="inline-start" />
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {items.map((item) => (
            <SelectItem key={item.value} value={item.value}>
              {item.label}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )
}

/** The observation in the officer's second language, with a read-out. Text from Sarvam, guarded for numbers. */
export function LanguagePanel({ reviewId, observationId }: { reviewId: string; observationId: string }) {
  const { language } = useWorkbench()
  const [translation, setTranslation] = useState<Translation | null>(null)
  const [busy, setBusy] = useState<"text" | "audio" | null>(null)
  const audio = useRef<HTMLAudioElement | null>(null)

  useEffect(() => () => audio.current?.pause(), [])

  async function translate() {
    setBusy("text")
    try {
      setTranslation(await api.translate(reviewId, observationId, language))
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "The translation failed")
    } finally {
      setBusy(null)
    }
  }

  async function listen(lang: string) {
    setBusy("audio")
    try {
      const blob = await api.speech(reviewId, observationId, lang)
      audio.current?.pause()
      audio.current = new Audio(URL.createObjectURL(blob))
      await audio.current.play()
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "The read-out failed")
    } finally {
      setBusy(null)
    }
  }

  const shown = translation && translation.lang === language ? translation : null

  return (
    <section className="flex flex-col gap-2.5" aria-label="Observation in another language">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-1 text-sm font-semibold">In another language</h3>
        <LanguagePicker className="w-36" />
        <Button variant="outline" size="xs" disabled={busy !== null} onClick={translate}>
          {busy === "text" && <Spinner data-icon="inline-start" />}
          Translate
        </Button>
        <Button variant="ghost" size="xs" disabled={busy !== null} onClick={() => listen(language)}>
          {busy === "audio" ? <Spinner data-icon="inline-start" /> : <Volume2Icon data-icon="inline-start" />}
          Listen
        </Button>
        <Button variant="ghost" size="xs" disabled={busy !== null} onClick={() => listen("en-IN")}>
          <Volume2Icon data-icon="inline-start" />
          Listen in English
        </Button>
      </div>
      {shown && (
        <div lang={shown.lang.split("-")[0]} className="flex flex-col gap-2 rounded-lg border bg-muted p-3">
          {(["title", "detail", "action"] as const)
            .filter((f) => f !== "detail" || shown.fields.detail !== shown.fields.title)
            .map((f) => (
              <div key={f} className="flex flex-col gap-0.5">
                <span className="text-xs text-muted-foreground">{FIELD_LABEL[f]}</span>
                <p className={f === "title" ? "text-sm/relaxed font-semibold" : "text-sm/relaxed"}>{shown.fields[f]}</p>
                {shown.rejected[f] && <Badge variant="major">Kept in English. {shown.rejected[f]}</Badge>}
              </div>
            ))}
          <p className="text-xs text-muted-foreground">{shown.note}</p>
        </div>
      )}
    </section>
  )
}

const LIMIT_MS = 29_000

/** Records a remark of up to 30 seconds and hands back its text. */
export function DictateButton({
  onText,
  english = false,
  label = "Dictate",
  ariaLabel = "Dictate the remark",
}: {
  onText: (text: string) => void
  /** Turn the speech into English text, whatever language was spoken. */
  english?: boolean
  label?: string
  ariaLabel?: string
}) {
  const { language } = useWorkbench()
  const [state, setState] = useState<"idle" | "recording" | "sending">("idle")
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<number | null>(null)

  useEffect(
    () => () => {
      if (timer.current) window.clearTimeout(timer.current)
      recorder.current?.stream.getTracks().forEach((t) => t.stop())
    },
    [],
  )

  async function start() {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      toast.error("This browser cannot record audio")
      return
    }
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      toast.error("The microphone is not available")
      return
    }
    const chunks: Blob[] = []
    const rec = new MediaRecorder(stream)
    rec.ondataavailable = (event) => event.data.size && chunks.push(event.data)
    rec.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop())
      setState("sending")
      try {
        const out = await api.transcribe(new Blob(chunks, { type: rec.mimeType || "audio/webm" }), english ? "unknown" : language, english)
        if (out.transcript) onText(out.transcript)
        else toast.info("No speech was heard")
      } catch (cause) {
        toast.error(cause instanceof Error ? cause.message : "The dictation failed")
      } finally {
        setState("idle")
      }
    }
    recorder.current = rec
    rec.start()
    setState("recording")
    timer.current = window.setTimeout(stop, LIMIT_MS)
  }

  function stop() {
    if (timer.current) window.clearTimeout(timer.current)
    if (recorder.current?.state === "recording") recorder.current.stop()
  }

  return (
    <Button
      type="button"
      variant={state === "recording" ? "destructive" : "ghost"}
      size="xs"
      disabled={state === "sending"}
      onClick={state === "recording" ? stop : start}
      aria-label={state === "recording" ? "Stop dictation" : ariaLabel}
    >
      {state === "sending" ? <Spinner data-icon="inline-start" /> : state === "recording" ? <SquareIcon data-icon="inline-start" /> : <MicIcon data-icon="inline-start" />}
      {state === "recording" ? "Stop" : state === "sending" ? "Writing" : label}
    </Button>
  )
}
