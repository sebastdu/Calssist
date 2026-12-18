import { useEffect, useRef, useState } from 'react'

/** true quando a classe .anim foi ligada no <head> (JS + sem "reduzir movimento"). */
export const animOn = () => typeof document !== 'undefined' && document.documentElement.classList.contains('anim')

/**
 * Revela os elementos com .rv quando entram no ecrã (adiciona .in uma vez).
 * Chama-se uma vez na raiz da página, depois do primeiro render.
 */
export function useRevealAll(deps: unknown[] = []) {
  useEffect(() => {
    if (!animOn()) return
    const io = new IntersectionObserver(
      (es) => es.forEach((e) => {
        if (!e.isIntersecting) return
        e.target.classList.add('in')
        e.target.dispatchEvent(new CustomEvent('reveal'))
        io.unobserve(e.target)
      }),
      { rootMargin: '0px 0px -12% 0px', threshold: 0.12 },
    )
    document.querySelectorAll('.rv:not(.in), .chalk:not(.in)').forEach((el) => io.observe(el))
    return () => io.disconnect()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}

/** Número que sobe até `to` quando o elemento é revelado (ou mostra logo o valor final sem animação). */
export function useCountUp(to: number, ms = 1100) {
  const ref = useRef<HTMLElement>(null)
  const [v, setV] = useState(to)
  useEffect(() => {
    const el = ref.current
    if (!el || !animOn()) { setV(to); return }
    let raf = 0
    const host = el.closest('.rv') ?? el
    const run = () => {
      let t0: number | null = null
      const f = (ts: number) => {
        t0 ??= ts
        const k = Math.min(1, (ts - t0) / ms)
        setV(to * (1 - (1 - k) ** 3))
        if (k < 1) raf = requestAnimationFrame(f)
      }
      raf = requestAnimationFrame(f)
    }
    if (host.classList.contains('in')) { setV(to); return }
    setV(0)
    host.addEventListener('reveal', run, { once: true })
    return () => { host.removeEventListener('reveal', run); cancelAnimationFrame(raf) }
  }, [to, ms])
  return [ref, v] as const
}

/** Progresso 0..1 de um elemento a subir no ecrã (entre 92% e 42% da altura da janela). */
export function useScrollProgress<T extends Element>(enabled: () => boolean) {
  const ref = useRef<T>(null)
  // começa em 1 (estado final) para o HTML pré-renderizado e a hidratação coincidirem
  const [p, setP] = useState(1)
  useEffect(() => {
    if (!enabled()) return
    let queued = false
    const calc = () => {
      queued = false
      const el = ref.current
      if (!el) return
      const r = el.getBoundingClientRect()
      setP(Math.max(0, Math.min(1, (innerHeight * 0.92 - r.top) / (innerHeight * 0.5))))
    }
    const on = () => { if (!queued) { queued = true; requestAnimationFrame(calc) } }
    addEventListener('scroll', on, { passive: true })
    addEventListener('resize', on)
    calc()
    return () => { removeEventListener('scroll', on); removeEventListener('resize', on) }
  }, [enabled])
  return [ref, p] as const
}
