import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { useCard, useMaybeSession, useSession, useTrainings } from '../queries'
import type { SessionData, TrainingItem } from '../api'
import type { Session } from '../../lib/types'
import { ErrorBox, Loading } from '../Status'
import { TrainingTools } from './TrainingTools'
import { LayerPitch, type Layers } from '../../components/LayerPitch'
import { findMoments, ghostLine, halfRatio, sessionHeadline, type Moment } from '../../lib/moments'
import { ChalkArt } from '../../components/Chalk'
import { weekStart } from '../../lib/card'
import { ZONE_COLORS, zone } from '../../lib/zones'
import { fmt } from '../../lib/format'
import './day.css'

const WD = ['SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SÁB', 'DOM']
const longFmt = new Intl.DateTimeFormat('pt-PT', { weekday: 'long', day: 'numeric', month: 'short', timeZone: 'UTC' })
const asDate = (iso: string) => new Date(`${iso}T00:00:00Z`)
const TODAY = new Date().toISOString().slice(0, 10)
const addDays = (iso: string, n: number) => { const d = asDate(iso); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10) }

/** Vista "Dia": semana, placar, campo com camadas, os momentos do treino e a comparação. */
export default function DayPage({ sessionId }: { sessionId?: string } = {}) {
  const { date, id } = useParams()
  const q = useTrainings()
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} />
  const all = [...q.data].sort((a, b) => a.date.localeCompare(b.date))
  const sid = sessionId ?? id
  const fromId = sid ? all.find((t) => t.id === sid)?.date : undefined
  const day = date ?? fromId ?? all[all.length - 1]?.date ?? TODAY
  return <DayView key={day} day={day} all={all} first={sid} />
}

function DayView({ day, all, first }: { day: string; all: TrainingItem[]; first?: string }) {
  const nav = useNavigate()
  const sessions = all.filter((t) => t.date === day)
  const [pick, setPick] = useState(first && sessions.some((s) => s.id === first) ? first : sessions[0]?.id)
  const mon = weekStart(day)
  const week = Array.from({ length: 7 }, (_, i) => addDays(mon, i))
  const nearest = all.filter((t) => t.date < day).at(-1) ?? all.find((t) => t.date > day)
  const t = sessions.find((s) => s.id === pick)

  return (
    <div className="day">
      <nav className="wk" aria-label="Dias da semana">
        <button className="wk-arrow" aria-label="Semana anterior" onClick={() => nav(`/dia/${addDays(mon, -7)}`)}>‹</button>
        {week.map((d, k) => {
          const n = all.filter((x) => x.date === d).length
          const wd = WD[k]
          return (
            <button key={d} className={`wk-day${d === day ? ' on' : ''}${n ? ' has' : ''}`} aria-pressed={d === day} onClick={() => nav(`/dia/${d}`)}>
              <small>{wd}</small>
              <b>{asDate(d).getUTCDate()}</b>
              <i>{n ? (n > 1 ? `${n} treinos` : 'Treino') : '·'}</i>
            </button>
          )
        })}
        <button className="wk-arrow" aria-label="Semana seguinte" onClick={() => nav(`/dia/${addDays(mon, 7)}`)}>›</button>
      </nav>

      {sessions.length > 1 && (
        <div className="seg day-tabs" role="tablist" aria-label="Sessões do dia">
          {sessions.map((s) => <button key={s.id} role="tab" aria-selected={s.id === pick} aria-pressed={s.id === pick} onClick={() => setPick(s.id)}>Treino · {s.start}</button>)}
        </div>
      )}

      {t ? <SessionCentre key={t.id} t={t} all={all} /> : (
        <div className="day-rest">
          <ChalkArt name="goal" className="dchalk rest-art" />
          <h1>{longFmt.format(asDate(day))}</h1>
          <p className="lead">Dia de descanso: não há treinos gravados.</p>
          {nearest && <Link className="go-link" to={`/dia/${nearest.date}`}>Ver o treino de {longFmt.format(asDate(nearest.date))} →</Link>}
        </div>
      )}
    </div>
  )
}

