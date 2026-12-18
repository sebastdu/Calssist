/**
 * Cartão de jogador: textos dos atributos, níveis do cartão e posição.
 * Os atributos (0–99) são calculados no servidor (backend/app/card.py, GET /api/card).
 */
import type { Sample, Session } from './types'

export type AttrCode = 'RIT' | 'EXP' | 'VOL' | 'RES' | 'INT' | 'REG'

export interface AttrInfo {
  code: AttrCode
  name: string
  /** para o título da semana: "Mais <adj>" */
  adj: string
  /** para o título da semana: "menos <noun>" */
  noun: string
  how: string
}

export const ATTRS: AttrInfo[] = [
  { code: 'RIT', name: 'Ritmo', adj: 'rápido', noun: 'velocidade', how: 'Velocidade máxima da semana (média de 1 s, para o GPS não inventar picos).' },
  { code: 'EXP', name: 'Explosão', adj: 'explosivo', noun: 'explosão', how: 'Esforços acima de 19,8 km/h (pelo menos 1 s) por hora de treino (70%) e a aceleração média (30%). Por hora, para um treino curto não perder.' },
  { code: 'VOL', name: 'Volume', adj: 'volume', noun: 'volume', how: 'Distância total da semana.' },
  { code: 'RES', name: 'Resistência', adj: 'resistente', noun: 'resistência', how: 'Na peladinha: a distância a mais de 14,4 km/h na 2.ª metade comparada com a 1.ª. Só contam peladinhas marcadas com 20 min ou mais.' },
  { code: 'INT', name: 'Intensidade', adj: 'intenso', noun: 'intensidade', how: 'Metros por minuto (60%) e a percentagem do tempo ativo acima de 14,4 km/h (40%).' },
  { code: 'REG', name: 'Regularidade', adj: 'regular', noun: 'regularidade', how: 'Treinos por semana, com um bónus por cada semana seguida. Sobe devagar e cai depressa se parares.' },
]

/** Segunda-feira (ISO) da semana de uma data AAAA-MM-DD. */
export function weekStart(iso: string) {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7))
  return d.toISOString().slice(0, 10)
}

/** Número da semana ISO. */
export function isoWeek(iso: string) {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 3 - ((d.getUTCDay() + 6) % 7))
  const y = new Date(Date.UTC(d.getUTCFullYear(), 0, 4))
  return 1 + Math.round(((d.getTime() - y.getTime()) / 86400000 - 3 + ((y.getUTCDay() + 6) % 7)) / 7)
}

export interface Week {
  /** segunda-feira da semana */
  from: string
  to: string
  num: number
  sessions: number
  /** semanas seguidas com treinos, até esta */
  streak: number
  /** valores reais da semana (os que o servidor passou para 0–99) */
  raw: {
    vmax: number | null; hsr_per_h: number | null; mean_acc: number | null; km: number
    m_per_min: number | null; high_pct: number | null; res_ratio: number | null; sessions: number
  }
  /** média das últimas 4 semanas; null = ainda sem dados (ex.: RES sem peladinha marcada) */
  attrs: Record<AttrCode, number | null>
  overall: number
}

const f = (n: number, d = 1) => n.toFixed(d).replace('.', ',')

/** Texto do valor real por trás de cada atributo (valores desta semana). */
export function rawText(code: AttrCode, w: Week) {
  const r = w.raw
  switch (code) {
    case 'RIT': return r.vmax != null ? `Velocidade máxima: ${f(r.vmax)} km/h` : 'Sem treinos nesta semana'
    case 'EXP': return r.hsr_per_h != null ? `${f(r.hsr_per_h)} esforços > 19,8 km/h por hora${r.mean_acc != null ? ` · aceleração média ${f(r.mean_acc, 2)} m/s²` : ''}` : 'Sem treinos nesta semana'
    case 'VOL': return `${f(r.km)} km nesta semana`
    case 'RES': return r.res_ratio != null ? `2.ª metade da peladinha a ${Math.round(r.res_ratio * 100)}% da 1.ª` : 'Sem peladinha marcada (com 20 min ou mais) nesta semana'
    case 'INT': return r.m_per_min != null ? `${f(r.m_per_min, 0)} m/min · ${Math.round(r.high_pct ?? 0)}% do tempo acima de 14,4 km/h` : 'Sem treinos nesta semana'
    case 'REG': return `${w.sessions} ${w.sessions === 1 ? 'treino' : 'treinos'} nesta semana, ${w.streak} ${w.streak === 1 ? 'semana' : 'semanas'} seguidas`
  }
}

/** "Mais resistente, um pouco menos volume" */
export function weekHeadline(w: Week, prev?: Week) {
  if (!prev) return 'A primeira semana do cartão'
  const d = ATTRS.map((a) => ({ a, d: (w.attrs[a.code] ?? 0) - (prev.attrs[a.code] ?? w.attrs[a.code] ?? 0) }))
  const up = d.reduce((m, x) => (x.d > m.d ? x : m))
  const down = d.reduce((m, x) => (x.d < m.d ? x : m))
  if (up.d <= 0 && down.d >= 0) return 'Uma semana igual à anterior'
  if (up.d <= 0) return `Semana mais leve: menos ${down.a.noun}`
  const head = up.a.code === 'VOL' ? 'Mais volume' : `Mais ${up.a.adj}`
  return down.d < 0 ? `${head}, um pouco menos ${down.a.noun}` : `${head} do que na semana passada`
}

// ---------- níveis do cartão ----------

export interface Tier {
  id: 'base' | 'forma' | 'destaque' | 'pico' | 'chamas'
  name: string
  /** cor principal */
  c: string
  /** a mesma cor em "r,g,b" para usar com transparência */
  rgb: string
  bg: string
  /** moldura (no Pico é um gradiente) */
  frame: string
  /** força do brilho holográfico com o cartão parado */
  foil: number
  rule: string
}

