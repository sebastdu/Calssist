import type { Session } from './types'

export type ViewMode = 'heat' | 'trail' | 'spr'

export interface ReplayState {
  idx: number
  playing: boolean
  mode: ViewMode
  speed: number
}

/**
 * Controlador do replay fora do React.
 * O canvas subscreve e redesenha a cada frame sem re-renderizar componentes;
 * os componentes que mostram números usam useReplay() (useSyncExternalStore).
 */
export class ReplayController {
  readonly session: Session
  readonly last: number
  private st: ReplayState
  private subs = new Set<() => void>()
  private raf = 0
  private prevTs = 0
  private acc = 0

  constructor(session: Session) {
    this.session = session
    this.last = session.samples.length - 1
    this.st = { idx: this.last, playing: false, mode: 'heat', speed: 80 }
  }

  get state() { return this.st }

  subscribe = (fn: () => void) => { this.subs.add(fn); return () => { this.subs.delete(fn) } }
  getSnapshot = () => this.st

  private set(p: Partial<ReplayState>) {
    this.st = { ...this.st, ...p }
    this.subs.forEach((f) => f())
  }

  seek(idx: number) { this.set({ idx: Math.max(0, Math.min(this.last, Math.round(idx))) }) }
  setMode(mode: ViewMode) { this.set({ mode }) }
  setSpeed(speed: number) { this.set({ speed }) }

  play(from?: number) {
    cancelAnimationFrame(this.raf)
    const start = from ?? (this.st.idx >= this.last ? 0 : this.st.idx)
    this.set({ idx: start, playing: true })
    this.prevTs = 0
    this.acc = 0
    this.raf = requestAnimationFrame(this.tick)
  }

  pause() { cancelAnimationFrame(this.raf); this.set({ playing: false }) }
  toggle() { if (this.st.playing) this.pause(); else this.play() }

  private tick = (ts: number) => {
    const dt = this.prevTs ? Math.min(0.1, (ts - this.prevTs) / 1000) : 0
    this.prevTs = ts
    this.acc += dt * this.st.speed * this.session.hz
    const step = Math.floor(this.acc)
    this.acc -= step
    const idx = Math.min(this.last, this.st.idx + step)
    if (idx >= this.last) { this.set({ idx, playing: false }); return }
    this.set({ idx })
    this.raf = requestAnimationFrame(this.tick)
  }

  dispose() { cancelAnimationFrame(this.raf); this.subs.clear() }
}
