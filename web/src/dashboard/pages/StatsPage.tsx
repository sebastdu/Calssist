import { useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { useTrainings } from '../queries'
import type { TrainingItem } from '../api'
import { ErrorBox, Loading } from '../Status'
import { useSize } from '../../hooks/useSize'
import { useTween } from '../../hooks/useTween'
import { weekStart, isoWeek } from '../../lib/card'
import { fmt } from '../../lib/format'
import { ChalkArt } from '../../components/Chalk'
import './stats.css'

type Period = '4s' | '3m' | 'all'
const PERIODS: [Period, string, number][] = [['4s', '4 semanas', 28], ['3m', '3 meses', 91], ['all', 'Tudo', Infinity]]
const ZONES = [['Parado', '#2c4a3e'], ['A andar', '#6f9a8a'], ['Trote', '#1EE89D'], ['Corrida', '#ffc83d'], ['Sprint', '#ff5a4e']] as const

const asDate = (iso: string) => new Date(`${iso}T00:00:00Z`)
const addDays = (iso: string, n: number) => { const d = asDate(iso); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10) }
const dayFmt = new Intl.DateTimeFormat('pt-PT', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })
const sd = (iso: string) => dayFmt.format(asDate(iso)).replace(/\./g, '')
const hm = (sec: number) => `${Math.floor(sec / 3600)} h ${String(Math.round((sec % 3600) / 60)).padStart(2, '0')}`

/** Número que sobe até ao valor (e desliza quando o período muda). */
function Count({ value, dec = 0 }: { value: number; dec?: number }) {
  const v = useTween(value)
  return <>{fmt(v, dec)}</>
}

/** Vista "Stats": os números todos, sem história. */
export default function StatsPage() {
  const q = useTrainings()
  const [period, setPeriod] = useState<Period>('3m')
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} />
  const all = [...q.data].sort((a, b) => a.date.localeCompare(b.date))
  if (!all.length) return <div className="empty"><ChalkArt name="graph" className="dchalk empty-art" /><p className="lead">Ainda não há treinos. Os números aparecem aqui depois do primeiro.</p></div>
  const lastDay = all[all.length - 1].date
  const days = PERIODS.find((p) => p[0] === period)![2]
  const xs = days === Infinity ? all : all.filter((t) => t.date > addDays(lastDay, -days))
  return <StatsView xs={xs} all={all} period={period} setPeriod={setPeriod} />
}

function StatsView({ xs, all, period, setPeriod }: { xs: TrainingItem[]; all: TrainingItem[]; period: Period; setPeriod: (p: Period) => void }) {
  const zone = [0, 1, 2, 3, 4].map((k) => xs.reduce((a, t) => a + t.zoneSec[k], 0))
  const totals: [string, number, number, string][] = [
    ['Sessões', xs.length, 0, ''],
    ['Distância', xs.reduce((a, t) => a + t.km, 0), 0, 'km'],
    ['Tempo', Math.round(xs.reduce((a, t) => a + t.minutes, 0) / 60), 0, 'h'],
    ['Sprints', xs.reduce((a, t) => a + t.sprints, 0), 0, ''],
    ['Vel. máx.', Math.max(...xs.map((t) => t.vmax)), 1, 'km/h'],
  ]

  return (
    <div className="stats">
      <header className="stats-head">
        <div>
          <h1>Stats</h1>
          <p className="note">Todos os números, sem história. {PERIODS.find((p) => p[0] === period)![1] === 'Tudo' ? 'Desde o primeiro treino' : `Últimas ${period === '4s' ? '4 semanas' : '13 semanas'}`} · {xs.length} treinos.</p>
        </div>
        <div className="seg" role="group" aria-label="Período">
          {PERIODS.map(([id, label]) => <button key={id} aria-pressed={period === id} onClick={() => setPeriod(id)}>{label}</button>)}
        </div>
      </header>

      <div className="totals">
        {totals.map(([l, v, d, u]) => <div key={l}><small>{l}</small><b><Count value={v} dec={d} /> <i>{u}</i></b></div>)}
      </div>

      <div className="stats-row">
        <section className="st-zones">
          <h2>Onde passas o tempo</h2>
          <p className="note">Tempo por zona de velocidade</p>
          <Zones zone={zone} />
        </section>
        <section className="st-weeks">
          <h2>Distância por semana</h2>
          <WeekBars xs={xs} />
        </section>
      </div>

      <div className="stats-row">
        <section className="st-speed">
          <h2>Velocidade máxima por treino</h2>
          <p className="note">km/h · cada ponto é um treino · a linha é a média dos últimos 4</p>
          <SpeedDots xs={xs} />
        </section>
        <section className="st-cal">
          <h2>Regularidade</h2>
          <Calendar xs={xs} all={all} />
        </section>
      </div>

      <Records xs={xs} all={all} />
      <SessionsTable xs={xs} />
    </div>
  )
}

