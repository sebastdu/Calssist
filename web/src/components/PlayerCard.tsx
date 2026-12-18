import { useEffect, useRef } from 'react'
import type { Sample } from '../lib/types'
import type { AttrCode, Tier } from '../lib/card'
import { HeatMap } from '../lib/heatmap'
import { CARD_CLIP, CARD_CLIP_INNER, CARD_FRISO, CARD_H, CARD_W } from './cardShape'

interface Props {
  tier: Tier
  overall: number
  position: string
  /** linha pequena por baixo da posição ("5 PELADINHAS" ou "ESCOLHIDA") */
  posNote: string
  name: string
  week: string
  attrs: { code: AttrCode; value: number | null }[]
  heat: Sample[]
}

/**
 * Cartão de jogador com inclinação 3D, reflexo e brilho holográfico que seguem o rato.
 * O movimento é feito com variáveis CSS escritas diretamente no elemento (sem re-render do React).
 */
export function PlayerCard({ tier, overall, position, posNote, name, week, attrs, heat }: Props) {
  const stage = useRef<HTMLDivElement>(null)
  const raf = useRef(0)

  useEffect(() => () => cancelAnimationFrame(raf.current), [])

  const move = (e: React.PointerEvent) => {
    if (e.pointerType === 'touch') return
    const el = stage.current!
    const r = el.getBoundingClientRect()
    const mx = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width))
    const my = Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))
    cancelAnimationFrame(raf.current)
    raf.current = requestAnimationFrame(() => {
      el.classList.add('on')
      el.style.setProperty('--mx', mx.toFixed(3))
      el.style.setProperty('--my', my.toFixed(3))
      el.style.setProperty('--dx', (mx - 0.5).toFixed(3))
      el.style.setProperty('--dy', (my - 0.5).toFixed(3))
    })
  }
  const leave = () => {
    cancelAnimationFrame(raf.current)
    const el = stage.current!
    el.classList.remove('on')
    for (const k of ['--mx', '--my', '--dx', '--dy']) el.style.removeProperty(k)
  }

  const style = {
    '--c': tier.c, '--rgb': tier.rgb, '--bg': tier.bg, '--frame': tier.frame, '--foil': tier.foil,
    '--clip': CARD_CLIP, '--clip-in': CARD_CLIP_INNER,
  } as React.CSSProperties

  return (
    <div className="pc" ref={stage} style={style} onPointerMove={move} onPointerLeave={leave}
      role="img" aria-label={`Cartão de ${name}: média ${overall}, ${position}, nível ${tier.name}. ${attrs.map((a) => `${a.code} ${a.value ?? 'sem dados'}`).join(', ')}.`}>
      <div className="pc-float" aria-hidden="true">
        <div className="pc-tilt">
          <svg className="pc-logo" width="28" height="28" viewBox="36 10 164 164">
            <path d="M 168.91 41.09 A 72 72 0 1 0 168.91 142.91 L 147.70 121.70 A 42 42 0 1 1 147.70 62.30 Z" fill="#eaf6f0" />
            <circle cx="118" cy="92" r="15" fill={tier.c} />
          </svg>
          <div className="pc-frame">
            <div className="pc-in">
              <svg className="pc-bg" width={CARD_W} height={CARD_H} viewBox={`0 0 ${CARD_W} ${CARD_H}`}>
                <defs>
                  <pattern id="pc-st" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
                    <line x1="0" y1="0" x2="0" y2="10" stroke={tier.c} strokeWidth="1" opacity=".06" />
                  </pattern>
                </defs>
                <rect width={CARD_W} height={CARD_H} fill="url(#pc-st)" />
                <path d="M 40 520 A 130 130 0 0 1 300 520" stroke={tier.c} strokeWidth="2" fill="none" opacity=".16" />
                <path d={CARD_FRISO} stroke={tier.c} strokeWidth="1.2" fill="none" opacity=".45" />
              </svg>

              <div className="pc-top">
                <div className="pc-id">
                  <b className="pc-ovr">{overall}</b>
                  <span className="pc-pos">{position}</span>
                  <small>{posNote}</small>
                </div>
                <CardHeat heat={heat} />
              </div>

              <div className="pc-name">{name}</div>

              <div className="pc-attrs">
                {attrs.map((a) => (
                  <div key={a.code}>
                    <b style={a.value != null && a.value >= 85 ? { color: tier.c } : undefined}>{a.value ?? '–'}</b>
                    <span>{a.code}</span>
                  </div>
                ))}
              </div>

              <div className="pc-foot">
                <span>{tier.name.toUpperCase()}</span>
                <small>{week}</small>
              </div>
              <div className="pc-foil" />
              <div className="pc-glare" />
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

/** Mini-campo com o mapa de calor das peladinhas (ataque para a direita). */
function CardHeat({ heat }: { heat: Sample[] }) {
  const cv = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const c = cv.current!
    const W = 196, H = 170, d = devicePixelRatio || 1
    c.width = W * d; c.height = H * d
    const x = c.getContext('2d')!
    x.scale(d, d)
    const L = 8, T = 8, FW = 180, FH = 154, sx = FW / 105, sy = FH / 68
    if (heat.length) {
      const hm = new HeatMap(heat)
      hm.update(heat.length)
      x.imageSmoothingEnabled = true
      x.imageSmoothingQuality = 'high'
      x.drawImage(hm.canvas, L - 3 * sx, T - 3 * sy, 111 * sx, 74 * sy)
    }
    x.strokeStyle = 'rgba(234,246,240,.3)'
    x.lineWidth = 1.2
    x.strokeRect(L, T, FW, FH)
    x.beginPath(); x.moveTo(L + FW / 2, T); x.lineTo(L + FW / 2, T + FH); x.stroke()
    x.beginPath(); x.arc(L + FW / 2, T + FH / 2, 9.15 * sx, 0, 7); x.stroke()
    x.strokeRect(L, T + 13.84 * sy, 16.5 * sx, 40.32 * sy)
    x.strokeRect(L + FW - 16.5 * sx, T + 13.84 * sy, 16.5 * sx, 40.32 * sy)
  }, [heat])
  return <canvas ref={cv} className="pc-heat" title="Mapa de calor das peladinhas (atacas para a direita)" />
}
