/**
 * Giz no dashboard (com moderação): anotações no campo do Dia, o "a carregar" e pequenos destaques.
 * Usa o filtro #chalk (ChalkDefs, posto uma vez no Layout) e a animação .chalk-art do dashboard.css.
 */
import type { CSSProperties } from 'react'
import { arrowHead, handCircle } from '../lib/chalk'

const st = (i: number) => ({ '--i': i }) as CSSProperties

/**
 * Anotação a giz por cima do campo: círculo à volta do ponto, seta curva e um texto curto.
 * (x, y) em píxeis dentro da caixa w × h.
 */
export function PitchNote({ x, y, w, h, text, color }: { x: number; y: number; w: number; h: number; text: string; color: string }) {
  if (!w || !h) return null
  const left = x > w * 0.55, up = y > h * 0.45
  const tw = text.length * 13 + 10
  const lx = Math.min(Math.max(left ? x - 170 : x + 70, 12), w - tw - 12)
  const ly = Math.min(Math.max(up ? y - 92 : y + 108, 36), h - 16)
  // a seta sai do texto e acaba na borda do círculo
  const sx = left ? lx + tw * 0.6 : lx + tw * 0.25, sy = up ? ly + 10 : ly - 30
  const ang = Math.atan2(sy - y, sx - x), ex = x + 30 * Math.cos(ang), ey = y + 30 * Math.sin(ang)
  const cx = (sx + ex) / 2 + (left ? -30 : 30), cy = (sy + ey) / 2 - 24
  return (
    <svg className="chalk-art dchalk pnote" width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden="true" focusable="false" style={{ color }}>
      <g filter="url(#chalk)">
        <path d={handCircle(x, y, 22)} pathLength={1} style={st(0)} />
        <path d={`M${sx.toFixed(1)} ${sy.toFixed(1)} Q${cx.toFixed(1)} ${cy.toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`} pathLength={1} style={st(3)} />
        <path d={arrowHead(ex, ey, cx, cy)} pathLength={1} style={st(9)} />
        <text x={lx} y={ly} className="chalk-txt" fontSize="26" transform={`rotate(-4 ${lx} ${ly})`} style={st(6)}>{text}</text>
      </g>
    </svg>
  )
}

/** "A carregar": o contorno de um campo a desenhar-se a giz, em ciclo. */
export function ChalkLoader({ what = 'a carregar' }: { what?: string }) {
  return (
    <div className="chalk-loader" role="status">
      <svg width="96" height="64" viewBox="0 0 96 64" aria-hidden="true" focusable="false">
        <g filter="url(#chalk)">
          <path d="M4 4 L92 5 L91 60 L5 59 Z" pathLength={1} />
          <path d="M48 5 L48 59" pathLength={1} />
          <path d={handCircle(48, 32, 10)} pathLength={1} />
          <path d="M5 20 L18 20 L18 44 L5 44 M91 20 L78 20 L78 44 L91 44" pathLength={1} />
        </g>
      </svg>
      <span>{what}…</span>
    </div>
  )
}
