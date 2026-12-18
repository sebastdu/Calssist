import { useEffect, useRef, useState } from 'react'
import { FormError } from '../auth/AuthShell'
import { ErrorBox, Loading } from '../Status'
import { ChalkArt } from '../../components/Chalk'
import { type PairingCode, type TrackerInfo, usePairingCode, useRenameTracker, useRevokeTracker, useTrackers } from '../trackers'
import './tracker.css'
import { copyText } from '../../lib/clipboard'

const dt = new Intl.DateTimeFormat('pt-PT', { day: 'numeric', month: 'short', year: 'numeric' })
const ONLINE_MS = 5 * 60_000

/** "agora", "há 5 min", "há 3 h", "há 2 dias" */
function ago(iso: string, now: number) {
  const m = Math.round((now - new Date(iso).getTime()) / 60000)
  if (m < 2) return 'agora'
  if (m < 60) return `há ${m} min`
  const h = Math.round(m / 60)
  if (h < 24) return `há ${h} h`
  const d = Math.round(h / 24)
  return `há ${d} ${d === 1 ? 'dia' : 'dias'}`
}

/** Relógio que avança de `ms` em `ms` (para contagens decrescentes e "há X min"). */
function useNow(ms = 1000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms)
    return () => clearInterval(t)
  }, [ms])
  return now
}

const TrackerIcon = ({ on }: { on: boolean }) => (
  <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke={on ? '#1EE89D' : '#9db7ab'} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="5" y="4" width="14" height="16" rx="4" />
    <path d="M9 4V2.5M15 4V2.5" />
    <circle cx="12" cy="12" r="2" fill={on ? '#1EE89D' : 'none'} />
  </svg>
)

export function TrackerSection() {
  // pairing: código à espera. Enquanto não aparece um tracker novo na lista, pede-a de 3 em 3 s.
  const [pairing, setPairing] = useState<{ pc: PairingCode; known: Set<string> } | null>(null)
  const [showRevoked, setShowRevoked] = useState(false)
  const [watching, setWatching] = useState(false)
  const q = useTrackers(watching)
  const gen = usePairingCode()
  // um tracker que não existia quando o código foi gerado = acabou de ser emparelhado
  const paired = pairing ? q.data?.find((t) => !t.revoked && !pairing.known.has(t.id)) ?? null : null
  if (paired && watching) setWatching(false)

  const start = () => {
    const known = new Set((q.data ?? []).map((t) => t.id))
    gen.mutate(undefined, { onSuccess: (pc) => { setPairing({ pc, known }); setWatching(true) } })
  }
  const stop = () => { setPairing(null); setWatching(false) }

  const active = q.data?.filter((t) => !t.revoked) ?? []
  const revoked = q.data?.filter((t) => t.revoked) ?? []

  return (
    <section className="acc-sec" id="tracker">
      <div className="eyebrow g">Tracker</div>
      <div className="trk-headline">
        <h2>{pairing && !paired ? 'Emparelhar um tracker' : active.length === 0 ? 'Ainda não há tracker emparelhado' : active.length === 1 ? 'O teu tracker' : `${active.length} trackers`}</h2>
        {(!pairing || paired) && active.length > 0 && <button className="ghost-btn" onClick={start} disabled={gen.isPending}>+ Emparelhar outro</button>}
      </div>

      {q.isPending ? <Loading what="a carregar os trackers" /> : q.isError ? <ErrorBox error={q.error} /> : (
        <>
          {paired && (
            <div className="trk-ok" role="status">
              <span className="st-ic ok"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5" /></svg></span>
              <div><b>{paired.name} emparelhado</b><span className="note">{paired.id}{paired.hw ? ` · ${paired.hw}` : ''}. Já pode enviar treinos.</span></div>
              <button className="ghost-btn" onClick={stop}>Fechar</button>
            </div>
          )}

          {pairing && !paired ? (
            <PairingPanel pc={pairing.pc} onCancel={stop} onAgain={start} busy={gen.isPending} />
          ) : !paired && active.length === 0 && (
            <div className="trk">
              <ChalkArt name="battery" className="dchalk trk-art" />
              <div>
                <h3>Liga o tracker à tua conta</h3>
                <p className="note">Geras aqui um código de 6 dígitos e escreve-lo no tracker. A partir daí ele envia os treinos sozinho, com cada envio assinado. Se o perderes, revogas aqui e ele deixa de poder enviar.</p>
              </div>
              <button className="play" onClick={start} disabled={gen.isPending}>Emparelhar tracker</button>
            </div>
          )}
          <FormError error={gen.error} />

          {active.length > 0 && <ul className="trk-list">{active.map((t) => <TrackerRow key={t.id} t={t} />)}</ul>}

          {revoked.length > 0 && (
            <>
              <button className="link-btn" aria-expanded={showRevoked} onClick={() => setShowRevoked(!showRevoked)}>
                {showRevoked ? 'Esconder' : 'Mostrar'} revogados ({revoked.length})
              </button>
              {showRevoked && <ul className="trk-list off">{revoked.map((t) => <TrackerRow key={t.id} t={t} />)}</ul>}
            </>
          )}
        </>
      )}
    </section>
  )
}

