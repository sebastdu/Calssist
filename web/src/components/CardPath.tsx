import { useRef } from 'react'
import { useSize } from '../hooks/useSize'
import { tierFor } from '../lib/card'
import { arrowHead } from '../lib/chalk'

/** Média do cartão semana a semana, com as faixas dos níveis por trás e as subidas de nível marcadas. */
export function CardPath({ weeks }: { weeks: { num: number; overall: number }[] }) {
  const ref = useRef<HTMLDivElement>(null)
  const { w } = useSize(ref)
  const H = 240, top = 16, bot = 210
  const vals = weeks.map((x) => x.overall)
  const lo = Math.min(58, Math.min(...vals) - 3), hi = Math.max(88, Math.max(...vals) + 3)
  const y = (v: number) => bot - ((v - lo) / (hi - lo)) * (bot - top)
  const pad = 28
  const x = (i: number) => (weeks.length === 1 ? w / 2 : pad + (i * (w - 2 * pad)) / (weeks.length - 1))
  const pts = weeks.map((wk, i) => [x(i), y(wk.overall)] as const)
  const line = pts.map(([a, b]) => `${a.toFixed(1)},${b.toFixed(1)}`).join(' ')
  const bands = [
    { from: 85, to: hi, c: '159,216,255', label: 'PICO · 85+' },
    { from: 75, to: 85, c: '255,200,61', label: 'DESTAQUE · 75–84' },
    { from: 65, to: 75, c: '30,232,157', label: 'EM FORMA · 65–74' },
    { from: lo, to: 65, c: '211,154,106', label: 'BASE' },
  ]
  // semanas em que o nível normal subiu (sem contar o "em chamas")
  const level = (v: number) => (v >= 85 ? 3 : v >= 75 ? 2 : v >= 65 ? 1 : 0)
  const ups = weeks.map((wk, i) => (i && level(wk.overall) > level(weeks[i - 1].overall) ? i : -1)).filter((i) => i > 0)
  const name = ['Base', 'Em forma', 'Destaque', 'Pico']
  return (
    <div className="cpath" ref={ref}>
      {w > 0 && (
        <svg width={w} height={H} role="img" aria-label={`Média do cartão nas últimas ${weeks.length} semanas: de ${vals[0]} para ${vals[vals.length - 1]}`}>
          {bands.map((b) => (
            <g key={b.label}>
              <rect x={0} y={y(b.to)} width={w} height={y(b.from) - y(b.to)} fill={`rgba(${b.c},.05)`} />
              <line x1={0} x2={w} y1={y(b.from)} y2={y(b.from)} stroke={`rgba(${b.c},.35)`} strokeDasharray="3 5" />
              <text x={w - 6} y={y(b.to) + 16} textAnchor="end" fill={`rgb(${b.c})`} className="cpath-band">{b.label}</text>
            </g>
          ))}
          <path d={`M${x(0)} ${bot} L${line.split(' ').join(' L')} L${x(weeks.length - 1)} ${bot} Z`} fill="rgba(30,232,157,.08)" />
          <polyline points={line} fill="none" stroke="#1EE89D" strokeWidth="3" strokeLinejoin="round" />
          {ups.map((i) => {
            const mx = (x(i - 1) + x(i)) / 2, right = mx > w - 220
            return (
              <g key={i}>
                <line x1={mx} x2={mx} y1={top} y2={bot} stroke="rgba(234,246,240,.3)" strokeDasharray="2 4" />
                <g className="chalk-art cpath-chalk" filter="url(#chalk)">
                  <text x={right ? mx - 30 : mx + 30} y={bot - 26} textAnchor={right ? 'end' : 'start'} className="chalk-txt" fontSize="22" transform={`rotate(-4 ${mx} ${bot - 26})`} style={{ '--i': 4 } as React.CSSProperties}>subiu para {name[level(weeks[i].overall)]}!</text>
                  <path d={`M${right ? mx - 26 : mx + 26} ${bot - 50} Q${right ? mx - 8 : mx + 8} ${bot - 70} ${mx + (right ? -3 : 3)} ${y(weeks[i].overall) + 14}`} pathLength={1} style={{ '--i': 0 } as React.CSSProperties} />
                  <path d={arrowHead(mx + (right ? -3 : 3), y(weeks[i].overall) + 14, right ? mx - 8 : mx + 8, bot - 70, 10)} pathLength={1} style={{ '--i': 6 } as React.CSSProperties} />
                </g>
              </g>
            )
          })}
          {pts.map(([a, b], i) => {
            const lastOne = i === pts.length - 1
            const t = tierFor(weeks[i].overall)
            return lastOne
              ? <g key={i}><circle cx={a} cy={b} r={14} fill="rgba(30,232,157,.2)" /><circle cx={a} cy={b} r={7} fill={t.c} /></g>
              : <circle key={i} cx={a} cy={b} r={5} fill="#06100c" stroke={t.c} strokeWidth={2.5} />
          })}
        </svg>
      )}
      <div className="cpath-x">
        {weeks.map((wk, i) => (
          <span key={wk.num} style={{ left: x(i) }}>
            <b style={{ color: tierFor(wk.overall).c }}>{wk.overall}</b>
            <small>S{wk.num}</small>
          </span>
        ))}
      </div>
    </div>
  )
}
