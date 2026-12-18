/** Traços "à mão" para os desenhos a giz do dashboard. */

/** círculo desenhado à mão: não fecha certinho e passa um pouco do início */
export const handCircle = (cx: number, cy: number, r: number) =>
  `M${cx + r} ${cy - 3} C${cx + r * 1.02} ${cy - r * 1.38} ${cx - r * 1.32} ${cy - r * 1.3} ${cx - r} ${cy + 2} S${cx + r * 0.95} ${cy + r * 1.45} ${cx + r * 1.12} ${cy - r * 0.35}`

/** ponta de seta em (x,y) para quem vem de (fx,fy) */
export const arrowHead = (x: number, y: number, fx: number, fy: number, l = 14) => {
  const a = Math.atan2(y - fy, x - fx)
  const p = (d: number) => `${(x - l * Math.cos(a + d)).toFixed(1)} ${(y - l * Math.sin(a + d)).toFixed(1)}`
  return `M${p(-0.45)} L${x.toFixed(1)} ${y.toFixed(1)} L${p(0.45)}`
}
