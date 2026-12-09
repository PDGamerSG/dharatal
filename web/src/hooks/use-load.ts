import { useCallback, useEffect, useRef, useState } from "react"

interface Loaded<T> {
  data: T | null
  error: string | null
  loading: boolean
  reload: () => Promise<void>
  setData: (next: (current: T | null) => T | null) => void
}

interface Settled<T> {
  key: string
  data: T | null
  error: string | null
}

/** Loads a value when `key` changes. A late answer for an old key is dropped. */
export function useLoad<T>(load: () => Promise<T>, key: string): Loaded<T> {
  const [settled, setSettled] = useState<Settled<T> | null>(null)
  const latest = useRef({ load, key })

  useEffect(() => {
    latest.current = { load, key }
  })

  const reload = useCallback(async () => {
    const asked = latest.current.key
    try {
      const data = await latest.current.load()
      if (latest.current.key === asked) setSettled({ key: asked, data, error: null })
    } catch (cause) {
      if (latest.current.key !== asked) return
      const error = cause instanceof Error ? cause.message : "Something went wrong"
      // Keep the last good value when a refresh fails.
      setSettled((was) => ({ key: asked, data: was?.key === asked ? was.data : null, error }))
    }
  }, [])

  useEffect(() => {
    void reload()
  }, [key, reload])

  const setData = useCallback((next: (current: T | null) => T | null) => {
    setSettled((was) => (was ? { ...was, data: next(was.data) } : was))
  }, [])

  const current = settled?.key === key ? settled : null
  return { data: current?.data ?? null, error: current?.error ?? null, loading: current === null, reload, setData }
}
