/**
 * Silhueta do cartão de jogador (340 × 520): topo com bico, arco, bico do meio, arco, bico;
 * lados direitos; base em diagonal até um bico pequeno.
 * Desenhada com curvas de Bézier e convertida em polígonos para o clip-path (contorno e interior).
 */
type P = [number, number]
type Seg = [P, P, P, P]

export const CARD_W = 340
export const CARD_H = 520

const SEGS: Seg[] = [
  [[2, 90], [2, 60], [20, 46], [60, 38]],
  [[60, 38], [85, 33], [100, 30], [112, 20]],
  [[112, 20], [124, 40], [156, 38], [170, 2]],
  [[170, 2], [184, 38], [216, 40], [228, 20]],
  [[228, 20], [240, 30], [255, 33], [280, 38]],
  [[280, 38], [320, 46], [338, 60], [338, 90]],
  [[338, 90], [338, 200], [338, 320], [338, 400]],
  [[338, 400], [338, 428], [326, 444], [300, 456]],
  [[300, 456], [252, 478], [206, 494], [184, 505]],
  [[184, 505], [177, 509], [173, 513], [170, 520]],
  [[170, 520], [167, 513], [163, 509], [156, 505]],
  [[156, 505], [134, 494], [88, 478], [40, 456]],
  [[40, 456], [14, 444], [2, 428], [2, 400]],
  [[2, 400], [2, 320], [2, 200], [2, 90]],
]

function outline(): P[] {
  const out: P[] = [SEGS[0][0]]
  for (const [p0, c1, c2, p1] of SEGS) {
    for (let i = 1; i <= 20; i++) {
      const t = i / 20, u = 1 - t
      const pt: P = [
        u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p1[0],
        u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p1[1],
      ]
      const last = out[out.length - 1]
      if (Math.hypot(pt[0] - last[0], pt[1] - last[1]) > 0.4) out.push(pt)
    }
  }
  const [a, b] = [out[0], out[out.length - 1]]
  if (Math.hypot(a[0] - b[0], a[1] - b[1]) < 0.4) out.pop()
  return out
}

/** Desloca o contorno `d` px para dentro; nos bicos corta o canto (para a linha não fugir). */
function inset(pts: P[], d: number): P[] {
  const n = pts.length
  let area = 0
  for (let i = 0; i < n; i++) { const [x1, y1] = pts[i], [x2, y2] = pts[(i + 1) % n]; area += x1 * y2 - x2 * y1 }
  const s = area > 0 ? 1 : -1
  const lines = pts.map((p, i) => {
    const q = pts[(i + 1) % n], dx = q[0] - p[0], dy = q[1] - p[1], l = Math.hypot(dx, dy)
    const nx = (-dy / l) * s, ny = (dx / l) * s
    return { o: [p[0] + nx * d, p[1] + ny * d] as P, v: [dx, dy] as P, nrm: [nx, ny] as P }
  })
  const out: P[] = []
  for (let i = 0; i < n; i++) {
    const A = lines[(i - 1 + n) % n], B = lines[i], o = pts[i]
    const den = A.v[0] * B.v[1] - A.v[1] * B.v[0]
    if (Math.abs(den) < 1e-9) { out.push(B.o); continue }
    const t = ((B.o[0] - A.o[0]) * B.v[1] - (B.o[1] - A.o[1]) * B.v[0]) / den
    const q: P = [A.o[0] + A.v[0] * t, A.o[1] + A.v[1] * t]
    if (Math.hypot(q[0] - o[0], q[1] - o[1]) > 2 * d) {
      out.push([o[0] + A.nrm[0] * d, o[1] + A.nrm[1] * d], [o[0] + B.nrm[0] * d, o[1] + B.nrm[1] * d])
    } else out.push(q)
  }
  return out
}

const poly = (pts: P[]) => `polygon(${pts.map(([x, y]) => `${x.toFixed(1)}px ${y.toFixed(1)}px`).join(', ')})`

const OUTLINE = outline()

/** clip-path do contorno (moldura) e do interior (2,5 px mais para dentro). */
export const CARD_CLIP = poly(OUTLINE)
export const CARD_CLIP_INNER = poly(inset(OUTLINE, 2.5))

/** Friso fino 9 px para dentro, achatado em cima e em baixo para não seguir os bicos. */
export const CARD_FRISO = 'M' + inset(OUTLINE, 9).map(([x, y]) => `${x.toFixed(1)} ${Math.min(Math.max(y, 60), 498).toFixed(1)}`).join(' L') + ' Z'

/** O contorno como caminho SVG (curvas), para desenhar o brasão pequeno noutros sítios. */
export const CARD_PATH = `M${SEGS[0][0].join(' ')} ` + SEGS.map(([, a, b, c]) => `C${a.join(' ')} ${b.join(' ')} ${c.join(' ')}`).join(' ') + ' Z'