/** Texto curto escrito a giz no campo, para cada tipo de momento. */
function chalkNote(m: Moment, s: Session) {
  switch (m.kind) {
    case 'sprint': return `${fmt(s.smooth[m.idx])} km/h!`
    case 'block': return `${m.text.split(' ')[0]} sprints aqui`
    case 'calm': return 'aquecimento'
    case 'stamina': return m.title.startsWith('Quebraste') ? 'cansaço…' : 'aguentou!'
  }
}

const LAYERS: [keyof Layers, string, string][] = [['trail', 'Rasto', '#1EE89D'], ['sprints', 'Sprints', '#ffc83d'], ['heat', 'Calor', '#ff5a4e'], ['ghost', 'Fantasma', '#c9d6d0']]

function SessionCentre({ t, all }: { t: TrainingItem; all: TrainingItem[] }) {
  const q = useSession(t.id)
  const before = all.filter((x) => x.date < t.date || (x.date === t.date && x.start < t.start))
  const prevT = before.at(-1)
  const prev = useMaybeSession(prevT?.id)
  const card = useCard()
  if (q.isPending) return <Loading what="a carregar o treino" />
  if (q.isError) return <ErrorBox error={q.error} />
  // treino sem pontos de GPS válidos (ex.: gravado dentro de casa, sem fix): não há percurso para mostrar
  if (q.data.samples.length === 0) return (
    <div className="day-rest">
      <ChalkArt name="goal" className="dchalk rest-art" />
      <h1>Treino sem percurso</h1>
      <p className="lead">Este treino foi gravado, mas não tem posições de GPS válidas (provavelmente sem sinal de satélites, por exemplo dentro de casa).</p>
    </div>
  )
  return <SessionBody t={t} s={q.data} prevT={prevT} prev={prev.data?.samples.length ? prev.data : undefined} before={before} all={all}
    avgHalf={card.data ? avgPrevHalf(card.data.weeks.filter((w) => w.to < t.date && w.raw.res_ratio != null).map((w) => w.raw.res_ratio!)) : undefined} />
}

const avgPrevHalf = (xs: number[]) => (xs.length ? xs.slice(-4).reduce((a, b) => a + b, 0) / Math.min(4, xs.length) : undefined)

