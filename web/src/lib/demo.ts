/**
 * Dados simulados (determinísticos) enquanto não há treinos reais.
 * Quando a API existir, isto é substituído por GET /api/sessions/:id.
 */
import type { Phase, Sample, TrainingSummary } from './types'
import { buildSession } from './metrics'
import { clamp } from './format'

function rng(seed: number) {
  let s = seed
  const R = () => (s = (s * 16807) % 2147483647) / 2147483647
  const rnd = (a: number, b: number) => a + R() * (b - a)
  const gauss = () => {
    const u = R() || 1e-9
    const v = R()
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v)
  }
  return { R, rnd, gauss }
}

export const DEMO_PHASES: Phase[] = [
  { name: 'Aquecimento', a: 0, b: 540, desc: 'Voltas ao campo em trote.' },
  { name: 'Exercícios', a: 540, b: 1440, desc: 'Arranques de 20 m no meio-campo.' },
  { name: 'Peladinha', a: 1680, b: 4080, desc: 'Jogo no meio-campo, no fim do treino.', kind: 'peladinha', attack: 1 },
  { name: 'Retorno à calma', a: 4080, b: 4380, desc: 'A andar, para baixar o ritmo.' },
]

/**
 * @param fit forma física (1 = normal): multiplica as velocidades na peladinha
 * @param fatigue quanto abranda no fim da peladinha (0 = nada, 0.2 = 20% mais lento no fim)
 */
export function demoSession(seed = 23027, fit = 1, fatigue = 0) {
  const { R, rnd, gauss } = rng(seed)
  const HZ = 5, DT = 0.2
  const S: Sample[] = []
  const P = { x: 52, y: 70.5 }
  let T = 0, nx = 0, ny = 0
  const push = (v: number) => {
    nx = clamp(nx * 0.96 + gauss() * 0.25, -1.6, 1.6)
    ny = clamp(ny * 0.96 + gauss() * 0.25, -1.6, 1.6)
    S.push({ t: T, x: P.x + nx, y: P.y + ny, v: Math.max(0, v + gauss() * 0.35) })
    T += DT
  }
  const moveTo = (tx: number, ty: number, k: number) => {
    const ms = k / 3.6
    for (;;) {
      const dx = tx - P.x, dy = ty - P.y, d = Math.hypot(dx, dy)
      if (d <= ms * DT) { P.x = tx; P.y = ty; push(k); return }
      P.x += (dx / d) * ms * DT
      P.y += (dy / d) * ms * DT
      push(k)
    }
  }
  const stay = (s: number) => {
    for (let i = 0; i < Math.round(s * HZ); i++) {
      P.x += gauss() * 0.03
      P.y += gauss() * 0.03
      push(rnd(0, 1.2))
    }
  }
  const lap: [number, number][] = [[3, 3], [102, 3], [102, 65], [3, 65]]
  moveTo(3, 65, 5)
  while (T < 540) for (const [x, y] of lap) { moveTo(x, y, rnd(8.5, 11.5)); if (T >= 540) break }
  while (T < 1440) {
    moveTo(rnd(32, 55), rnd(18, 50), rnd(4, 6)); stay(rnd(6, 14))
    moveTo(clamp(P.x + rnd(18, 26), 0, 104), P.y + rnd(-3, 3), rnd(23, 28))
    moveTo(P.x - rnd(10, 18), P.y + rnd(-4, 4), rnd(9, 12)); stay(rnd(12, 25))
  }
  moveTo(52, 70.5, 4.5); stay(1680 - T)
  let ball = 52
  while (T < 4080) {
    ball = clamp(ball + (52 - ball) * 0.08 + gauss() * 16, 8, 100)
    const tx = clamp(ball + gauss() * 8, 2, 103), ty = clamp(42 + gauss() * 8, 3, 66)
    const r = R()
    const tired = 1 - fatigue * ((T - 1680) / 2400)
    const k = (r < 0.2 ? rnd(3, 6) : r < 0.66 ? rnd(8, 12.5) : r < 0.92 ? rnd(14, 19) : rnd(21, 29.5)) * fit * tired
    const dx = tx - P.x, dy = ty - P.y, d = Math.hypot(dx, dy)
    const lim = k > 20 ? rnd(15, 35) : rnd(10, 30), f = d > lim ? lim / d : 1
    moveTo(P.x + dx * f, P.y + dy * f, k)
    if (R() < 0.55) stay(rnd(1, 6))
  }
  while (T < 4380) moveTo(rnd(40, 65), rnd(25, 45), rnd(3, 4.5))
  return buildSession(S, HZ, DEMO_PHASES)
}

/** 12 treinos (4 semanas, quarta/sexta/domingo). */
export function demoHistory(): TrainingSummary[] {
  const { rnd } = rng(7)
  const days = ['Qua', 'Sex', 'Dom']
  return Array.from({ length: 12 }, (_, i) => {
    const tr = i / 11
    return {
      day: days[i % 3],
      km: +(6.6 + tr * 1.3 + rnd(-0.5, 0.5) + (i % 3 === 2 ? 0.9 : 0)).toFixed(2),
      vmax: +(26.4 + tr * 2.1 + rnd(-0.6, 0.6)).toFixed(1),
    }
  })
}
