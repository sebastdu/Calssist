import type { TrainingSummary } from '../../lib/types'
import { EvolutionBars, Kpi } from '../../components/Evolution'
import { evolutionStats } from '../../lib/metrics'
import { fmt } from '../../lib/format'
import { Chalk } from '../../components/Chalk'

export function Evolution({ history }: { history: TrainingSummary[] }) {
  const st = evolutionStats(history)
  return (
    <section className="band alt has-chalk" id="evolucao">
      <Chalk left="stopwatch" right="graph" />
      <div className="wrap">
        <h2 className="rv">Velocidade máxima média subiu {fmt(st.vmaxGain)} km/h em quatro semanas.</h2>
        <div className="evo">
          <div>
            <EvolutionBars items={history} />
            <p className="note">Distância por treino nas últimas 4 semanas (quartas, sextas e domingos). A vermelho, o recorde. Dados simulados.</p>
          </div>
          <div>
            <Kpi value={st.maxKm} dec={2} suffix=" km" label={`Recorde de distância (${st.recDay})`} />
            <Kpi value={st.vmaxGain} prefix="+" suffix=" km/h" label="Velocidade máxima: últimos 4 treinos vs primeiros 4" delay={0.15} />
            <Kpi value={history.length} dec={0} suffix=" treinos" label="3 por semana, sempre gravados e enviados no fim" delay={0.3} accent="var(--amb)" />
          </div>
        </div>
      </div>
    </section>
  )
}
