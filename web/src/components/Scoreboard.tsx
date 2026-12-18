import type { ReplayController } from '../lib/replay'
import { useReplay } from '../hooks/useReplay'
import { fmt } from '../lib/format'

/** Placar com as métricas acumuladas até ao momento do replay. */
export function Scoreboard({ replay, className = '' }: { replay: ReplayController; className?: string }) {
  const { idx } = useReplay(replay)
  const s = replay.session
  return (
    <div className={`board ${className}`} aria-live="polite">
      <div><small>Distância</small><b>{fmt(s.dist[idx] / 1000, 2)}</b><i>km</i></div>
      <div><small>Vel. máxima</small><b>{fmt(s.vmax[idx])}</b><i>km/h</i></div>
      <div><small>Sprints</small><b>{s.sprints[idx]}</b></div>
      <div><small>Tempo ativo</small><b>{Math.round(s.active[idx] / 60)}</b><i>min</i></div>
    </div>
  )
}
