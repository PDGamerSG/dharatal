import { useEffect, useRef, useState } from "react"

import { Skeleton } from "@/components/ui/skeleton"
import { api, type DocumentInfo, type Evidence } from "@/lib/api"

interface Props {
  reviewId: string
  document: DocumentInfo
  page: number
  /** Every piece of evidence of the observation that sits on this page. */
  marks: Evidence[]
  focus: Evidence
}

/** A page of the submitted PDF with the cited rows outlined. Key it by document and page. */
export function EvidencePage({ reviewId, document, page, marks, focus }: Props) {
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading")
  const target = useRef<HTMLDivElement | null>(null)
  const scroller = useRef<HTMLDivElement | null>(null)
  const src = api.pageUrl(reviewId, document.id, page)
  const size = document.page_sizes[page - 1]

  useEffect(() => {
    // Scroll the page viewer only, never the whole workbench.
    const box = scroller.current
    const mark = target.current
    if (state === "ready" && box && mark) {
      box.scrollTop = Math.max(0, mark.offsetTop - box.clientHeight / 2 + mark.offsetHeight / 2)
    }
  }, [state, focus])

  return (
    <div ref={scroller} className="max-h-[520px] overflow-auto rounded-lg border bg-muted">
      <div className="relative mx-auto w-full max-w-[760px]">
        {state === "loading" && <Skeleton className="absolute inset-0 h-[420px] rounded-none" />}
        {state === "failed" ? (
          <p className="p-4 text-sm text-muted-foreground">
            Page {page} of {document.name} could not be drawn. The reference below still names the place.
          </p>
        ) : (
          <img
            src={src}
            alt={`Page ${page} of ${document.name}`}
            className="block w-full"
            onLoad={() => setState("ready")}
            onError={() => setState("failed")}
          />
        )}
        {state === "ready" &&
          size &&
          marks
            .filter((mark) => mark.bbox)
            .map((mark, index) => {
              const [x0, y0, x1, y1] = mark.bbox as [number, number, number, number]
              const [w, h] = size
              const isFocus = mark === focus
              return (
                <div
                  key={index}
                  ref={isFocus ? target : undefined}
                  className={
                    isFocus
                      ? "absolute rounded-[2px] bg-stone/35 outline-2 outline-stone-foreground/80"
                      : "absolute rounded-[2px] bg-stone/20 outline-1 outline-stone-foreground/40"
                  }
                  style={{
                    left: `${(x0 / w) * 100}%`,
                    top: `${(y0 / h) * 100}%`,
                    width: `${((x1 - x0) / w) * 100}%`,
                    height: `${((y1 - y0) / h) * 100}%`,
                  }}
                />
              )
            })}
      </div>
    </div>
  )
}
