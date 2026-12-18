import type { ReplayController } from '../../lib/replay'
import { Logo } from '../../components/Logo'
import { Chalk } from '../../components/Chalk'

export function Closing({ replay }: { replay: ReplayController }) {
  return (
    <>
      <section className="band alt has-chalk">
        <Chalk left="ball" right="goal" />
        <div className="wrap cta">
          <div className="rv">
            <h2>Acabas o treino, vês o jogo.</h2>
            <p className="lead">Vês cada treino no site ou na app do telemóvel, sem subscrição. Os dados ficam no teu servidor e estão prontos antes de saíres do balneário.</p>
            <div className="plat"><span className="on">Site · disponível</span><span>App Android e iOS · a caminho</span></div>
          </div>
          <button className="play rv" style={{ '--d': '.2s' } as React.CSSProperties}
            onClick={() => { document.getElementById('replay')?.scrollIntoView({ behavior: 'smooth' }); replay.play(0) }}>
            ▶ Ver o replay outra vez
          </button>
        </div>
      </section>
      <footer className="band">
        <div className="wrap">
          <span className="brand"><Logo size={26} />Calssist · Sport Tracking</span>
          <span>Sebas · 2026</span>
        </div>
      </footer>
    </>
  )
}
