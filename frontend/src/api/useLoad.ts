import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from './client'

interface LoadState<T> {
  // The request the stored result belongs to; results of other requests are ignored.
  key: string | null
  attempt: number
  data: T | null
  error: string
}

// Runs `loader` whenever `key` changes (a null key loads nothing) and exposes
// the result together with `reload`, which runs the loader again.
// `loader` has to stay the same between renders, or it runs on each of them.
export function useLoad<T>(loader: () => Promise<T>, key: string | null) {
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState<LoadState<T>>({
    key: null,
    attempt: 0,
    data: null,
    error: '',
  })

  useEffect(() => {
    if (key === null) return
    let cancelled = false
    loader().then(
      (value) => {
        if (!cancelled) setState({ key, attempt, data: value, error: '' })
      },
      (reason: unknown) => {
        if (cancelled) return
        setState({ key, attempt, data: null, error: errorMessage(reason) })
      },
    )
    return () => {
      cancelled = true
    }
  }, [key, attempt, loader])

  // A result is shown only while it belongs to the current request; until then
  // the page is loading.
  const isCurrent = state.key === key && state.attempt === attempt
  return {
    data: isCurrent ? state.data : null,
    error: isCurrent ? state.error : '',
    reload: useCallback(() => setAttempt((current) => current + 1), []),
  }
}