function SessionBody({ t, s, prevT, prev, before, all, avgHalf }: {
  t: TrainingItem; s: Session; prevT?: TrainingItem; prev?: Session; before: TrainingItem[]; all: TrainingItem[]; avgHalf?: number
}) {
  const month = before.filter((x) => x.date >= addDays(t.date, -30))
  const monthVmax = month.length ? Math.max(...month.map((x) => x.vmax)) : undefined
  const recent = before.slice(-6)
  const avg = (f: (x: TrainingItem) => number) => (recent.length ? recent.reduce((a, x) => a + f(x), 0) / recent.length : null)
  const moments = useMemo(() => findMoments(s, { monthVmax, avgHalf }), [s, monthVmax, avgHalf])
  const [m, setM] = useState(() => Math.max(0, moments.findIndex((x) => x.kind === 'sprint')))
  const [seek, setSeek] = useState<number | null>(null)
  const [layers, setLayers] = useState<Layers>({ trail: true, sprints: true, heat: false, ghost: !!prev })
  const [cmp, setCmp] = useState<'semana' | 'treino'>('semana')

  const cur = moments[m]
  const idx = seek ?? cur?.idx ?? s.samples.length - 1
  const last = s.samples.length - 1
  const tmax = s.samples[last].t
  const field = (s as Partial<SessionData>).field ?? null
  const half = halfRatio(s)
  const avgKm = avg((x) => x.km)
  const headline = sessionHeadline({ vmaxRecord: monthVmax != null && t.vmax >= monthVmax, kmRatio: avgKm ? t.km / avgKm : null, half, avgHalf })

  const vs = (v: number, a: number | null, unit = '%') => {
    if (a == null || !a) return { txt: 'primeiro treino', cls: 'eq' }
    const p = Math.round(((v - a) / a) * 100)
    if (unit === 'min') { const d = Math.round(v - a); return d === 0 ? { txt: '= média', cls: 'eq' } : { txt: `${d > 0 ? '▲' : '▼'} ${Math.abs(d)} min vs. média`, cls: d > 0 ? 'up' : 'down' } }
    return Math.abs(p) < 2 ? { txt: '= média', cls: 'eq' } : { txt: `${p > 0 ? '▲' : '▼'} ${Math.abs(p)}% vs. média`, cls: p > 0 ? 'up' : 'down' }
  }
  const kmVs = vs(t.km, avgKm), spVs = vs(t.sprints, avg((x) => x.sprints)), actVs = vs(t.activeMin, avg((x) => x.activeMin), 'min')
  const vRec = monthVmax != null && t.vmax >= monthVmax

  // faixa de intensidade: média de cada 10 s
  const bars = useMemo(() => {
    const step = s.hz * 10, out: string[] = []
    for (let i = 0; i + step <= s.samples.length; i += step) {
      let v = 0
      for (let j = i; j < i + step; j++) v += s.smooth[j]
      out.push(ZONE_COLORS[zone(v / step)])
    }
    return out
  }, [s])

  const goto = (k: number) => { setSeek(null); setM((k + moments.length) % moments.length) }
  const color = seek != null ? '#eaf6f0' : cur?.color ?? '#1EE89D'

  return (
    <>
      <header className="day-head">
        <div className="eyebrow g">Treino · {longFmt.format(asDate(t.date))} · {t.start}</div>
        <h1>{headline}</h1>
      </header>

      <div className="score">
        <div><small>Distância</small><b>{fmt(t.km)} <i>km</i></b><span className={kmVs.cls}>{kmVs.txt}</span></div>
        <div><small>Velocidade máx.</small><b className={vRec ? 'amb' : undefined}>{fmt(t.vmax)} <i>km/h</i></b>
          <span className={vRec ? 'amb' : 'eq'}>{vRec ? '★ recorde do mês' : monthVmax ? `recorde do mês: ${fmt(monthVmax)}` : 'primeiro treino'}</span></div>
        <div><small>Sprints</small><b>{t.sprints}</b><span className={spVs.cls}>{spVs.txt}</span></div>
        <div><small>Tempo ativo</small><b>{t.activeMin} <i>de {t.minutes} min</i></b><span className={actVs.cls}>{actVs.txt}</span></div>
      </div>

      <div className="centre">
        <div className="centre-pitch">
          <div className="lp-wrap">
            <div className="lp-box">
              <LayerPitch session={s} ghost={prev} idx={idx} layers={layers} color={color} note={seek == null && cur ? chalkNote(cur, s) : undefined} />
              <div className="lp-hud">
                <span>{Math.floor(s.samples[idx].t / 60)}'</span><span className="sep">·</span>
                <span style={{ color }}>{fmt(s.smooth[idx])} km/h</span><span className="sep">·</span>
                <span>{fmt(s.dist[idx] / 1000)} km feitos</span>
              </div>
            </div>
            <div className="lp-layers" role="group" aria-label="Camadas do campo">
              {LAYERS.map(([k, label, c]) => (k === 'ghost' && !prev) ? null : (
                <button key={k} aria-pressed={layers[k]} onClick={() => setLayers({ ...layers, [k]: !layers[k] })}>
                  <i style={{ background: layers[k] ? c : 'rgba(234,246,240,.25)' }} />{label}
                </button>
              ))}
            </div>
          </div>

          <div className="strip" role="slider" tabIndex={0} aria-label="Momento do treino" aria-valuemin={0} aria-valuemax={Math.round(tmax / 60)} aria-valuenow={Math.round(s.samples[idx].t / 60)}
            onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setSeek(Math.round(((e.clientX - r.left) / r.width) * last)) }}
            onKeyDown={(e) => { if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); setSeek(Math.max(0, Math.min(last, idx + (e.key === 'ArrowRight' ? 1 : -1) * 60 * s.hz))) } }}>
            {bars.map((c, i) => <i key={i} style={{ background: c }} />)}
            <span className="strip-now" style={{ left: `${(s.samples[idx].t / tmax) * 100}%` }} />
          </div>
          <div className="strip-marks">
            {moments.map((x, k) => (
              <button key={x.kind} style={{ left: `${(x.t / tmax) * 100}%`, color: k === m && seek == null ? x.color : undefined }} onClick={() => goto(k)} aria-label={x.title}>
                {Math.floor(x.t / 60)}'
              </button>
            ))}
            <span className="strip-end">{Math.round(tmax / 60)}'</span>
          </div>

          <div className="phases2">
            {s.phases.map((p) => (
              <div key={p.name} className={p.kind === 'peladinha' ? 'pel' : undefined} style={{ flexGrow: p.b - p.a }}>
                <b>{p.kind === 'peladinha' ? '★ ' : ''}{p.name}</b>
                <span>{Math.round(p.a / 60)}'–{Math.round(p.b / 60)}'{p.kind === 'peladinha' ? ` · conta para a Resistência${p.attack ? ` · atacavas ${p.attack === 1 ? '→' : '←'}` : ''}` : ''}</span>
              </div>
            ))}
          </div>
          <div className="zl">
            {[['Andar', ZONE_COLORS[0]], ['Trote', ZONE_COLORS[1]], ['Corrida', ZONE_COLORS[2]], ['Sprint', ZONE_COLORS[3]]].map(([n, c]) => <span key={n}><i style={{ background: c }} />{n}</span>)}
          </div>
          {field && <p className="note">Campo: {field.name} ({fmt(field.length_m, 0)} × {fmt(field.width_m, 0)} m). O desenho está à escala do campo de 105 × 68 m, com as linhas no sítio certo.</p>}
          {'calibrated' in s && !s.calibrated && <p className="note">Campo aproximado: o percurso está rodado e centrado num campo de 105 × 68 m. As distâncias são reais; a posição no campo fica certa depois de calibrar o campo.</p>}
          <TrainingTools key={`${t.id}:${t.peladinha}`} t={t} phases={s.phases} end={tmax} />
        </div>

        <aside className="story">
          <div className="eyebrow">O treino em {moments.length} momentos</div>
          <ol>
            {moments.map((x, k) => {
              const on = k === m && seek == null
              return (
                <li key={x.kind} className={on ? 'on' : undefined}>
                  <button aria-expanded={on} onClick={() => goto(k)} style={{ '--c': x.color } as React.CSSProperties}>
                    <span className="pill-w"><span className="pill">{Math.floor(x.t / 60)}'</span></span>
                    <span className="txt">
                      <b>{x.title}</b>
                      {on && <span>{x.text}</span>}
                      {on && prev && layers.ghost && <span className="ghost"><i />{ghostLine(x, s, prev)}</span>}
                    </span>
                  </button>
                </li>
              )
            })}
          </ol>
          <div className="story-nav">
            <button onClick={() => goto(m - 1)}>‹ Anterior</button>
            <button className="play" onClick={() => goto(m + 1)}>Seguinte ›</button>
          </div>
          <Link className="go-link" to={`/sessao/${t.id}`}>Ver o replay completo →</Link>
        </aside>
      </div>

      <Compare mode={cmp} setMode={setCmp} t={t} prevT={prevT} all={all} />
    </>
  )
}

