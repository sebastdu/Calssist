import type { ReplayController } from '../../lib/replay'
import { Timeline, ZoneLegend } from '../../components/Timeline'
import { PhaseCard } from '../../components/PhaseCard'
import { indexAt } from '../../lib/metrics'
import { Chalk } from '../../components/Chalk'

const toReplay = () => document.getElementById('replay')?.scrollIntoView({ behavior: 'smooth' })

export function SessionBreakdown({ replay }: { replay: ReplayController }) {
  const s = replay.session
  return (
    <section className="band has-chalk" id="treino">
      <Chalk left="play1" right="play2" />
      <div className="wrap">
        <h2 className="rv">O treino em quatro partes.</h2>
        <p className="lead rv" style={{ '--d': '.15s' } as React.CSSProperties}>A velocidade de cada 10 segundos, pintada pela zona. Clica na linha do tempo para saltar o replay para esse momento.</p>
        <Timeline replay={replay} className="rv" onSeek={toReplay} />
        <ZoneLegend />
        <div className="phases">
          {s.phases.map((p, k) => (
            <PhaseCard key={p.name} session={s} phase={p} delay={k * 0.12} onOpen={() => { toReplay(); replay.play(indexAt(s, p.a)) }} />
          ))}
        </div>
      </div>
    </section>
  )
}
