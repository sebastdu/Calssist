import { useState } from 'react'
import { useCard } from '../queries'
import { useMe } from '../auth/auth'
import { useProfile } from '../account'
import { ErrorBox, Loading } from '../Status'
import { PlayerCard } from '../../components/PlayerCard'
import { Hexagon } from '../../components/Hexagon'
import { PositionGrid } from '../../components/PositionGrid'
import { CardPath } from '../../components/CardPath'
import { ATTRS, GRID, MIN_PELADINHAS, POS_NAMES, TIERS, deltaClass, deltaText, positionHeadline, rawText, tierFor, weekHeadline, type AttrCode, type Tier } from '../../lib/card'
import { ChalkArt } from '../../components/Chalk'
import './evolution.css'

const shortDay = new Intl.DateTimeFormat('pt-PT', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const sd = (iso: string) => shortDay.format(new Date(`${iso}T00:00:00Z`)).replace('.', '')

export default function EvolutionPage() {
  const q = useCard()
  const me = useMe()
  const profile = useProfile()
  const [sel, setSel] = useState<AttrCode>('RES')
  const [preview, setPreview] = useState<Tier['id'] | null>(null)
  if (q.isPending) return <Loading what="a montar o cartão" />
  if (q.isError) return <ErrorBox error={q.error} />

  const { weeks, position } = q.data
  const chosen = profile.data?.position ?? q.data.chosen
  const level = q.data.level
  if (!weeks.length) return <div className="empty"><ChalkArt name="formation" className="dchalk empty-art" /><p className="lead">Ainda não há treinos. O cartão aparece depois da primeira semana.</p></div>
  const w = weeks[weeks.length - 1], prev = weeks.at(-2)
  const real = tierFor(w.overall, prev?.overall)
  const tier = TIERS.find((t) => t.id === preview) ?? real
  // pré-visualizar outro nível muda os números do cartão para ficarem nesse nível
  const shift = preview ? { base: 62, forma: 70, destaque: 79, pico: 87, chamas: w.overall }[preview] - w.overall : 0

  const usePeladinhas = position.calibrated && position.peladinhas >= MIN_PELADINHAS
  const pos = usePeladinhas ? position.main : chosen
  const hex = ATTRS.map((a) => {
    const v = w.attrs[a.code], p = prev?.attrs[a.code]
    return { code: a.code, name: a.name, value: v, delta: v != null && p != null ? v - p : undefined }
  })
  const s = hex.find((a) => a.code === sel)!
  const info = ATTRS.find((a) => a.code === sel)!
  const top = hex.filter((a) => (a.delta ?? 0) > 0).sort((a, b) => b.delta! - a.delta!)[0]
  const seen = weeks.map((x) => x.attrs[sel]).filter((v): v is number => v != null)
  const best = seen.length ? Math.max(...seen) : null
  const firstVal = seen[0] ?? null
  const first = weeks[0]

  return (
    <div className="evo2">
      <div className="evo2-top">
        <div className="evo2-card">
          <PlayerCard
            tier={tier}
            overall={Math.min(99, w.overall + shift)}
            position={pos}
            posNote={usePeladinhas ? `${position.peladinhas} PELADINHAS` : 'ESCOLHIDA'}
            name={profile.data?.card_name ?? (me.data?.name ?? 'Jogador').split(' ')[0].toUpperCase()}
            week={`SEM ${w.num} · ${w.from.slice(0, 4)}`}
            attrs={ATTRS.map((a) => { const v = w.attrs[a.code]; return { code: a.code, value: v == null ? null : Math.max(30, Math.min(99, v + shift)) } })}
            heat={position.heat}
          />
          <p className="note">Passa o rato por cima do cartão</p>
          <div className="tiers" role="group" aria-label="Ver o cartão noutro nível">
            {TIERS.map((t) => {
              const on = (preview ?? real.id) === t.id
              return (
                <button key={t.id} aria-pressed={on} style={{ '--c': t.c } as React.CSSProperties} onClick={() => setPreview(t.id === real.id ? null : t.id)}>
                  <i />{t.name}
                </button>
              )
            })}
          </div>
          <p className="note tier-rule">{tier.rule}{preview && ' (pré-visualização)'}</p>
        </div>

        <div className="evo2-main">
          <div className="eyebrow">Semana {w.num} · {sd(w.from)} a {sd(w.to)} · {w.sessions} {w.sessions === 1 ? 'treino' : 'treinos'}</div>
          <h1>{weekHeadline(w, prev)}</h1>
          {prev && (
            <p className="lead">
              A média {w.overall > prev.overall ? 'subiu' : w.overall < prev.overall ? 'desceu' : 'ficou'} de {prev.overall} para <b className="g">{w.overall}</b>.
              {top && <> {top.name} foi o que mais cresceu (<b className="g">▲ {top.delta}</b>).</>}
              {real.id !== tierFor(prev.overall).id && <> O cartão passou a <b style={{ color: real.c }}>{real.name}</b>.</>}
            </p>
          )}

          <div className="evo2-hex">
            <Hexagon attrs={hex} selected={sel} onSelect={setSel} />
            <div className="attr-detail" aria-live="polite">
              <div className="eyebrow g">{info.name}</div>
              <div className="attr-val"><b>{s.value ?? '–'}</b><span className={deltaClass(s.delta)}>{deltaText(s.delta)}</span></div>
              <p className="attr-raw">{rawText(sel, w)}</p>
              <p className="note">{info.how}</p>
              {best != null && <p className="note">Melhor: <b className="amb">{best}</b> · No início: {firstVal}</p>}
              <p className="note">Escala {level === 'profissional' ? 'profissional' : 'amador'} (muda-se na Conta). Cada atributo é a média das últimas 4 semanas, com mais peso na mais recente.</p>
              <div className="legend2">
                <span><i className="l-cur" />Esta semana</span>
                {prev && <span><i className="l-prev" />Semana passada</span>}
              </div>
            </div>
          </div>
        </div>
      </div>

      <section className="evo2-sec evo2-pos">
        <div>
          <div className="eyebrow g">A tua posição</div>
          <h2>{usePeladinhas ? positionHeadline(position) : POS_NAMES[chosen]}</h2>
          {usePeladinhas ? (
            <p className="lead">
              Calculada só nas <b>{position.peladinhas} peladinhas</b> do fim dos treinos ({Math.floor(position.minutes / 60)} h{position.minutes % 60 ? ` ${position.minutes % 60} min` : ""} de jogo).
              As posses de bola e os exercícios ficam de fora. Passas <b className="g">{Math.round(position.shares[GRID.flat().indexOf(position.main)])}%</b> do tempo como {POS_NAMES[position.main].toLowerCase()}.
            </p>
          ) : !position.calibrated ? (
            <p className="lead">Por agora o cartão usa a posição escolhida na Conta. A posição calculada nas peladinhas precisa de saber onde fica o campo e para que lado atacas: aparece depois de calibrar o campo{position.peladinhas ? <> (já tens {position.peladinhas} {position.peladinhas === 1 ? 'peladinha marcada' : 'peladinhas marcadas'})</> : null}.</p>
          ) : (
            <p className="lead">Ainda só há {position.peladinhas} {position.peladinhas === 1 ? 'peladinha' : 'peladinhas'}. A partir de {MIN_PELADINHAS} o cartão passa a mostrar a posição calculada.</p>
          )}
          <div className="pos-chosen">
            <span>Escolhida por ti: <b>{chosen}</b></span>
            {usePeladinhas && (position.main === chosen
              ? <span className="g">✓ confirmada pelas peladinhas</span>
              : <span className="amb">Nas peladinhas jogas mais como {position.main}</span>)}
          </div>
        </div>
        {usePeladinhas && <PositionGrid shares={position.shares} main={position.main} />}
      </section>

      <section className="evo2-sec">
        <div className="sec-head">
          <h2>O percurso do cartão</h2>
          <span className="note">{weeks.length} semanas · de <b>{first.overall}</b> para <b className="g">{w.overall}</b></span>
        </div>
        <CardPath weeks={weeks} />
      </section>
    </div>
  )
}
