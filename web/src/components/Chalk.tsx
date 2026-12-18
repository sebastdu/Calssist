/**
 * Desenhos a giz nas margens vazias dos ecrãs largos, como riscos num quadro tático.
 * - ficam FORA da coluna de conteúdo (à esquerda e à direita dos 1240 px), nunca por trás do texto
 * - só aparecem quando há margem suficiente (ver .chalk-side no landing.css)
 * - textura de giz com um filtro SVG (ChalkDefs, uma vez por página)
 * - desenham-se traço a traço quando entram no ecrã (.in, posta pelo useRevealAll)
 */

/** Filtro partilhado: traço irregular e "falhado", como giz num quadro. */
export function ChalkDefs() {
  return (
    <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
      <defs>
        <filter id="chalk" x="-3%" y="-3%" width="106%" height="106%">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="4" result="grain" />
          <feDisplacementMap in="SourceGraphic" in2="grain" scale="3" xChannelSelector="R" yChannelSelector="G" result="rough" />
          <feTurbulence type="fractalNoise" baseFrequency="1.4" numOctaves="1" seed="9" result="dust" />
          <feColorMatrix in="dust" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 -2.2 1.7" result="holes" />
          <feComposite in="rough" in2="holes" operator="in" />
        </filter>
      </defs>
    </svg>
  )
}

export type Vignette =
  | 'formation' | 'runs' | 'satellite' | 'upload' | 'play1' | 'play2'
  | 'stopwatch' | 'graph' | 'layers' | 'battery' | 'ball' | 'goal'

// ---- primitivas "à mão" (pathLength=1 permite desenhar qualquer traço com stroke-dashoffset 1 → 0) ----
let k = 0
const P = (d: string, cls?: string) => (
  <path key={k++} d={d} pathLength={1} className={cls} style={{ '--i': k } as React.CSSProperties} />
)
/** círculo desenhado à mão: não fecha certinho e passa um pouco do início */
const O = (cx: number, cy: number, r: number) =>
  P(`M${cx + r} ${cy - 3} C${cx + r * 1.02} ${cy - r * 1.38} ${cx - r * 1.32} ${cy - r * 1.3} ${cx - r} ${cy + 2} S${cx + r * 0.95} ${cy + r * 1.45} ${cx + r * 1.12} ${cy - r * 0.35}`)
const X = (cx: number, cy: number, s = 13) => (
  <g key={k++}>
    {P(`M${cx - s} ${cy - s} L${cx + s + 2} ${cy + s - 1}`)}
    {P(`M${cx + s} ${cy - s + 2} L${cx - s - 1} ${cy + s}`)}
  </g>
)
/** ponta de seta em (x,y) virada para o ângulo `ang` (graus) */
const head = (x: number, y: number, ang: number, l = 20) => {
  const a = (ang * Math.PI) / 180
  const p = (d: number) => `${(x - l * Math.cos(a + d)).toFixed(1)} ${(y - l * Math.sin(a + d)).toFixed(1)}`
  return P(`M${p(-0.42)} L${x} ${y} L${p(0.42)}`)
}
/** texto "escrito a giz" (aparece em vez de se desenhar) */
const T = (x: number, y: number, s: string, size = 40, rot = -4) => (
  <text key={k++} x={x} y={y} className="chalk-txt" fontSize={size} transform={`rotate(${rot} ${x} ${y})`}>{s}</text>
)

