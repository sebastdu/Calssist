export const fmt = (n: number, d = 1) => n.toFixed(d).replace('.', ',')

export const mmss = (s: number) => {
  const m = Math.floor(s / 60)
  const x = Math.floor(s % 60)
  return `${String(m).padStart(2, '0')}:${String(x).padStart(2, '0')}`
}

export const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))
