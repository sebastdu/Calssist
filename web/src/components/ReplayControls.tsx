import type { ReplayController, ViewMode } from '../lib/replay'
import { useReplay } from '../hooks/useReplay'

const MODES: [ViewMode, string][] = [['heat', 'Mapa de calor'], ['trail', 'Rasto'], ['spr', 'Sprints']]
const SPEEDS = [40, 80, 160]

export function ReplayControls({ replay }: { replay: ReplayController }) {
  const { idx, playing, mode, speed } = useReplay(replay)
  const atEnd = idx >= replay.last
  return (
    <div className="ctrl">
      <button className="play" onClick={() => replay.toggle()}>
        {playing ? '❚❚ Pausa' : atEnd ? '▶ Replay do treino' : '▶ Continuar'}
      </button>
      <div className="seg" role="group" aria-label="Vista">
        {MODES.map(([m, l]) => <button key={m} aria-pressed={mode === m} onClick={() => replay.setMode(m)}>{l}</button>)}
      </div>
      <div className="seg" role="group" aria-label="Velocidade do replay">
        {SPEEDS.map((x) => <button key={x} aria-pressed={speed === x} onClick={() => replay.setSpeed(x)}>{x}×</button>)}
      </div>
      <input
        type="range" min={0} max={1000} aria-label="Momento do treino"
        value={Math.round((idx / replay.last) * 1000)}
        onChange={(e) => { replay.pause(); replay.seek((+e.target.value / 1000) * replay.last) }}
      />
    </div>
  )
}