/** Donut das zonas + legenda. Ao passar numa fatia (ou na legenda) ela sai um pouco e as outras ficam esbatidas. */
function Zones({ zone }: { zone: number[] }) {
  const [hi, setHi] = useState<number | null>(null)
  const grow = useTween(1, 1100)
  const tot = zone.reduce((a, b) => a + b, 0) || 1, C = 2 * Math.PI * 76
  const lens = zone.map((v) => (C * v) / tot)
  const offs = lens.map((_, i) => lens.slice(0, i).reduce((a, b) => a + b, 0))
  const pct = (k: number) => Math.round((zone[k] / tot) * 100)
  const running = Math.round(((zone[2] + zone[3] + zone[4]) / tot) * 100)
  return (
    <div className="donut-wrap" onMouseLeave={() => setHi(null)}>
      <div className="donut">
        <svg width="200" height="200" viewBox="-10 -10 220 220" role="img" aria-label={`${running}% do tempo a correr`}>
          {zone.map((_, i) => {
            // direção do meio da fatia (o svg está rodado -90°, por isso 0 rad = topo)
            const mid = ((offs[i] + lens[i] / 2) / C) * 2 * Math.PI, out = hi === i ? 7 : 0
            return (
              <circle key={i} cx="100" cy="100" r="76" fill="none" stroke={ZONES[i][1]}
                strokeWidth={hi === i ? 32 : 26}
                strokeDasharray={`${Math.max(0, lens[i] * grow - 2)} ${C}`} strokeDashoffset={-offs[i] * grow}
                className={hi != null && hi !== i ? 'dim' : undefined}
                style={{ transform: `translate(${(out * Math.cos(mid)).toFixed(1)}px, ${(out * Math.sin(mid)).toFixed(1)}px)` }}
                onMouseEnter={() => setHi(i)} />
            )
          })}
        </svg>
        <div className="donut-c" aria-live="polite">
          {hi == null
            ? <><b><Count value={running} />%</b><small>a correr</small></>
            : <><b style={{ color: hi === 0 ? '#9db7ab' : ZONES[hi][1] }}>{pct(hi)}%</b><small>{ZONES[hi][0].toLowerCase()}</small></>}
        </div>
      </div>
      <ul className="donut-legend">
        {ZONES.map(([n, c], k) => (
          <li key={n} className={hi != null && hi !== k ? 'dim' : hi === k ? 'on' : undefined}>
            <button onMouseEnter={() => setHi(k)} onFocus={() => setHi(k)} onBlur={() => setHi(null)} aria-label={`${n}: ${pct(k)}%, ${hm(zone[k])}`}>
              <i style={{ background: c }} /><span>{n}</span><small>{hm(zone[k])}</small><b>{pct(k)}%</b>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

function WeekBars({ xs }: { xs: TrainingItem[] }) {
  const [hi, setHi] = useState<number | null>(null)
  const weeks = useMemo(() => {
    const m = new Map<string, { km: number; n: number }>()
    for (const t of xs) { const k = weekStart(t.date), w = m.get(k) ?? { km: 0, n: 0 }; m.set(k, { km: w.km + t.km, n: w.n + 1 }) }
    return [...m.entries()].sort().slice(-12)
  }, [xs])
  const max = Math.max(...weeks.map((w) => w[1].km), 1)
  const avg = weeks.reduce((a, w) => a + w[1].km, 0) / (weeks.length || 1)
  const h = hi != null ? weeks[hi] : null
  return (
    <>
      <p className="note" aria-live="polite">
        {h ? <>Semana {isoWeek(h[0])}: <b>{fmt(h[1].km)} km</b> em {h[1].n} {h[1].n === 1 ? 'treino' : 'treinos'} · {h[1].km >= avg ? '▲' : '▼'} {fmt(Math.abs(h[1].km - avg))} km vs. média</>
          : <>km nas últimas {weeks.length} semanas · média {fmt(avg)} km</>}
      </p>
      <div className="wbars" role="img" aria-label={`Distância por semana, média ${fmt(avg)} km`} onMouseLeave={() => setHi(null)}>
        <span className="wbars-avg" style={{ bottom: `${(avg / max) * 190}px` }}><em>média</em></span>
        {weeks.map(([k, w], i) => (
          <div key={k} className={hi == null ? undefined : hi === i ? 'on' : 'dim'} onMouseEnter={() => setHi(i)}>
            <small>{fmt(w.km)}</small>
            <i style={{ height: `${(w.km / max) * 190}px`, animationDelay: `${i * 45}ms`, opacity: hi == null && i !== weeks.length - 1 ? 0.75 : undefined }} />
            <span>S{isoWeek(k)}</span>
          </div>
        ))}
      </div>
    </>
  )
}

function SpeedDots({ xs }: { xs: TrainingItem[] }) {
  const ref = useRef<HTMLDivElement>(null)
  const { w } = useSize(ref)
  const [hov, setHov] = useState<number | null>(null)
  const H = 240, L = 40, R = 12, T = 20, B = 30
  const vs = xs.map((t) => t.vmax)
  const lo = Math.floor(Math.min(...vs) - 1), hi = Math.ceil(Math.max(...vs) + 1)
  const x = (i: number) => (xs.length < 2 ? (w + L) / 2 : L + (i * (w - L - R)) / (xs.length - 1))
  const y = (v: number) => H - B - ((v - lo) / (hi - lo || 1)) * (H - T - B)
  const ma = vs.map((_, i) => { const a = vs.slice(Math.max(0, i - 3), i + 1); return a.reduce((s, v) => s + v, 0) / a.length })
  const rec = vs.indexOf(Math.max(...vs))
  const ticks = Array.from({ length: 4 }, (_, k) => lo + ((hi - lo) * k) / 3)
  const t = hov != null ? xs[hov] : null
  const prev = hov != null && hov > 0 ? vs[hov - 1] : null
  return (
    <div ref={ref} className="sdots" onMouseLeave={() => setHov(null)}>
      {w > 0 && (
        <svg width={w} height={H} role="img" aria-label={`Velocidade máxima de ${xs.length} treinos, de ${fmt(vs[0])} a ${fmt(vs[vs.length - 1])} km/h`}>
          {ticks.map((v) => (
            <g key={v}>
              <line x1={L} x2={w - R} y1={y(v)} y2={y(v)} stroke="rgba(234,246,240,.08)" />
              <text x={L - 8} y={y(v) + 4} textAnchor="end" className="ax">{fmt(v, 0)}</text>
            </g>
          ))}
          <polyline key={xs.length} className="ma" pathLength={1} points={ma.map((v, i) => `${x(i)},${y(v)}`).join(' ')} fill="none" stroke="#eaf6f0" strokeWidth="2" />
          {hov != null && <line x1={x(hov)} x2={x(hov)} y1={T - 6} y2={H - B} stroke="rgba(234,246,240,.25)" strokeDasharray="3 4" />}
          <circle cx={x(rec)} cy={y(vs[rec])} r={10} fill="none" stroke="#ffc83d" strokeWidth={2} />
          {hov !== rec && <text x={x(rec) > w - 160 ? x(rec) - 16 : x(rec) + 16} y={y(vs[rec]) - 12} textAnchor={x(rec) > w - 160 ? 'end' : 'start'} className="rec">Recorde · {fmt(vs[rec])}</text>}
          {xs.map((d, i) => (
            <Link key={d.id} to={`/dia/${d.date}`} aria-label={`${sd(d.date)}: ${fmt(d.vmax)} km/h`} onFocus={() => setHov(i)} onBlur={() => setHov(null)}>
              <circle className="dot" cx={x(i)} cy={y(d.vmax)} r={hov === i ? 8 : 5} fill={i === rec ? '#ffc83d' : '#1EE89D'} style={{ animationDelay: `${i * 25}ms` }} />
              <circle cx={x(i)} cy={y(d.vmax)} r={14} fill="transparent" onMouseEnter={() => setHov(i)} />
            </Link>
          ))}
          <text x={L} y={H - 8} className="ax">{sd(xs[0].date)}</text>
          <text x={w - R} y={H - 8} textAnchor="end" className="ax">{sd(xs[xs.length - 1].date)}</text>
        </svg>
      )}
      {t && hov != null && (
        <div className={`tip${y(t.vmax) < 80 ? ' below' : ''}`} style={{ left: Math.min(Math.max(x(hov), 80), w - 80), top: y(t.vmax) }} role="status">
          <small>{sd(t.date)}</small>
          <b>{fmt(t.vmax)} <i>km/h</i></b>
          {hov === rec ? <span className="amb">★ Recorde do período</span>
            : prev != null && <span className={t.vmax >= prev ? 'up' : 'down'}>{t.vmax >= prev ? '▲' : '▼'} {fmt(Math.abs(t.vmax - prev))} vs. treino anterior</span>}
        </div>
      )}
    </div>
  )
}

function Calendar({ xs, all }: { xs: TrainingItem[]; all: TrainingItem[] }) {
  const last = all[all.length - 1].date
  const start = weekStart(xs[0].date), end = addDays(weekStart(last), 6)
  const byDay = new Map(all.map((t) => [t.date, t]))
  const maxKm = Math.max(...xs.map((t) => t.km))
  const cells: { d: string; c: string; tip: string }[] = []
  for (let d = start; d <= end; d = addDays(d, 1)) {
    const t = byDay.get(d)
    const k = t ? t.km / maxKm : 0
    cells.push({ d, c: !t ? '#0f2019' : k > 0.95 ? '#1EE89D' : k > 0.85 ? '#19a874' : '#145c42', tip: t ? `${sd(d)}: ${fmt(t.km)} km` : `${sd(d)}: descanso` })
  }
  // semanas seguidas com pelo menos um treino, a contar da última
  const weeks = [...new Set(all.map((t) => weekStart(t.date)))].sort()
  let streak = 1
  for (let i = weeks.length - 1; i > 0 && addDays(weeks[i - 1], 7) === weeks[i]; i--) streak++
  return (
    <>
      <p className="note">Cada quadrado é um dia · {streak} {streak === 1 ? 'semana' : 'semanas'} seguidas a treinar</p>
      <div className="cal">
        <div className="cal-wd" aria-hidden="true"><span>S</span><span>T</span><span>Q</span><span>Q</span><span>S</span><span>S</span><span>D</span></div>
        <div className="cal-grid" role="img" aria-label={`Calendário de treinos: ${xs.length} treinos`}>
          {cells.map((c) => <i key={c.d} title={c.tip} style={{ background: c.c, outline: c.d === last ? '2px solid #eaf6f0' : undefined }} />)}
        </div>
      </div>
      <div className="cal-legend">Descanso <i style={{ background: '#0f2019' }} /><i style={{ background: '#145c42' }} /><i style={{ background: '#19a874' }} /><i style={{ background: '#1EE89D' }} /> Mais km</div>
    </>
  )
}

function Records({ xs, all }: { xs: TrainingItem[]; all: TrainingItem[] }) {
  const best = (f: (t: TrainingItem) => number) => xs.reduce((m, t) => (f(t) > f(m) ? t : m))
  const v = best((t) => t.vmax), d = best((t) => t.km), s = best((t) => t.sprints)
  const wk = new Map<string, number>()
  for (const t of xs) wk.set(weekStart(t.date), (wk.get(weekStart(t.date)) ?? 0) + t.km)
  const bw = [...wk.entries()].reduce((m, e) => (e[1] > m[1] ? e : m))
  const weeks = [...new Set(all.map((t) => weekStart(t.date)))].sort()
  let run = 1, top = 1
  for (let i = 1; i < weeks.length; i++) { run = addDays(weeks[i - 1], 7) === weeks[i] ? run + 1 : 1; top = Math.max(top, run) }
  const recs: [string, number, number, string, string, string?][] = [
    ['Velocidade máx.', v.vmax, 1, ' km/h', sd(v.date), `/dia/${v.date}`],
    ['Maior distância', d.km, 1, ' km', sd(d.date), `/dia/${d.date}`],
    ['Mais sprints', s.sprints, 0, '', sd(s.date), `/dia/${s.date}`],
    ['Semana com mais km', bw[1], 1, ' km', `Semana ${isoWeek(bw[0])}`, `/dia/${bw[0]}`],
    ['Mais semanas seguidas', top, 0, '', 'sem falhar'],
  ]
  return (
    <section>
      <h2>Recordes</h2>
      <div className="recs">
        {recs.map(([l, val, dec, unit, when, to]) => {
          const inner = <><small>{l}</small><b><Count value={val} dec={dec} />{unit}</b><span>{when}{to ? ' →' : ''}</span></>
          return to ? <Link key={l} to={to}>{inner}</Link> : <div key={l}>{inner}</div>
        })}
      </div>
    </section>
  )
}

type Col = 'date' | 'minutes' | 'km' | 'vmax' | 'sprints' | 'highMin'
const COLS: [Col, string, (t: TrainingItem) => string][] = [
  ['date', 'Data', (t) => sd(t.date)],
  ['minutes', 'Duração', (t) => `${t.minutes}'`],
  ['km', 'Distância', (t) => `${fmt(t.km, 2)} km`],
  ['vmax', 'Vel. máx.', (t) => `${fmt(t.vmax)} km/h`],
  ['sprints', 'Sprints', (t) => String(t.sprints)],
  ['highMin', 'Alta intensidade', (t) => `${t.highMin}'`],
]

function SessionsTable({ xs }: { xs: TrainingItem[] }) {
  const [sort, setSort] = useState<{ col: Col; desc: boolean }>({ col: 'date', desc: true })
  const [showAll, setShowAll] = useState(false)
  const rows = [...xs].sort((a, b) => {
    const k = sort.col, r = k === 'date' ? a.date.localeCompare(b.date) : (a[k] as number) - (b[k] as number)
    return sort.desc ? -r : r
  })
  // o melhor de cada coluna fica a dourado (se não forem todos iguais)
  const max = Object.fromEntries(COLS.slice(1).map(([c]) => {
    const v = xs.map((t) => t[c] as number)
    return [c, Math.max(...v) === Math.min(...v) ? NaN : Math.max(...v)]
  }))
  const csv = () => {
    const head = 'data,inicio,minutos,km,vel_max_kmh,sprints,min_alta_intensidade,min_ativo'
    const body = [...xs].sort((a, b) => a.date.localeCompare(b.date)).map((t) => [t.date, t.start, t.minutes, t.km.toFixed(3), t.vmax.toFixed(1), t.sprints, t.highMin, t.activeMin].join(','))
    const url = URL.createObjectURL(new Blob([[head, ...body].join('\n') + '\n'], { type: 'text/csv' }))
    const a = document.createElement('a')
    a.href = url; a.download = 'calssist_treinos.csv'; a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  const shown = showAll ? rows : rows.slice(0, 8)
  return (
    <section>
      <div className="tbl-head">
        <h2>Todas as sessões</h2>
        <button onClick={csv}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 3v12" /><path d="m7 10 5 5 5-5" /><path d="M5 21h14" /></svg>
          Exportar CSV
        </button>
      </div>
      <div className="scroll-x">
        <table className="stbl">
          <thead>
            <tr>
              {COLS.map(([c, label]) => (
                <th key={c} scope="col" className={c === 'date' ? undefined : 'n'} aria-sort={sort.col === c ? (sort.desc ? 'descending' : 'ascending') : 'none'}>
                  <button onClick={() => setSort({ col: c, desc: sort.col === c ? !sort.desc : true })}>{label}{sort.col === c ? (sort.desc ? ' ▾' : ' ▴') : ''}</button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((t) => (
              <tr key={t.id}>
                {COLS.map(([c, , f]) => c === 'date'
                  ? <th key={c} scope="row"><Link to={`/dia/${t.date}`}>{f(t)}</Link></th>
                  : <td key={c} className={`n${t[c] === max[c] ? ' best' : ''}`}>{f(t)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > 8 && (
        <p className="note">A mostrar {shown.length} de {rows.length} · <button className="linkish" onClick={() => setShowAll(!showAll)}>{showAll ? 'Mostrar menos' : 'Ver todas'}</button></p>
      )}
    </section>
  )
}
