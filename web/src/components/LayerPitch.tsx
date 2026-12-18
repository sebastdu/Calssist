import { useEffect, useMemo, useRef } from 'react'
import type { Session } from '../lib/types'
import { drawPitch, fitView, toPx, type View } from '../lib/pitch'
import { HeatMap } from '../lib/heatmap'
import { ZONE_COLORS, SPRINT_KMH, zone } from '../lib/zones'
import { useSize } from '../hooks/useSize'
import { PitchNote } from './ChalkNote'

export interface Layers { trail: boolean; sprints: boolean; heat: boolean; ghost: boolean }

/** Segundos de rasto desenhados antes do momento escolhido. */
const TAIL = 180

/**
 * Campo do Dia com camadas: rasto (últimos 3 min até ao momento), setas dos sprints (as desses 3 min em destaque), mapa de calor
 * e o "fantasma" (o treino anterior, à mesma altura).
 */
export function LayerPitch({ session, ghost, idx, layers, color, note }: { session: Session; ghost?: Session; idx: number; layers: Layers; color: string; note?: string }) {
  const box = useRef<HTMLDivElement>(null)
  const size = useSize(box)
  const cv = useRef<HTMLCanvasElement>(null)

  const heat = useMemo(() => { const h = new HeatMap(session.samples); h.update(session.samples.length - 1); return h }, [session])
  // cada sprint vira uma seta do início ao fim da corrida acima de 19,8 km/h
  const arrows = useMemo(() => {
    const out: [number, number][] = []
    let start = -1
    for (let i = 0; i < session.smooth.length; i++) {
      const on = session.smooth[i] > SPRINT_KMH
      if (on && start < 0) start = Math.max(0, i - session.hz)
      if (!on && start >= 0) { out.push([start, i]); start = -1 }
    }
    return out
  }, [session])

  useEffect(() => {
    const el = box.current!, c = cv.current!
    const draw = () => {
      const W = el.clientWidth, H = el.clientHeight, d = devicePixelRatio || 1
      if (!W || !H) return
      c.width = W * d; c.height = H * d
      const x = c.getContext('2d')!
      x.setTransform(d, 0, 0, d, 0, 0)
      const v: View = fitView(W, H)
      x.fillStyle = '#0b1f15'; x.fillRect(0, 0, W, H)
      drawPitch(x, H, v, false)
      const S = session.samples, P = (i: number) => toPx(v, S[i].x, S[i].y)
      if (layers.heat) {
        x.imageSmoothingEnabled = true; x.imageSmoothingQuality = 'high'
        x.drawImage(heat.canvas, v.ox, v.oy, heat.canvas.width * v.scale, heat.canvas.height * v.scale)
      }
      x.lineCap = 'round'; x.lineJoin = 'round'
      if (ghost && layers.ghost) {
        const G = ghost.samples, j = Math.min(G.length - 1, idx), a = Math.max(0, j - TAIL * ghost.hz)
        x.setLineDash([5, 5]); x.strokeStyle = 'rgba(201,214,208,.7)'; x.lineWidth = 1.6
        x.beginPath()
        for (let i = a; i <= j; i += 2) { const [px, py] = toPx(v, G[i].x, G[i].y); if (i === a) x.moveTo(px, py); else x.lineTo(px, py) }
        x.stroke(); x.setLineDash([])
        const [gx, gy] = toPx(v, G[j].x, G[j].y)
        x.fillStyle = '#c9d6d0'; x.beginPath(); x.arc(gx, gy, 5, 0, 7); x.fill()
      }
      if (layers.trail) {
        const a = Math.max(1, idx - TAIL * session.hz)
        for (let i = a; i <= idx; i += 2) {
          const [p0, p1] = P(i - 2 < 0 ? 0 : i - 2), [q0, q1] = P(i)
          x.globalAlpha = 0.25 + 0.75 * ((i - a) / Math.max(1, idx - a))
          x.strokeStyle = ZONE_COLORS[zone(session.smooth[i])]; x.lineWidth = 2.5
          x.beginPath(); x.moveTo(p0, p1); x.lineTo(q0, q1); x.stroke()
        }
        x.globalAlpha = 1
      }
      if (layers.sprints) {
        x.strokeStyle = '#ffc83d'; x.fillStyle = '#ffc83d'; x.lineWidth = 2.2
        for (const [a, b] of arrows) {
          const [x0, y0] = P(a), [x1, y1] = P(b), ang = Math.atan2(y1 - y0, x1 - x0)
          if (Math.hypot(x1 - x0, y1 - y0) < 8) continue
          x.globalAlpha = b <= idx && b >= idx - TAIL * session.hz ? 0.95 : 0.12
          x.beginPath(); x.moveTo(x0, y0); x.lineTo(x1, y1); x.stroke()
          x.beginPath(); x.moveTo(x1, y1)
          x.lineTo(x1 - 9 * Math.cos(ang - 0.45), y1 - 9 * Math.sin(ang - 0.45))
          x.lineTo(x1 - 9 * Math.cos(ang + 0.45), y1 - 9 * Math.sin(ang + 0.45)); x.closePath(); x.fill()
        }
        x.globalAlpha = 1
      }
      const [mx, my] = P(idx)
      const g = x.createRadialGradient(mx, my, 0, mx, my, 26)
      g.addColorStop(0, color + '99'); g.addColorStop(1, color + '00')
      x.fillStyle = g; x.beginPath(); x.arc(mx, my, 26, 0, 7); x.fill()
      x.fillStyle = color; x.beginPath(); x.arc(mx, my, 7, 0, 7); x.fill()
      x.strokeStyle = '#06100c'; x.lineWidth = 2; x.stroke()
    }
    draw()
    const ro = new ResizeObserver(draw)
    ro.observe(el)
    return () => ro.disconnect()
  }, [session, ghost, idx, layers, color, heat, arrows])

  return (
    <div className="lpitch" ref={box}>
      <canvas ref={cv} role="img" aria-label="Campo com o rasto, os sprints e o mapa de calor do treino" />
      {note && size.w > 0 && (() => {
        const [px, py] = toPx(fitView(size.w, size.h), session.samples[idx].x, session.samples[idx].y)
        return <PitchNote key={`${idx}-${note}`} x={px} y={py} w={size.w} h={size.h} text={note} color="#eaf6f0" />
      })()}
    </div>
  )
}
