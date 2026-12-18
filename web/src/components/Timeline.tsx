import { useMemo, useRef } from 'react'
import type { ReplayController } from '../lib/replay'
import { useReplay } from '../hooks/useReplay'
import { useSize } from '../hooks/useSize'
import { ZONE_COLORS, ZONE_LIMITS, zone } from '../lib/zones'
import { indexAt } from '../lib/metrics'

/** Velocidade média de cada 10 s, pintada pela zona. Clicar salta o replay para esse momento. */
export function Timeline({ replay, onSeek, className = '' }: { replay: ReplayController; onSeek?: () => void; className?: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const { w, h } = useSize(ref)
  const { idx } = useReplay(replay)
  const s = replay.session
  const tmax = s.samples[s.samples.length - 1].t
  const top = 24, bot = 22
  const X = (t: number) => (t / tmax) * w
  const Y = (v: number) => h - bot - (Math.min(v, 30) / 30) * (h - top - bot)

  const bars = useMemo(() => {
    const step = s.hz * 10, out: { t: number; v: number }[] = []
    for (let i = 0; i + step <= s.samples.length; i += step) {
      let m = 0
      for (let j = i; j < i + step; j++) m += s.smooth[j]
      out.push({ t: s.samples[i].t, v: m / step })
    }
    return out
  }, [s])

  const tickEvery = w < 520 ? 20 : 10
  const ticks = Array.from({ length: Math.floor(tmax / 60 / tickEvery) + 1 }, (_, k) => k * tickEvery)
  const bw = Math.max(1, X(10) - 0.6)

  return (
    <div
      className={`tl ${className}`} ref={ref} role="img" aria-label="Velocidade ao longo do treino"
      onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect()
        replay.pause()
        replay.seek(indexAt(s, ((e.clientX - r.left) / r.width) * tmax))
        onSeek?.()
      }}
    >
      {w > 0 && (
        <svg width={w} height={h}>
          {s.phases.map((p, k) => (
            <g key={p.name}>
              <rect x={X(p.a)} y={0} width={X(p.b) - X(p.a)} height={h - bot} fill={k % 2 ? 'rgba(234,246,240,.03)' : 'rgba(234,246,240,.06)'} />
              {X(p.b) - X(p.a) > p.name.length * 8 + 12 && <text x={X(p.a) + 6} y={16} className="tl-label">{p.name}</text>}
            </g>
          ))}
          {bars.map((b) => <rect key={b.t} x={X(b.t)} y={Y(b.v)} width={bw} height={h - bot - Y(b.v)} fill={ZONE_COLORS[zone(b.v)]} />)}
          {ZONE_LIMITS.map((v) => (
            <g key={v}>
              <line x1={0} x2={w} y1={Y(v)} y2={Y(v)} stroke="rgba(234,246,240,.12)" />
              <text x={w - 4} y={Y(v) - 4} textAnchor="end" className="tl-axis">{String(v).replace('.', ',')} km/h</text>
            </g>
          ))}
          {ticks.map((m) => <text key={m} x={Math.min(X(m * 60), w - 24)} y={h - 4} className="tl-axis">{m}'</text>)}
          <line x1={X(s.samples[idx].t)} x2={X(s.samples[idx].t)} y1={0} y2={h - bot} stroke="#eaf6f0" strokeWidth={1.5} />
        </svg>
      )}
    </div>
  )
}

export function ZoneLegend() {
  return (
    <div className="legend">
      <span style={{ '--c': 'var(--walk)' } as React.CSSProperties}>Andar &lt; 7,2 km/h</span>
      <span style={{ '--c': 'var(--g)' } as React.CSSProperties}>Trote 7,2–14,4</span>
      <span style={{ '--c': 'var(--amb)' } as React.CSSProperties}>Corrida 14,4–19,8</span>
      <span style={{ '--c': 'var(--hot)' } as React.CSSProperties}>Sprint &gt; 19,8</span>
    </div>
  )
}
