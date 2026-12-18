import { useEffect, useRef } from 'react'
import type { ReplayController } from '../lib/replay'
import { drawPitch, fitView, toField, toPx, type View } from '../lib/pitch'
import { HeatMap } from '../lib/heatmap'
import { ZONE_COLORS, ZONE_NAMES, zone } from '../lib/zones'
import { fmt, mmss } from '../lib/format'

/**
 * Campo com o replay. Todo o desenho é imperativo (canvas + refs) e corre fora do ciclo de render do React:
 * o componente subscreve o controlador e redesenha a cada mudança.
 */
export function ReplayPitch({ replay, id }: { replay: ReplayController; id?: string }) {
  const box = useRef<HTMLDivElement>(null)
  const cv = useRef<HTMLCanvasElement>(null)
  const clock = useRef<HTMLSpanElement>(null)
  const spd = useRef<HTMLSpanElement>(null)
  const tip = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = box.current!, canvas = cv.current!
    const S = replay.session.samples, sm = replay.session.smooth, hz = replay.session.hz
    const heat = new HeatMap(S)
    let W = 0, H = 0, dpr = 1
    let view: View = { scale: 1, ox: 0, oy: 0 }
    let base: HTMLCanvasElement | null = null
    let hover: { px: number; py: number; i: number | null } | null = null

    const render = () => {
      if (!base) return
      const { idx, mode } = replay.state
      const c = canvas.getContext('2d')!
      c.setTransform(dpr, 0, 0, dpr, 0, 0)
      c.drawImage(base, 0, 0, W, H)
      const map = (i: number) => toPx(view, S[i].x, S[i].y)
      if (mode === 'heat') {
        heat.update(idx)
        c.imageSmoothingEnabled = true
        c.imageSmoothingQuality = 'high'
        c.drawImage(heat.canvas, view.ox, view.oy, heat.canvas.width * view.scale, heat.canvas.height * view.scale)
      }
      c.lineCap = 'round'
      if (mode === 'spr') {
        c.lineWidth = 3; c.strokeStyle = '#ff5a4e'
        for (let i = 1; i <= idx; i++) {
          if (sm[i] < 20) continue
          const [a, b] = map(i - 1), [e, f] = map(i)
          c.beginPath(); c.moveTo(a, b); c.lineTo(e, f); c.stroke()
        }
      }
      const tail = mode === 'trail' ? Math.min(idx, hz * 240) : Math.min(idx, hz * 25)
      for (let i = Math.max(1, idx - tail + 1); i <= idx; i++) {
        const [a, b] = map(i - 1), [e, f] = map(i)
        c.globalAlpha = 1 - ((idx - i) / tail) * 0.9
        c.strokeStyle = ZONE_COLORS[zone(sm[i])]
        c.lineWidth = mode === 'trail' ? 2.5 : 3.5
        c.beginPath(); c.moveTo(a, b); c.lineTo(e, f); c.stroke()
      }
      c.globalAlpha = 1
      const [px, py] = map(idx)
      const g = c.createRadialGradient(px, py, 0, px, py, 22)
      g.addColorStop(0, 'rgba(30,232,157,.6)'); g.addColorStop(1, 'rgba(30,232,157,0)')
      c.fillStyle = g; c.beginPath(); c.arc(px, py, 22, 0, 7); c.fill()
      c.fillStyle = '#eaf6f0'; c.beginPath(); c.arc(px, py, 6, 0, 7); c.fill()
      c.strokeStyle = '#1EE89D'; c.lineWidth = 2.5; c.stroke()
      if (hover) {
        c.strokeStyle = 'rgba(30,232,157,.5)'; c.lineWidth = 1; c.setLineDash([4, 4])
        c.beginPath(); c.moveTo(hover.px, 0); c.lineTo(hover.px, H); c.moveTo(0, hover.py); c.lineTo(W, hover.py); c.stroke()
        c.setLineDash([])
        if (hover.i != null) {
          const [qx, qy] = map(hover.i)
          c.strokeStyle = '#ffc83d'; c.lineWidth = 2; c.beginPath(); c.arc(qx, qy, 9, 0, 7); c.stroke()
        }
      }
      const z = zone(sm[idx])
      if (clock.current) clock.current.textContent = mmss(S[idx].t)
      if (spd.current) { spd.current.textContent = `${fmt(sm[idx])} km/h · ${ZONE_NAMES[z]}`; spd.current.style.borderLeftColor = ZONE_COLORS[z] }
    }

    const resize = () => {
      dpr = devicePixelRatio || 1
      W = el.clientWidth; H = el.clientHeight
      if (!W || !H) { base = null; return }
      canvas.width = W * dpr; canvas.height = H * dpr
      view = fitView(W, H)
      base = document.createElement('canvas')
      base.width = W * dpr; base.height = H * dpr
      const b = base.getContext('2d')!
      b.scale(dpr, dpr)
      b.fillStyle = '#0b1f15'; b.fillRect(0, 0, W, H)
      drawPitch(b, H, view, true)
      b.fillStyle = 'rgba(234,246,240,.45)'; b.font = '600 13px Barlow, sans-serif'
      b.fillText('105 × 68 m', view.ox + 3 * view.scale, view.oy + 2.2 * view.scale)
      render()
    }

    const onMove = (e: PointerEvent) => {
      const r = canvas.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top
      const [fx, fy] = toField(view, px, py)
      let best: number | null = null, bd = 9
      for (let i = 0; i <= replay.state.idx; i += 2) {
        const d = (S[i].x - fx) ** 2 + (S[i].y - fy) ** 2
        if (d < bd) { bd = d; best = i }
      }
      hover = { px, py, i: best }
      const t = tip.current!
      if (best != null) {
        t.hidden = false
        t.style.left = `${Math.min(px, W - 170)}px`
        t.style.top = `${py}px`
        t.textContent = `min ${mmss(S[best].t)} · ${fmt(sm[best])} km/h · ${ZONE_NAMES[zone(sm[best])]}`
      } else t.hidden = true
      if (!replay.state.playing) render()
    }
    const onLeave = () => { hover = null; tip.current!.hidden = true; if (!replay.state.playing) render() }

    const ro = new ResizeObserver(resize)
    ro.observe(el)
    const unsub = replay.subscribe(render)
    canvas.addEventListener('pointermove', onMove)
    canvas.addEventListener('pointerleave', onLeave)
    return () => { ro.disconnect(); unsub(); canvas.removeEventListener('pointermove', onMove); canvas.removeEventListener('pointerleave', onLeave) }
  }, [replay])

  return (
    <div className="pitch" ref={box} id={id}>
      <canvas ref={cv} aria-label="Campo com o replay do treino" />
      <div className="live">
        <span className="tag">REPLAY</span>
        <span className="clock" ref={clock}>00:00</span>
        <span className="spd" ref={spd}>0,0 km/h · parado</span>
      </div>
      <div className="tip" ref={tip} hidden />
    </div>
  )
}
