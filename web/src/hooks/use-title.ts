import { useEffect } from "react"

const APP = "Dharatal"

/** Names the browser tab after the page, so history and bookmarks tell pages apart. */
export function useTitle(title: string | null | undefined) {
  useEffect(() => {
    document.title = title ? `${title} · ${APP}` : `${APP}: DPR review`
  }, [title])
}