function PairingPanel({ pc, onCancel, onAgain, busy }: { pc: PairingCode; onCancel: () => void; onAgain: () => void; busy: boolean }) {
  const now = useNow()
  const left = Math.max(0, Math.round((new Date(pc.expires_at).getTime() - now) / 1000))
  const expired = left === 0
  const [copied, setCopied] = useState(false)
  return (
    <div className={`trk-pair${expired ? ' expired' : ''}`}>
      <div className="trk-code" aria-label={`Código ${pc.code.split('').join(' ')}`}>
        {pc.code.split('').map((d, i) => <span key={i} className={i === 3 ? 'gap' : undefined}>{d}</span>)}
      </div>
      <div className="trk-pair-txt">
        {expired ? (
          <>
            <b>O código expirou</b>
            <p className="note">Por segurança, cada código só dura uns minutos. Gera outro.</p>
            <div className="trk-pair-btns">
              <button className="play" onClick={onAgain} disabled={busy}>Gerar outro código</button>
              <button className="ghost-btn" onClick={onCancel}>Cancelar</button>
            </div>
          </>
        ) : (
          <>
            <b className="trk-wait"><i aria-hidden="true" />À espera do tracker… <span className="note">expira em {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</span></b>
            <ol>
              <li>Liga o tracker à rede (hotspot ou casa).</li>
              <li>Escreve este código no tracker: no portal de configuração ou, por agora, no Serial.</li>
              <li>Esta página atualiza sozinha quando ele se ligar.</li>
            </ol>
            {import.meta.env.DEV && (
              <p className="note trk-dev">Sem hardware: <code>python tools/fake_tracker.py --api http://127.0.0.1:9002 pair {pc.code}</code></p>
            )}
            <div className="trk-pair-btns">
              <button className="ghost-btn" onClick={() => { void copyText(pc.code).then((ok) => setCopied(ok)) }}>{copied ? 'Copiado' : 'Copiar código'}</button>
              <button className="ghost-btn" onClick={onCancel}>Cancelar</button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

function TrackerRow({ t }: { t: TrackerInfo }) {
  const now = useNow(30_000)
  const rename = useRenameTracker()
  const revoke = useRevokeTracker()
  const [editing, setEditing] = useState(false)
  const [name, setName] = useState(t.name)
  const [confirming, setConfirming] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => { if (editing) input.current?.select() }, [editing])

  const online = !t.revoked && t.last_seen_at !== null && now - new Date(t.last_seen_at).getTime() < ONLINE_MS
  const save = () => {
    const n = name.trim()
    if (!n || n === t.name) { setEditing(false); setName(t.name); return }
    rename.mutate({ id: t.id, name: n }, { onSuccess: () => setEditing(false) })
  }

  return (
    <li>
      <TrackerIcon on={online} />
      <div className="trk-main">
        {editing ? (
          <form className="trk-rename" onSubmit={(e) => { e.preventDefault(); save() }}>
            <input ref={input} value={name} maxLength={40} aria-label="Nome do tracker" onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Escape') { setEditing(false); setName(t.name) } }} />
            <button className="play" type="submit" disabled={rename.isPending}>Guardar</button>
          </form>
        ) : (
          <b>{t.name}{t.revoked && <span className="trk-tag">revogado</span>}</b>
        )}
        <span className="note">
          <code>{t.id}</code>{t.hw ? ` · ${t.hw}` : ''}{t.fw ? ` · fw ${t.fw}` : ''} · emparelhado a {dt.format(new Date(t.paired_at))}
        </span>
        {!t.revoked && (
          <span className={`trk-seen${online ? ' on' : ''}`}>
            <i aria-hidden="true" />{online ? 'Ligado agora' : t.last_seen_at ? `Último contacto ${ago(t.last_seen_at, now)}` : 'Ainda não comunicou'}
          </span>
        )}
        <FormError error={rename.error ?? revoke.error} />
        {confirming && (
          <div className="trk-confirm" role="alert">
            <p>Revogar <b>{t.name}</b>? Deixa de conseguir enviar dados. Os treinos já enviados ficam. Para voltar a usá-lo, emparelha-o outra vez.</p>
            <button className="danger-btn solid" onClick={() => revoke.mutate(t.id)} disabled={revoke.isPending}>Sim, revogar</button>
            <button className="ghost-btn" onClick={() => setConfirming(false)}>Cancelar</button>
          </div>
        )}
      </div>
      {!t.revoked && !editing && !confirming && (
        <div className="trk-actions">
          <button className="ghost-btn" onClick={() => setEditing(true)}>Mudar nome</button>
          <button className="danger-btn" onClick={() => setConfirming(true)}>Revogar</button>
        </div>
      )}
    </li>
  )
}
