import { useEffect, useRef, useState } from 'react'

const reduced = () => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches

/**
 * Valor que desliza até `to` (ease-out). Começa em 0 e, quando `to` muda, parte do valor atual.
 * Com "reduzir movimento" ligado salta logo para o fim.
 */
export function useTween(to: number, ms = 900) {
  const [v, setV] = useState(0)
  const cur = useRef(0)
  useEffect(() => {
    let raf = 0, t0: number | null = null
    if (reduced()) {
      cur.current = to
      raf = requestAnimationFrame(() => setV(to))
      return () => cancelAnimationFrame(raf)
    }
    const a = cur.current
    const f = (ts: number) => {
      t0 ??= ts
      const k = Math.min(1, (ts - t0) / ms)
      cur.current = a + (to - a) * (1 - (1 - k) ** 3)
      setV(cur.current)
      if (k < 1) raf = requestAnimationFrame(f)
    }
    raf = requestAnimationFrame(f)
    return () => cancelAnimationFrame(raf)
  }, [to, ms])
  return v
}
