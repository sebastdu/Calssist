import type { ReplayController } from '../../lib/replay'
import { Scoreboard } from '../../components/Scoreboard'
import { ReplayPitch } from '../../components/ReplayPitch'
import { ReplayControls } from '../../components/ReplayControls'
import { Chalk } from '../../components/Chalk'

export function Hero({ replay }: { replay: ReplayController }) {
  return (
    <section className="band has-chalk" id="top">
      <Chalk left="formation" right="runs" />
      <div className="wrap hero" id="replay">
        <div className="ttl rv">
          <h1>Cada treino, visto como um jogo na TV.</h1>
          <p className="lead">Um tracker que grava o GPS e o acelerómetro durante o treino e, no fim, mostra onde jogaste, quanto correste e se estás a evoluir.</p>
        </div>
        <Scoreboard replay={replay} className="rv" />
        <ReplayPitch replay={replay} />
        <ReplayControls replay={replay} />
        <p className="note">Passa o rato (ou o dedo) no campo para ver a velocidade nesse ponto. Dados simulados de um treino de quarta-feira com 73 minutos.</p>
      </div>
    </section>
  )
}
