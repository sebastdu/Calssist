import { animOn, useScrollProgress } from '../hooks/motion'

/** y final de cada camada (vista explodida) e y quando estão "fechadas" (empilhadas) */
const OPEN = [20, 86, 152, 214, 276]
const STACKED = [100, 114, 128, 142, 156]

/** Vista explodida do tracker: as camadas separam-se à medida que a secção sobe no ecrã. */
export function HardwareLayers() {
  const [ref, p] = useScrollProgress<SVGSVGElement>(animOn)
  const e = p * p * (3 - 2 * p)
  const at = (i: number) => `translate(40 ${(STACKED[i] + (OPEN[i] - STACKED[i]) * e).toFixed(1)})`
  const label = { opacity: Math.max(0, (e - 0.55) / 0.45) }
  return (
    <svg ref={ref} viewBox="0 0 470 362" aria-label="Camadas do tracker: antena GPS, módulo GPS, XIAO ESP32C3, acelerómetro e giroscópio LSM6DS3, bateria" className="hw-svg">
      <defs>
        <linearGradient id="hw-gp" x1="0" x2="1"><stop offset="0" stopColor="#16382a" /><stop offset="1" stopColor="#0f2a1f" /></linearGradient>
      </defs>
      <g fontFamily="Barlow, sans-serif" fontSize="15" fill="#eaf6f0">
        {/* antena */}
        <g transform={at(0)}>
          <path d="M0 30 L120 0 L240 30 L120 60 Z" fill="#d9d2b8" />
          <path d="M0 30 L120 60 L240 30 L240 38 L120 68 L0 38 Z" fill="#a69f87" />
          <circle cx="120" cy="30" r="8" fill="#c9a24a" />
          <text x="250" y="34" style={label}>Antena GPS</text>
        </g>
        {/* módulo GPS */}
        <g transform={at(1)}>
          <path d="M0 30 L120 0 L240 30 L120 60 Z" fill="url(#hw-gp)" stroke="#1EE89D" strokeOpacity=".5" />
          <path d="M0 30 L120 60 L240 30 L240 36 L120 66 L0 36 Z" fill="#0a1d15" />
          <rect x="95" y="20" width="50" height="18" rx="2" fill="#c8ccd0" opacity=".85" />
          <text x="250" y="34" style={label}>GPS L76K · 5 Hz</text>
        </g>
        {/* microcontrolador */}
        <g transform={at(2)}>
          <path d="M0 30 L120 0 L240 30 L120 60 Z" fill="#1d2b36" stroke="#eaf6f0" strokeOpacity=".3" />
          <path d="M0 30 L120 60 L240 30 L240 36 L120 66 L0 36 Z" fill="#111a21" />
          <rect x="100" y="22" width="40" height="16" rx="2" fill="#2b3a45" />
          <text x="250" y="34" style={label}>XIAO ESP32C3 · Wi-Fi</text>
        </g>
        {/* acelerómetro + giroscópio (placa Grove, mais pequena) */}
        <g transform={at(3)}>
          <path d="M48 30 L120 12 L192 30 L120 48 Z" fill="#1f4f7a" stroke="#eaf6f0" strokeOpacity=".3" />
          <path d="M48 30 L120 48 L192 30 L192 35 L120 53 L48 35 Z" fill="#14324d" />
          <rect x="112" y="25" width="16" height="10" rx="1.5" fill="#0d1820" />
          <circle cx="78" cy="30" r="3" fill="#c9a24a" />
          <circle cx="162" cy="30" r="3" fill="#c9a24a" />
          <text x="250" y="27" style={label}>LSM6DS3 · 100 Hz</text>
          <text x="250" y="45" fontSize="13" fill="#9db7ab" style={label}>acelerómetro + giroscópio</text>
        </g>
        {/* bateria */}
        <g transform={at(4)}>
          <path d="M0 30 L120 0 L240 30 L120 60 Z" fill="#c7ced6" />
          <path d="M0 30 L120 60 L240 30 L240 44 L120 74 L0 44 Z" fill="#8e97a1" />
          <text x="250" y="38" style={label}>LiPo 800 mAh · ~10 h</text>
        </g>
      </g>
    </svg>
  )
}
