import type { Phase, Sample, Session, TrainingSummary } from './types'
import { SPRINT_KMH } from './zones'

/**
 * Calcula as métricas acumuladas de um treino.
 * Um sprint conta quando a velocidade suavizada fica acima de 19,8 km/h durante 1 s (como a API) (5 amostras).
 */
export function buildSession(samples: Sample[], hz: number, phases: Phase[]): Session {
  const N = samples.length
  const dt = 1 / hz
  const smooth = new Float32Array(N)
  const dist = new Float32Array(N)
  const vmax = new Float32Array(N)
  const sprints = new Uint16Array(N)
  const active = new Float32Array(N)
  let acc = 0, d = 0, vm = 0, sp = 0, run = 0, act = 0
  for (let i = 0; i < N; i++) {
    acc += samples[i].v
    if (i >= hz) acc -= samples[i - hz].v
    smooth[i] = acc / Math.min(i + 1, hz)
    d += (samples[i].v / 3.6) * dt
    if (smooth[i] > vm) vm = smooth[i]
    if (smooth[i] > SPRINT_KMH) {
      run++
      if (run === hz) sp++
    } else run = 0
    if (smooth[i] > 3) act += dt
    dist[i] = d
    vmax[i] = vm
    sprints[i] = sp
    active[i] = act
  }
  return { hz, samples, smooth, dist, vmax, sprints, active, phases }
}

export const indexAt = (s: Session, t: number) => Math.min(s.samples.length - 1, Math.round(t * s.hz))

/** Resumo de um intervalo [a, b) em segundos. */
export function phaseStats(s: Session, p: Phase) {
  const a = indexAt(s, p.a)
  const b = indexAt(s, p.b)
  let vm = 0, sp = 0, run = 0
  for (let i = a; i < b; i++) {
    if (s.smooth[i] > vm) vm = s.smooth[i]
    if (s.smooth[i] > SPRINT_KMH) {
      run++
      if (run === s.hz) sp++
    } else run = 0
  }
  return { a, b, meters: Math.round(s.dist[b] - s.dist[a]), vmax: vm, sprints: sp }
}

/** Diferença entre a média dos últimos 4 e dos primeiros 4 treinos. */
export function evolutionStats(items: TrainingSummary[]) {
  const avg = (a: TrainingSummary[]) => a.reduce((s, e) => s + e.vmax, 0) / a.length
  const maxKm = Math.max(...items.map((e) => e.km))
  const rec = items.find((e) => e.km === maxKm)!
  return { maxKm, recDay: rec.day, vmaxGain: avg(items.slice(-4)) - avg(items.slice(0, 4)) }
}
