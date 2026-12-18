import { deltaClass, deltaText, type AttrCode } from '../lib/card'

export interface HexAttr {
  code: AttrCode
  name: string
  /** null = ainda sem dados (fica no centro e mostra –) */
  value: number | null
  /** variação desde a semana anterior (undefined na primeira semana) */
  delta?: number
}

const C = 180, R = 120
const pt = (i: number, r: number) => {
  const a = ((-90 + i * 60) * Math.PI) / 180
  return [+(C + r * Math.cos(a)).toFixed(1), +(C + r * Math.sin(a)).toFixed(1)] as const
}
/** 40 fica no centro, 100 na ponta */
const sc = (v: number | null) => (v == null ? 0 : (R * Math.max(0, v - 40)) / 60)
const ring = (f: number) => [0, 1, 2, 3, 4, 5].map((i) => pt(i, R * f).join(',')).join(' ')


/** Hexágono dos 6 atributos: esta semana a cheio, a anterior a tracejado. As pontas são botões. */
export function Hexagon({ attrs, selected, onSelect }: { attrs: HexAttr[]; selected: AttrCode; onSelect: (c: AttrCode) => void }) {
  const cur = attrs.map((a, i) => pt(i, sc(a.value)))
  const prev = attrs.every((a) => a.delta != null) ? attrs.map((a, i) => pt(i, sc(a.value! - a.delta!)).join(',')).join(' ') : null
  const si = attrs.findIndex((a) => a.code === selected)
  return (
    <div className="hex">
      <svg width="360" height="360" viewBox="0 0 360 360" role="img"
        aria-label={`Atributos: ${attrs.map((a) => `${a.name} ${a.value ?? 'sem dados'}`).join(', ')}`}>
        <g fill="none" stroke="rgba(234,246,240,.1)">
          <polygon points={ring(0.25)} /><polygon points={ring(0.5)} /><polygon points={ring(0.75)} />
          <polygon points={ring(1)} stroke="rgba(234,246,240,.2)" />
          <path d={[0, 1, 2, 3, 4, 5].map((i) => `M180 180 L${pt(i, R).join(' ')}`).join(' ')} />
        </g>
        <path d={`M180 180 L${pt(si, R).join(' ')}`} stroke="rgba(30,232,157,.45)" strokeWidth="1.5" strokeDasharray="2 4" />
        {prev && <polygon className="hex-prev" points={prev} />}
        <polygon className="hex-cur" points={cur.map((p) => p.join(',')).join(' ')} />
        {cur.map(([x, y], i) => <circle key={i} cx={x} cy={y} r={i === si ? 7 : 4.5} className="hex-dot" />)}
      </svg>
      {attrs.map((a, i) => {
        const [lx, ly] = pt(i, R + 32)
        return (
          <button key={a.code} className={`hex-lbl${a.code === selected ? ' sel' : ''}`} style={{ left: lx, top: ly }}
            aria-pressed={a.code === selected} aria-label={`${a.name} ${a.value ?? 'sem dados'}`} onClick={() => onSelect(a.code)}>
            <small className={deltaClass(a.delta)}>{deltaText(a.delta)}</small>
            <b>{a.value ?? '–'}</b>
            <span>{a.code}</span>
          </button>
        )
      })}
    </div>
  )
}
