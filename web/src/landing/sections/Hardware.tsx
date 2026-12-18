import { HardwareLayers } from '../../components/HardwareLayers'
import { Chalk } from '../../components/Chalk'

const PARTS: { name: string; note?: string }[] = [
  { name: 'Seeed XIAO ESP32C3' },
  { name: 'Módulo GPS L76K para XIAO', note: 'Erro típico de 2–5 m, normal num GPS de banda única (L1).' },
  { name: 'Acelerómetro + giroscópio LSM6DS3 Grove + cabos' },
  { name: 'Bateria LiPo 800 mAh' },
  { name: 'Botão, pinos, breadboard, jumpers' },
]

export function Hardware() {
  return (
    <section className="band has-chalk" id="hardware">
      <Chalk left="layers" right="battery" />
      <div className="wrap">
        <h2 className="rv">Cabe na palma da mão e custa menos que umas chuteiras.</h2>
        <div className="hw">
          <HardwareLayers />
          <table className="parts">
            <thead><tr><th>Peça</th></tr></thead>
            <tbody>
              {PARTS.map((p, i) => (
                <tr key={p.name} className="rv" style={{ '--d': `${i * 0.08}s` } as React.CSSProperties}>
                  <td>{p.name}{p.note && <span className="part-note">{p.note}</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}