function vignette(v: Vignette): React.ReactNode {
  k = 0
  switch (v) {
    // meio-campo vertical com um 4-3-3
    case 'formation':
      return (
        <>
          {P('M40 40 L360 40 L360 560 L40 560 Z')}
          {P('M120 560 L120 470 L280 470 L280 560')}
          {P('M165 560 L165 530 L235 530 L235 560')}
          {P('M160 470 A55 55 0 0 1 240 470')}
          {P('M120 40 A80 80 0 0 0 280 40')}
          {O(200, 505, 16)}
          {[90, 160, 240, 310].map((x) => O(x, 410, 16))}
          {[120, 200, 280].map((x) => O(x, 290, 16))}
          {[100, 200, 300].map((x) => O(x, 170, 16))}
          {P('M100 150 C90 110 110 80 130 64')}
          {head(130, 64, -40)}
          {P('M300 150 C310 110 290 80 270 64')}
          {head(270, 64, -140)}
          {T(60, 610, '1-4-3-3', 44)}
        </>
      )
    // desmarcações e drible
    case 'runs':
      return (
        <>
          {O(90, 470, 20)}
          {P('M104 452 L130 420 L110 390 L140 356 L120 326 L152 290')}
          {head(152, 290, -50)}
          {X(220, 380)}
          {X(300, 250)}
          {O(300, 130, 20)}
          {P('M170 280 L282 146', 'dash')}
          {P('M320 150 C380 200 370 300 310 350')}
          {head(310, 350, 135)}
          {X(110, 200)}
          {T(120, 560, 'pressão alta', 34, -6)}
        </>
      )
    // satélite e sinal a chegar ao tracker
    case 'satellite':
      return (
        <>
          {P('M170 120 L250 120 L250 170 L170 170 Z')}
          {P('M170 145 L90 145 M90 115 L90 175 L40 175 L40 115 Z')}
          {P('M250 145 L330 145 M330 115 L330 175 L380 175 L380 115 Z')}
          {P('M210 170 L210 200')}
          {P('M170 300 a40 40 0 0 1 80 0', 'dash')}
          {P('M140 360 a70 70 0 0 1 140 0', 'dash')}
          {P('M110 420 a100 100 0 0 1 200 0', 'dash')}
          {P('M180 470 L240 470 L240 540 L180 540 Z')}
          {T(130, 600, 'GPS · 5 Hz', 38)}
        </>
      )
    // telemóvel → nuvem
    case 'upload':
      return (
        <>
          {P('M80 380 L160 380 L160 540 L80 540 Z')}
          {P('M110 520 L130 520')}
          {P('M120 360 C120 260 200 230 250 220', 'dash')}
          {head(250, 220, -10)}
          {P('M240 200 C230 150 290 130 310 165 C330 130 390 150 370 200 C400 210 390 250 360 250 L260 250 C220 250 220 200 240 200')}
          {P('M300 230 L300 180 M285 195 L300 180 L315 195')}
          {T(60, 120, '32 KB', 40, -8)}
          {T(220, 330, 'retoma', 32, -4)}
        </>
      )
    // jogada de ataque pela ala
    case 'play1':
      return (
        <>
          {P('M40 60 L360 60')}
          {P('M120 60 L120 150 L280 150 L280 60')}
          {O(320, 520, 18)}
          {O(200, 400, 18)}
          {O(320, 300, 18)}
          {O(170, 230, 18)}
          {X(250, 360)}
          {X(110, 300)}
          {X(240, 200)}
          {P('M308 504 L214 416', 'dash')}
          {P('M214 386 L306 314', 'dash')}
          {P('M330 282 C340 220 300 170 250 160')}
          {head(250, 160, 190)}
          {P('M302 300 L188 238', 'dash')}
          {P('M170 210 L190 90')}
          {head(190, 90, -80)}
        </>
      )
    // triângulo de passes no meio-campo
    case 'play2':
      return (
        <>
          {O(120, 420, 18)}
          {O(280, 380, 18)}
          {O(200, 230, 18)}
          {X(200, 360)}
          {X(150, 290)}
          {X(300, 250)}
          {P('M138 414 L262 384', 'dash')}
          {P('M270 362 L212 248', 'dash')}
          {P('M188 246 L130 402', 'dash')}
          {P('M200 210 C210 160 250 120 300 100')}
          {head(300, 100, -25)}
          {T(70, 560, 'tiki-taka', 40, -5)}
        </>
      )
    // cronómetro
    case 'stopwatch':
      return (
        <>
          {O(200, 320, 130)}
          {P('M180 170 L220 170 M200 170 L200 190')}
          {P('M300 220 L320 200')}
          {P('M200 320 L200 230')}
          {P('M200 320 L270 360')}
          {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map((i) => {
            const a = (i * Math.PI) / 6
            return P(`M${(200 + 112 * Math.sin(a)).toFixed(1)} ${(320 - 112 * Math.cos(a)).toFixed(1)} L${(200 + 124 * Math.sin(a)).toFixed(1)} ${(320 - 124 * Math.cos(a)).toFixed(1)}`)
          })}
          {T(120, 540, '73 min', 46)}
        </>
      )
    // gráfico a subir
    case 'graph':
      return (
        <>
          {P('M60 80 L58 500 L360 504')}
          {head(60, 80, -90)}
          {head(360, 504, 0)}
          {P('M80 460 L120 440 L150 452 L190 400 L220 410 L260 350 L290 362 L330 280')}
          {head(345, 262, -50)}
          {O(330, 280, 18)}
          {T(80, 580, '+1,4 km/h', 40, -6)}
        </>
      )
    // camadas do tracker (vista explodida, de lado)
    case 'layers':
      return (
        <>
          {P('M80 120 L200 90 L320 120 L200 150 Z')}
          {P('M80 220 L200 190 L320 220 L200 250 Z')}
          {P('M80 320 L200 290 L320 320 L200 350 Z')}
          {P('M80 420 L200 390 L320 420 L200 450 Z')}
          {P('M200 150 L200 190 M200 250 L200 290 M200 350 L200 390', 'dash')}
          {T(110, 540, '5 camadas', 40, -4)}
        </>
      )
    // bateria
    case 'battery':
      return (
        <>
          {P('M110 160 L290 160 L290 470 L110 470 Z')}
          {P('M170 160 L170 135 L230 135 L230 160')}
          {P('M135 430 L265 430 M135 390 L265 390 M135 350 L265 350 M135 310 L265 310')}
          {P('M215 200 L180 280 L220 280 L185 360')}
          {T(140, 560, '~10 h', 48, -5)}
        </>
      )
    // bola com linhas de movimento
    case 'ball':
      return (
        <>
          {O(240, 300, 70)}
          {P('M240 262 L270 285 L258 322 L222 322 L210 285 Z')}
          {P('M40 260 L140 266 M60 300 L150 302 M40 340 L140 336')}
          {T(80, 480, 'golo!', 52, -8)}
        </>
      )
    // baliza
    case 'goal':
      return (
        <>
          {P('M40 420 L380 422')}
          {P('M80 420 L80 200 L340 196 L340 420')}
          {P('M120 200 L120 416 M160 199 L160 416 M200 198 L200 416 M240 198 L240 416 M280 197 L280 416 M320 196 L320 416', 'net')}
          {P('M82 240 L338 238 M82 280 L338 278 M82 320 L338 318 M82 360 L338 358 M82 400 L338 398', 'net')}
          {P('M60 120 C140 60 230 110 250 250', 'dash')}
          {O(256, 276, 20)}
        </>
      )
  }
}

/** Um desenho em cada margem da secção. */
export function Chalk({ left, right }: { left?: Vignette; right?: Vignette }) {
  return (
    <>
      {left && (
        <svg className="chalk chalk-side chalk-l" viewBox="0 0 400 640" aria-hidden="true" focusable="false">
          <g filter="url(#chalk)">{vignette(left)}</g>
        </svg>
      )}
      {right && (
        <svg className="chalk chalk-side chalk-r" viewBox="0 0 400 640" aria-hidden="true" focusable="false">
          <g filter="url(#chalk)">{vignette(right)}</g>
        </svg>
      )}
    </>
  )
}

/** Um desenho solto (para usar fora das secções da landing, ex.: página de login). Desenha-se ao aparecer. */
export function ChalkArt({ name, className = '' }: { name: Vignette; className?: string }) {
  return (
    <svg className={`chalk-art ${className}`} viewBox="0 0 400 640" aria-hidden="true" focusable="false">
      <g filter="url(#chalk)">{vignette(name)}</g>
    </svg>
  )
}
