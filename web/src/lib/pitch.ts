/** Desenho do campo (105 × 68 m) num canvas. Há 3 m de margem à volta, por isso a grelha é 111 × 74. */
export const FIELD_W = 111
export const FIELD_H = 74

export interface View { scale: number; ox: number; oy: number }

export function fitView(w: number, h: number): View {
  const scale = Math.min(w / FIELD_W, h / FIELD_H)
  return { scale, ox: (w - FIELD_W * scale) / 2, oy: (h - FIELD_H * scale) / 2 }
}

export const toPx = (v: View, x: number, y: number): [number, number] => [v.ox + (x + 3) * v.scale, v.oy + (y + 3) * v.scale]
export const toField = (v: View, px: number, py: number): [number, number] => [(px - v.ox) / v.scale - 3, (py - v.oy) / v.scale - 3]

export function drawPitch(c: CanvasRenderingContext2D, h: number, v: View, grid: boolean) {
  const m = (x: number, y: number) => toPx(v, x, y)
  const s = v.scale
  for (let i = 0; i < 10; i++) {
    c.fillStyle = i % 2 ? '#0d2419' : '#0b1f15'
    const [a] = m(i * 10.5, 0), [b] = m(i * 10.5 + 10.5, 0)
    c.fillRect(a, 0, b - a + 1, h)
  }
  if (grid) {
    c.strokeStyle = 'rgba(30,232,157,.07)'
    c.lineWidth = 1
    for (let y = 0; y <= 68; y += 8.5) {
      const [a, b] = m(0, y), [e] = m(105, y)
      c.beginPath(); c.moveTo(a, b); c.lineTo(e, b); c.stroke()
    }
  }
  c.strokeStyle = 'rgba(234,246,240,.7)'
  c.lineWidth = Math.max(1, s * 0.25)
  const rect = (x: number, y: number, ww: number, hh: number) => { const [a, b] = m(x, y); c.strokeRect(a, b, ww * s, hh * s) }
  rect(0, 0, 105, 68); rect(0, 13.84, 16.5, 40.32); rect(88.5, 13.84, 16.5, 40.32); rect(0, 24.84, 5.5, 18.32); rect(99.5, 24.84, 5.5, 18.32)
  let [a, b] = m(52.5, 0)
  const [, e] = m(52.5, 68)
  c.beginPath(); c.moveTo(a, b); c.lineTo(a, e); c.stroke();
  [a, b] = m(52.5, 34); c.beginPath(); c.arc(a, b, 9.15 * s, 0, 7); c.stroke();
  [a, b] = m(11, 34); c.beginPath(); c.arc(a, b, 9.15 * s, -0.93, 0.93); c.stroke();
  [a, b] = m(94, 34); c.beginPath(); c.arc(a, b, 9.15 * s, Math.PI - 0.93, Math.PI + 0.93); c.stroke()
  for (const [x, y, s0, s1] of [[0, 0, 0, 1.57], [105, 0, 1.57, 3.14], [105, 68, 3.14, 4.71], [0, 68, 4.71, 6.28]]) {
    [a, b] = m(x, y); c.beginPath(); c.arc(a, b, s, s0, s1); c.stroke()
  }
}
