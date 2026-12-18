import { Chalk } from '../../components/Chalk'

const d = (s: number) => ({ '--d': `${s}s` }) as React.CSSProperties
const v = (k: string, n: number) => ({ [k]: n }) as React.CSSProperties

export function HowItWorks() {
  return (
    <section className="band alt has-chalk" id="como">
      <Chalk left="satellite" right="upload" />
      <div className="wrap">
        <h2 className="rv">Grava sem rede, envia no fim, analisa logo a seguir.</h2>
        <p className="lead rv" style={d(0.15)}>Durante o treino o Wi-Fi está desligado e tudo fica na memória do tracker. Acabas, carregas no botão 3 segundos e os dados sobem pelo hotspot do telemóvel.</p>
        <div className="steps">
          <div className="step rv" style={d(0)}>
            <svg viewBox="0 0 300 120" aria-hidden="true">
              <rect x="2" y="10" width="296" height="100" rx="6" fill="#0b1f15" stroke="rgba(234,246,240,.25)" />
              <line x1="150" y1="10" x2="150" y2="110" stroke="rgba(234,246,240,.35)" />
              <circle cx="150" cy="60" r="22" fill="none" stroke="rgba(234,246,240,.35)" />
              <mask id="how-mk" maskUnits="userSpaceOnUse" x="0" y="0" width="300" height="120"><rect className="sweep" x="30" y="0" width="245" height="120" fill="#fff" /></mask>
              <g mask="url(#how-mk)">
                <path d="M40 90 C80 30 130 95 170 50 S250 40 262 80" fill="none" stroke="#1EE89D" strokeWidth="3" strokeDasharray="6 5" />
                <circle cx="262" cy="80" r="7" fill="#1EE89D" />
              </g>
            </svg>
            <h3>Grava</h3>
            <p>GPS a 5 Hz e acelerómetro a 100 Hz, guardados em blocos de 10 s. Se a bateria acabar, perdes no máximo 10 segundos.</p>
          </div>
          <div className="step rv" style={d(0.15)}>
            <svg viewBox="0 0 300 120" aria-hidden="true">
              <rect x="40" y="22" width="44" height="76" rx="8" fill="none" stroke="rgba(234,246,240,.5)" strokeWidth="3" />
              <g fill="none" stroke="#1EE89D" strokeWidth="4" strokeLinecap="round">
                <path className="wv" style={v('--w', 1)} d="M130 66 a26 26 0 0 1 40 0" />
                <path className="wv" style={v('--w', 2)} d="M118 54 a42 42 0 0 1 64 0" />
              </g>
              <circle className="wv" style={v('--w', 0)} cx="150" cy="78" r="5" fill="#1EE89D" />
              <path d="M200 60 h60 m-14 -12 l14 12 l-14 12" fill="none" stroke="rgba(234,246,240,.5)" strokeWidth="3" />
            </svg>
            <h3>Sincroniza</h3>
            <p>HTTPS para o servidor, numa só ligação, em blocos de 32 KB que retomam onde ficaram. Um treino de 2 horas sobe em cerca de 20 segundos.</p>
          </div>
          <div className="step rv" style={d(0.3)}>
            <svg viewBox="0 0 300 120" aria-hidden="true">
              <g className="gb" fill="#1EE89D">
                {[[30, 70, 40], [66, 52, 58], [102, 62, 48], [138, 34, 76], [174, 44, 66], [210, 26, 84]].map(([x, y, h], i) => (
                  <rect key={x} style={v('--i', i)} x={x} y={y} width="26" height={h} fill={i === 3 ? '#ff5a4e' : undefined} />
                ))}
              </g>
              <line x1="20" y1="110" x2="280" y2="110" stroke="rgba(234,246,240,.4)" />
            </svg>
            <h3>Analisa</h3>
            <p>O servidor calcula distância, zonas de velocidade, sprints e mapa de calor. Vês o dia, cada sessão e a evolução ao longo das semanas.</p>
          </div>
        </div>
      </div>
    </section>
  )
}
