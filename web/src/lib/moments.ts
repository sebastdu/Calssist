/**
 * Os "momentos" de um treino, escritos em frases: aquecimento, sprint mais rápido,
 * bloco mais intenso e como aguentou a peladinha. E a frase de resumo do treino.
 */
import type { Session } from './types'
import { SPRINT_KMH } from './zones'
import { fmt } from './format'

export type MomentKind = 'calm' | 'sprint' | 'block' | 'stamina'

export interface Moment {
  kind: MomentKind
  /** índice da amostra onde o campo se posiciona */
  idx: number
  t: number
  title: string
  text: string
  color: string
}

/** Contexto dos treinos anteriores, para as comparações. */
export interface MomentContext {
  /** velocidade máxima dos treinos dos últimos 30 dias (sem este) */
  monthVmax?: number
  /** média da relação 2.ª/1.ª metade da peladinha nos treinos anteriores */
  avgHalf?: number
}

const side = (y: number) => (y < 68 / 3 ? 'pela esquerda' : y > (2 * 68) / 3 ? 'pela direita' : 'pelo meio')

export function halfRatio(s: Session) {
  const p = s.phases.find((x) => x.kind === 'peladinha')
  if (!p) return null
  const a = Math.round(p.a * s.hz), b = Math.min(s.samples.length - 1, Math.round(p.b * s.hz)), m = Math.round((a + b) / 2)
  const d1 = s.dist[m] - s.dist[a]
  return d1 > 0 ? (s.dist[b] - s.dist[m]) / d1 : null
}

export function findMoments(s: Session, ctx: MomentContext = {}): Moment[] {
  const S = s.samples, last = S.length - 1, hz = s.hz
  const out: Moment[] = []

  // 1. aquecimento (só quando há uma fase marcada como tal: nos treinos reais ainda não se sabe)
  const warm = s.phases[0]
  if (warm?.name === 'Aquecimento') {
    const b = Math.min(last, Math.round(warm.b * hz))
    let vm = 0
    for (let i = 0; i <= b; i++) vm = Math.max(vm, s.smooth[i])
    out.push({
      kind: 'calm', idx: Math.round(b / 2), t: S[Math.round(b / 2)].t, color: '#6f9a8a',
      title: 'Aquecimento calmo',
      text: `${fmt(s.dist[b] / 1000)} km nos primeiros ${Math.round(warm.b / 60)} minutos, sempre abaixo de ${Math.ceil(vm)} km/h.`,
    })
  }

  // 2. sprint mais rápido
  let top = 0
  for (let i = 1; i <= last; i++) if (s.smooth[i] > s.smooth[top]) top = i
  if (s.smooth[top] > SPRINT_KMH) {
    let a = top, b = top
    while (a > 0 && s.smooth[a - 1] > 14) a--
    while (b < last && s.smooth[b + 1] > 14) b++
    const rec = ctx.monthVmax != null && s.smooth[top] >= ctx.monthVmax
    out.push({
      kind: 'sprint', idx: top, t: S[top].t, color: '#ffc83d',
      title: rec ? 'Sprint mais rápido do mês' : 'O sprint mais rápido',
      text: `${fmt(s.smooth[top])} km/h: ${Math.round(s.dist[b] - s.dist[a])} m em ${fmt(S[b].t - S[a].t)} s, ${side(S[top].y)}.`,
    })
  }

  // 3. bloco de 4 minutos com mais sprints
  const win = 240 * hz
  let best = -1, bestN = 0
  for (let i = 0; i + win <= last; i += hz * 10) {
    const n = s.sprints[i + win] - s.sprints[i]
    if (n > bestN) { bestN = n; best = i }
  }
  if (best >= 0 && bestN >= 3) {
    let y = 0
    for (let i = best; i < best + win; i++) y += S[i].y
    const mid = best + Math.round(win / 2)
    out.push({
      kind: 'block', idx: mid, t: S[mid].t, color: '#ff5a4e',
      title: 'O bloco mais intenso',
      text: `${bestN} sprints em 4 minutos, quase todos ${side(y / win)}.`,
    })
  }

  // 4. como aguentou a peladinha
  const p = s.phases.find((x) => x.kind === 'peladinha')
  const r = halfRatio(s)
  if (p && r != null) {
    const t = p.a + (p.b - p.a) * 0.75, idx = Math.min(last, Math.round(t * hz))
    const drop = Math.round((1 - r) * 100), avgDrop = ctx.avgHalf != null ? Math.round((1 - ctx.avgHalf) * 100) : null
    out.push({
      kind: 'stamina', idx, t, color: '#1EE89D',
      title: drop <= 3 ? 'Aguentaste a peladinha até ao fim' : drop <= (avgDrop ?? 10) ? 'Aguentaste a 2.ª metade' : 'Quebraste no fim da peladinha',
      text: drop <= 0
        ? `Na 2.ª metade da peladinha correste até mais do que na 1.ª${avgDrop != null && avgDrop > 0 ? `. Normalmente abrandas ${avgDrop}%` : ''}.`
        : `Na 2.ª metade da peladinha abrandaste ${drop}%${avgDrop != null ? `. Normalmente abrandas ${Math.max(0, avgDrop)}%` : ''}.`,
    })
  }
  return out.sort((x, y) => x.t - y.t)
}

/** Frase de comparação com o treino anterior ("fantasma") no momento `idx`. */
export function ghostLine(m: Moment, s: Session, prev: Session) {
  const j = Math.min(prev.samples.length - 1, m.idx)
  if (m.kind === 'sprint') return `No treino anterior a velocidade máxima foi ${fmt(prev.vmax[prev.vmax.length - 1])} km/h.`
  if (m.kind === 'block') {
    const n = s.sprints[m.idx], k = prev.sprints[j]
    return `Até aqui já levas ${n} sprints; no treino anterior, à mesma altura, tinhas ${k}.`
  }
  const d = Math.round(s.dist[m.idx] - prev.dist[j])
  if (Math.abs(d) < 30) return 'Até aqui estás ao mesmo ritmo do treino anterior.'
  return d > 0 ? `Vais ${d} m à frente do treino anterior à mesma altura.` : `Vais ${-d} m atrás do treino anterior à mesma altura.`
}

/** Frase de resumo do treino (título da página). */
export function sessionHeadline(o: { vmaxRecord: boolean; kmRatio: number | null; half: number | null; avgHalf?: number }) {
  const facts: string[] = []
  if (o.vmaxRecord) facts.push('mais rápido do que em todo o mês')
  if (o.kmRatio != null && o.kmRatio >= 1.05) facts.push('correste mais do que o costume')
  if (o.kmRatio != null && o.kmRatio <= 0.92) facts.push('um treino mais leve do que o costume')
  if (o.half != null && o.half >= 0.97) facts.push('aguentaste até ao fim')
  else if (o.half != null && o.avgHalf != null && o.half < o.avgHalf - 0.05) facts.push('quebraste mais do que o costume no fim')
  if (!facts.length) return 'Um treino dentro da tua média'
  const f = facts.slice(0, 2)
  const s = f.length === 2 ? `${f[0]}, e ${f[1]}` : f[0]
  return s[0].toUpperCase() + s.slice(1)
}
