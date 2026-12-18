import type { Sample } from './types'
import { FIELD_H, FIELD_W } from './pitch'

/**
 * Mapa de calor incremental: grelha de 1 m com kernel gaussiano 7×7.
 * Desenha-se num canvas pequeno (111 × 74) que depois é ampliado com suavização.
 */
const KERNEL = Array.from({ length: 49 }, (_, i) => {
  const x = (i % 7) - 3, y = Math.floor(i / 7) - 3
  return Math.exp(-(x * x + y * y) / (2 * 1.7 * 1.7))
})

/** paleta criada só no browser (o módulo também é importado no pré-render, onde não há document) */
let palette: Uint8ClampedArray | null = null
const getPalette = () => (palette ??= (() => {
  const c = document.createElement('canvas')
  c.width = 256; c.height = 1
  const x = c.getContext('2d')!
  const g = x.createLinearGradient(0, 0, 256, 0)
  ;([[0, 'rgba(30,232,157,0)'], [0.25, 'rgba(30,232,157,.55)'], [0.6, '#ffc83d'], [1, '#ff5a4e']] as const).forEach(([o, k]) => g.addColorStop(o, k))
  x.fillStyle = g; x.fillRect(0, 0, 256, 1)
  return x.getImageData(0, 0, 256, 1).data
})())

export class HeatMap {
  readonly canvas = document.createElement('canvas')
  private grid = new Float32Array(FIELD_W * FIELD_H)
  private max = 1
  private upTo = 0
  private ctx: CanvasRenderingContext2D
  private samples: Sample[]

  constructor(samples: Sample[]) {
    this.samples = samples
    this.canvas.width = FIELD_W
    this.canvas.height = FIELD_H
    this.ctx = this.canvas.getContext('2d')!
  }

  /** Acumula até à amostra i (se recuar, recomeça). */
  update(i: number) {
    if (i === this.upTo) return
    if (i < this.upTo) { this.grid.fill(0); this.max = 1; this.upTo = 0 }
    const g = this.grid
    for (; this.upTo < i; this.upTo++) {
      const p = this.samples[this.upTo]
      const gx = Math.round(p.x + 3), gy = Math.round(p.y + 3)
      for (let dy = -3; dy <= 3; dy++) for (let dx = -3; dx <= 3; dx++) {
        const X = gx + dx, Y = gy + dy
        if (X < 0 || Y < 0 || X >= FIELD_W || Y >= FIELD_H) continue
        const k = Y * FIELD_W + X
        g[k] += KERNEL[(dy + 3) * 7 + dx + 3]
        if (g[k] > this.max) this.max = g[k]
      }
    }
    const PALETTE = getPalette()
    const img = this.ctx.createImageData(FIELD_W, FIELD_H), d = img.data
    for (let k = 0; k < g.length; k++) {
      if (!g[k]) continue
      const a = Math.min(255, Math.round(Math.pow(g[k] / this.max, 0.55) * 255)) * 4
      d[k * 4] = PALETTE[a]; d[k * 4 + 1] = PALETTE[a + 1]; d[k * 4 + 2] = PALETTE[a + 2]; d[k * 4 + 3] = PALETTE[a + 3] * 0.92
    }
    this.ctx.putImageData(img, 0, 0)
  }
}
