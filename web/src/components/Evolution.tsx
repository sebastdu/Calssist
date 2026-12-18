import type { TrainingSummary } from '../lib/types'
import { fmt } from '../lib/format'
import { useCountUp } from '../hooks/motion'

/** Barras de distância por treino; o recorde fica a vermelho. */
export function EvolutionBars({ items }: { items: TrainingSummary[] }) {
  const max = Math.max(...items.map((e) => e.km))
  return (
    <>
      <div className="bars rv">
        {items.map((e, i) => (
          <div key={i} className={`bar${e.km === max ? ' rec' : ''}`} style={{ height: `${(e.km / max) * 100}%`, '--i': i } as React.CSSProperties}>
            <b>{fmt(e.km)}</b>
          </div>
        ))}
      </div>
      <div className="days">{items.map((e, i) => <span key={i}>{e.day}</span>)}</div>
    </>
  )
}

export function Kpi({ value, dec = 1, prefix = '', suffix = '', label, delay = 0, accent }: {
  value: number; dec?: number; prefix?: string; suffix?: string; label: string; delay?: number; accent?: string
}) {
  const [ref, v] = useCountUp(value)
  return (
    <div className="kpi rv" style={{ '--d': `${delay}s`, borderColor: accent } as React.CSSProperties}>
      <b ref={ref}>{prefix}{fmt(v, dec)}{suffix}</b>
      <span>{label}</span>
    </div>
  )
}
