const dayFmt = new Intl.DateTimeFormat('pt-PT', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })

const asDate = (iso: string) => new Date(`${iso}T00:00:00Z`)
export const longDay = (iso: string) => { const s = dayFmt.format(asDate(iso)); return s[0].toUpperCase() + s.slice(1) }
/** só o dia do mês, para eixos apertados (barras da evolução) */
export const dayNum = (iso: string) => String(asDate(iso).getUTCDate())
