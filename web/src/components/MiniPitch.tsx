import { useEffect, useRef } from 'react'
import type { Session } from '../lib/types'
import { drawPitch, fitView, toPx } from '../lib/pitch'
import { ZONE_COLORS, zone } from '../lib/zones'
import { indexAt } from '../lib/metrics'

/** Mini-campo com as posições entre `from` e `to` (segundos), pintadas pela zona de velocidade. */
export function MiniPitch({ session, from = 0, to = Infinity }: { session: Session; from?: number; to?: number }) {
  const cv = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const c = cv.current!
    const draw = () => {
      const w = c.clientWidth, h = c.clientHeight, d = devicePixelRatio || 1
      c.width = w * d; c.height = h * d
      const x = c.getContext('2d')!
      x.scale(d, d)
      const v = fitView(w, h)
      drawPitch(x, h, v, false)
      x.globalAlpha = 0.16
      const a = indexAt(session, from), b = indexAt(session, to)
      for (let i = a; i < b; i += 2) {
        const [px, py] = toPx(v, session.samples[i].x, session.samples[i].y)
        x.fillStyle = ZONE_COLORS[zone(session.smooth[i])]
        x.beginPath(); x.arc(px, py, Math.max(1.6, v.scale * 1.4), 0, 7); x.fill()
      }
      x.globalAlpha = 1
    }
    const ro = new ResizeObserver(draw)
    ro.observe(c)
    return () => ro.disconnect()
  }, [session, from, to])
  return <canvas ref={cv} className="mini" aria-hidden="true" />
}