function Compare({ mode, setMode, t, prevT, all }: { mode: 'semana' | 'treino'; setMode: (m: 'semana' | 'treino') => void; t: TrainingItem; prevT?: TrainingItem; all: TrainingItem[] }) {
  const wk = weekStart(t.date), pwk = addDays(wk, -7)
  const sum = (from: string) => {
    const xs = all.filter((x) => weekStart(x.date) === from)
    return { n: xs.length, km: xs.reduce((a, x) => a + x.km, 0), sp: xs.reduce((a, x) => a + x.sprints, 0), v: Math.max(0, ...xs.map((x) => x.vmax)), hi: xs.reduce((a, x) => a + x.highMin, 0) }
  }
  const a = sum(pwk), b = sum(wk)
  const sd = (iso: string) => longFmt.format(asDate(iso))
  const rows: [string, number, number, (n: number) => string, string][] = mode === 'semana'
    ? [['Treinos', a.n, b.n, String, ''], ['Distância total', a.km, b.km, (n) => `${fmt(n)} km`, ' km'], ['Sprints', a.sp, b.sp, String, ''], ['Velocidade máx.', a.v, b.v, (n) => fmt(n), ' km/h'], ['Alta intensidade', a.hi, b.hi, (n) => `${n}'`, "'"]]
    : prevT ? [['Duração', prevT.minutes, t.minutes, (n) => `${n}'`, "'"], ['Distância', prevT.km, t.km, (n) => `${fmt(n)} km`, ' km'], ['Sprints', prevT.sprints, t.sprints, String, ''], ['Velocidade máx.', prevT.vmax, t.vmax, (n) => fmt(n), ' km/h'], ['Alta intensidade', prevT.highMin, t.highMin, (n) => `${n}'`, "'"]] : []
  const labels = mode === 'semana' ? [`Semana anterior`, `Esta semana`] : [prevT ? sd(prevT.date) : '', sd(t.date)]
  const better = rows.filter(([, x, y]) => y > x).length
  return (
    <section className="cmp">
      <div className="cmp-head">
        <h2>{mode === 'semana' ? 'Esta semana vs. semana passada' : 'Este treino vs. o anterior'}</h2>
        <div className="seg" role="group" aria-label="Comparar por">
          <button aria-pressed={mode === 'semana'} onClick={() => setMode('semana')}>Por semana</button>
          <button aria-pressed={mode === 'treino'} onClick={() => setMode('treino')} disabled={!prevT}>Por treino</button>
        </div>
      </div>
      {rows.length === 0 || (mode === 'semana' && a.n === 0) ? <p className="note">Ainda não há com que comparar.</p> : (
        <>
          <div className="cmp-legend"><span><i className="prev" />{labels[0]}</span><span><i className="cur" />{labels[1]}</span></div>
          {rows.map(([label, x, y, f, u]) => {
            const mx = Math.max(x, y) || 1, d = +(y - x).toFixed(1)
            return (
              <div key={label} className="cmp-row">
                <div className="cmp-nums">
                  <b className="prev">{f(x)}</b>
                  <span><small>{label}</small><em className={d > 0 ? 'up' : d < 0 ? 'down' : 'eq'}>{d > 0 ? `▲ +${fmt(d, Number.isInteger(d) ? 0 : 1)}${u}` : d < 0 ? `▼ ${fmt(d, Number.isInteger(d) ? 0 : 1)}${u}` : '='}</em></span>
                  <b className="cur">{f(y)}</b>
                </div>
                <div className="cmp-bars">
                  <div><i className="prev" style={{ width: `${(x / mx) * 100}%` }} /></div>
                  <div><i className="cur" style={{ width: `${(y / mx) * 100}%` }} /></div>
                </div>
              </div>
            )
          })}
          <p className="lead">{better >= 4 ? 'Melhor em quase tudo.' : better >= 2 ? `Melhor em ${better} de ${rows.length} números.` : 'Mais leve do que a anterior.'}</p>
        </>
      )}
    </section>
  )
}
