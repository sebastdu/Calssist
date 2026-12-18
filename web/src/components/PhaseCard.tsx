import type { Phase, Session } from '../lib/types'
import { fmt, mmss } from '../lib/format'
import { phaseStats } from '../lib/metrics'
import { MiniPitch } from './MiniPitch'

/** Cartão de uma fase do treino com mini-mapa de posições. */
export function PhaseCard({ session, phase, delay = 0, onOpen }: { session: Session; phase: Phase; delay?: number; onOpen?: () => void }) {
  const st = phaseStats(session, phase)
  return (
    <div className="ph rv" style={{ '--d': `${delay}s` } as React.CSSProperties} tabIndex={0} role="button"
      onClick={onOpen} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen?.() } }}>
      <MiniPitch session={session} from={phase.a} to={phase.b} />
      <h3>{phase.name}</h3>
      <p>{mmss(phase.a)}–{mmss(phase.b)} · {phase.desc}</p>
      <dl>
        <div><dt>Distância</dt><dd>{st.meters} m</dd></div>
        <div><dt>Vel. máx.</dt><dd>{fmt(st.vmax)}</dd></div>
        <div><dt>Sprints</dt><dd>{st.sprints}</dd></div>
      </dl>
    </div>
  )
}
