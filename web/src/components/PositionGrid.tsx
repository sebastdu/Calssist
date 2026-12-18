import { GRID, POS_NAMES } from '../lib/card'

/** Meio-campo dividido em 3 × 3 (ataque para a direita) com a % de tempo em cada zona. */
export function PositionGrid({ shares, main }: { shares: number[]; main: string }) {
  const max = Math.max(...shares, 1)
  return (
    <div className="pgrid">
      <div className="pgrid-field">
        <svg viewBox="0 0 300 200" aria-hidden="true">
          <g stroke="rgba(234,246,240,.45)" strokeWidth="1.2" fill="none">
            <rect x="6" y="6" width="288" height="188" />
            <rect x="6" y="62" width="34" height="76" />
            <rect x="260" y="62" width="34" height="76" />
          </g>
        </svg>
        <div className="pgrid-cells" role="list" aria-label="Tempo por zona nas peladinhas">
          {GRID.flat().map((code, i) => (
            <div key={code} role="listitem" className={code === main ? 'main' : undefined}
              style={{ background: `rgba(30,232,157,${((shares[i] / max) * 0.55).toFixed(2)})` }}
              aria-label={`${POS_NAMES[code]}: ${Math.round(shares[i])}%`}>
              <b>{Math.round(shares[i])}%</b>
              <span>{code}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="pgrid-axis"><span>← Defesa</span><span>Ataque →</span></div>
    </div>
  )
}
