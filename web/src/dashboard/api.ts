/**
 * Camada de dados do dashboard: tudo vem da API (as páginas só usam os hooks de queries.ts).
 *   getTrainings()  → GET /api/days            (um item por treino, com os números do resumo)
 *   getSession(id)  → GET /api/trainings/:id/series  (percurso a 5 Hz → métricas acumuladas no browser)
 *   getCard()       → GET /api/card + /api/account/profile (atributos semana a semana)
 */
import type { Phase, Sample, Session } from '../lib/types'
import { buildSession } from '../lib/metrics'
import { MIN_PELADINHAS, positionFrom, type AttrCode, type PositionStats, type Week } from '../lib/card'
import { ApiError, api as http } from './http'

export interface PartInfo {
  training_id: number
  number: number
  /** onde começa esta parte na linha do tempo do treino (s) */
  offset_s: number
  /** pausa real antes desta parte (s), null na primeira */
  pause_s: number | null
}

export interface TrainingItem {
  id: string
  /** data ISO (AAAA-MM-DD), na hora de Portugal */
  date: string
  start: string
  minutes: number
  km: number
  vmax: number
  /** esforços acima de 19,8 km/h durante pelo menos 1 s */
  sprints: number
  activeMin: number
  /** minutos acima de 14,4 km/h */
  highMin: number
  /** segundos em cada zona: parado (< 3), andar (3–7,2), trote (7,2–14,4), corrida (14,4–19,8), sprint (> 19,8) */
  zoneSec: number[]
  kcal: number | null
  mPerMin: number
  label: string | null
  peladinha: boolean
  /** treino juntado depois de uma falha a meio: as partes */
  parts: PartInfo[] | null
}

/** Treino inexistente: não vale a pena repetir o pedido. */
export class NotFoundError extends Error {}

// ---------- formas da API ----------

interface DayBrief {
  id: number; label: string | null; start_local: string | null; parts: PartInfo[] | null
  distance_m: number; duration_s: number; active_s: number; vmax_kmh: number; m_per_min: number
  sprints: number; hsr_efforts: number; longest_continuous_s: number; kcal: number | null
  player_load: number | null; peladinha: boolean; zone_s: number[]
}
interface DayOut { date: string; trainings: DayBrief[] }

interface SeriesOut {
  hz: number; calibrated: boolean
  field?: FieldInfo | null
  t: number[]; x: number[]; y: number[]; v: number[]
  phases: Phase[]; parts: PartInfo[] | null
}

type Attrs = Record<AttrCode, number | null>
interface CardWeekOut {
  from: string; to: string; num: number; sessions: number; streak: number
  raw: Week['raw']; weekly: Attrs; attrs: Attrs; overall: number | null; delta: number | null
}
interface CardOut {
  level: 'amador' | 'profissional'; position: string | null
  weights: Record<AttrCode, number>; anchors: Record<string, [number, number][]>; weeks: CardWeekOut[]
}

// ---------- conversões ----------

const toItem = (date: string, b: DayBrief): TrainingItem => ({
  id: String(b.id), date,
  start: b.start_local ? b.start_local.slice(11, 16) : '--:--',
  minutes: Math.round(b.duration_s / 60),
  km: b.distance_m / 1000,
  vmax: b.vmax_kmh,
  sprints: b.hsr_efforts,
  activeMin: Math.round(b.active_s / 60),
  highMin: Math.round((b.zone_s[3] + b.zone_s[4]) / 60),
  zoneSec: b.zone_s,
  kcal: b.kcal, mPerMin: b.m_per_min, label: b.label, peladinha: b.peladinha, parts: b.parts,
})

/** Campo calibrado onde foi o treino (medidas reais; o desenho continua normalizado a 105 × 68). */
export interface FieldInfo { id: string; name: string; length_m: number; width_m: number }

export interface SessionData extends Session {
  calibrated: boolean
  field: FieldInfo | null
  parts: PartInfo[] | null
}

function toSession(s: SeriesOut): SessionData {
  const samples: Sample[] = s.t.map((t, i) => ({ t: t / 10, x: s.x[i] / 10, y: s.y[i] / 10, v: s.v[i] / 10 }))
  return { ...buildSession(samples, s.hz, s.phases), calibrated: s.calibrated, field: s.field ?? null, parts: s.parts }
}

export interface CardData {
  weeks: Week[]
  position: PositionStats
  /** posição escolhida na conta (usada enquanto a posição não puder ser calculada) */
  chosen: string
  level: 'amador' | 'profissional'
  /** pontos de referência da escala (para explicar cada número) */
  anchors: Record<string, [number, number][]>
}

const toWeek = (w: CardWeekOut): Week => ({
  from: w.from, to: w.to, num: w.num, sessions: w.sessions, streak: w.streak, raw: w.raw,
  attrs: w.attrs, overall: w.overall ?? 0,
})

export const api = {
  getTrainings: async (): Promise<TrainingItem[]> => {
    const days = await http<DayOut[]>('/api/days')
    return days.flatMap((d) => d.trainings.map((b) => toItem(d.date, b)))
  },
  getSession: async (id: string): Promise<SessionData> => {
    try {
      return toSession(await http<SeriesOut>(`/api/trainings/${encodeURIComponent(id)}/series`))
    } catch (e) {
      if (e instanceof ApiError && (e.status === 404 || e.status === 422)) throw new NotFoundError(`O treino "${id}" não existe.`)
      throw e
    }
  },
  getCard: async (): Promise<CardData> => {
    const [c, days] = await Promise.all([http<CardOut>('/api/card'), http<DayOut[]>('/api/days')])
    const peladinhas = days.reduce((n, d) => n + d.trainings.filter((t) => t.peladinha).length, 0)
    const chosen = c.position ?? 'MC'
    // sem calibração do campo não se sabe para que lado se ataca: a posição fica a escolhida na conta
    const position: PositionStats = { ...positionFrom([]), main: chosen, second: null, peladinhas, calibrated: false }
    return { weeks: c.weeks.map(toWeek), position, chosen, level: c.level, anchors: c.anchors }
  },
  patchTraining: (id: string, body: { label?: string | null; peladinha?: { start_s: number; end_s: number } | null }) =>
    http<unknown>(`/api/trainings/${encodeURIComponent(id)}`, { method: 'PATCH', body }),
  splitTraining: (id: number) => http<unknown>(`/api/trainings/${id}/split`, { method: 'POST' }),
}

export { MIN_PELADINHAS }