export const TIERS: Tier[] = [
  { id: 'base', name: 'Base', c: '#d39a6a', rgb: '211,154,106', bg: '#17120e', frame: '#d39a6a', foil: 0.15, rule: 'Base: média até 64. Cobre, sem brilho.' },
  { id: 'forma', name: 'Em forma', c: '#1EE89D', rgb: '30,232,157', bg: '#0c1b15', frame: '#1EE89D', foil: 0.25, rule: 'Em forma: de 65 a 74. O verde Calssist.' },
  { id: 'destaque', name: 'Destaque', c: '#ffc83d', rgb: '255,200,61', bg: '#1a1608', frame: '#ffc83d', foil: 0.4, rule: 'Destaque: de 75 a 84. Dourado.' },
  { id: 'pico', name: 'Pico', c: '#9fd8ff', rgb: '159,216,255', bg: '#0b1422', frame: 'linear-gradient(135deg, #9fd8ff, #c7a6ff 40%, #1EE89D 70%, #ffc83d)', foil: 0.8, rule: 'Pico: 85 ou mais. Holográfico, com o brilho sempre ligado.' },
  { id: 'chamas', name: 'Em chamas', c: '#ff6b3d', rgb: '255,107,61', bg: '#1c0d08', frame: '#ff6b3d', foil: 0.5, rule: 'Especial: aparece na semana em que a média sobe 3 ou mais.' },
]

export function tierFor(overall: number, prevOverall?: number): Tier {
  if (prevOverall != null && overall - prevOverall >= 3) return TIERS[4]
  return overall >= 85 ? TIERS[3] : overall >= 75 ? TIERS[2] : overall >= 65 ? TIERS[1] : TIERS[0]
}

// ---------- posição (só peladinhas) ----------

/** Grelha 3 × 3 com o ataque para a direita: linhas = esquerda/centro/direita, colunas = defesa/meio/ataque. */
export const GRID: string[][] = [['DE', 'ME', 'EE'], ['DC', 'MC', 'PL'], ['DD', 'MD', 'ED']]
export const POS_NAMES: Record<string, string> = {
  DE: 'Defesa esquerdo', ME: 'Médio esquerdo', EE: 'Extremo esquerdo',
  DC: 'Defesa-central', MC: 'Médio-centro', PL: 'Ponta de lança',
  DD: 'Defesa direito', MD: 'Médio direito', ED: 'Extremo direito',
}

export interface PositionStats {
  /** % do tempo ativo em cada célula, por linhas (9 valores) */
  shares: number[]
  main: string
  second: string | null
  peladinhas: number
  minutes: number
  /** posições normalizadas (ataque para a direita), para o mapa de calor */
  heat: Sample[]
  /** false enquanto o campo não estiver calibrado: não se sabe para que lado se ataca */
  calibrated: boolean
}

/** Mínimo para mostrar a posição calculada em vez da escolhida. */
export const MIN_PELADINHAS = 3

export function positionFrom(sessions: Session[]): PositionStats {
  const cells = new Array(9).fill(0)
  const heat: Sample[] = []
  let n = 0, count = 0, secs = 0
  for (const s of sessions) {
    const ps = s.phases.filter((p) => p.kind === 'peladinha')
    if (ps.length) count++
    for (const p of ps) {
      const dir = p.attack ?? 1
      secs += p.b - p.a
      for (let i = Math.round(p.a * s.hz); i < Math.min(s.samples.length, Math.round(p.b * s.hz)); i++) {
        if (s.smooth[i] <= 3) continue
        const q = s.samples[i]
        const x = dir === 1 ? q.x : 105 - q.x, y = dir === 1 ? q.y : 68 - q.y
        const col = Math.min(2, Math.max(0, Math.floor(x / 35))), row = Math.min(2, Math.max(0, Math.floor(y / (68 / 3))))
        cells[row * 3 + col]++
        n++
        if (i % 20 === 0) heat.push({ t: q.t, x, y, v: q.v })
      }
    }
  }
  const shares = cells.map((c) => (n ? (c / n) * 100 : 0))
  const order = shares.map((v, i) => [v, i] as const).sort((a, b) => b[0] - a[0])
  const code = (i: number) => GRID[Math.floor(i / 3)][i % 3]
  return {
    shares,
    main: code(order[0][1]),
    second: order[1][0] >= 15 ? code(order[1][1]) : null,
    peladinhas: count,
    minutes: Math.round(secs / 60),
    heat,
    calibrated: true,
  }
}

/** "Médio-centro, a cair para a direita" */
export function positionHeadline(p: PositionStats) {
  const name = POS_NAMES[p.main]
  if (!p.second) return name
  const at = (c: string) => { const i = GRID.flat().indexOf(c); return { row: Math.floor(i / 3), col: i % 3 } }
  const m = at(p.main), o = at(p.second)
  if (m.col === o.col) return o.row === 1 ? `${name}, a fechar para o meio` : `${name}, a cair para a ${o.row === 0 ? 'esquerda' : 'direita'}`
  if (m.row === o.row) return `${name}, ${o.col > m.col ? 'a subir no terreno' : 'a recuar para ajudar'}`
  return `${name}, às vezes ${POS_NAMES[p.second].toLowerCase()}`
}

/** "▲ 2", "▼ 1", "–" e a classe de cor correspondente */
export const deltaText = (d?: number) => (d == null ? '' : d > 0 ? `▲ ${d}` : d < 0 ? `▼ ${-d}` : '–')
export const deltaClass = (d?: number) => (d == null || d === 0 ? 'eq' : d > 0 ? 'up' : 'down')
