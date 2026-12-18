import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useLocation, useNavigate } from 'react-router'
import { api } from '../http'
import { type InviteInfo, type Me, type SessionInfo, useLogout, useMe } from '../auth/auth'
import { FormError } from '../auth/AuthShell'
import { ErrorBox, Loading } from '../Status'
import { useCard, useTrainings } from '../queries'
import { type Foot, type Level, type Profile, downloadExport, hrMax, kcal, useDeleteAccount, useProfile, useSaveProfile, useSecurity } from '../account'
import { GRID, MIN_PELADINHAS, POS_NAMES, tierFor } from '../../lib/card'
import { CARD_PATH } from '../../components/cardShape'
import { TrackerSection } from './TrackerSection'
import './account.css'
import { copyText } from '../../lib/clipboard'

const dt = new Intl.DateTimeFormat('pt-PT', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const when = (iso: string) => dt.format(new Date(iso))
const monthYear = new Intl.DateTimeFormat('pt-PT', { month: 'long', year: 'numeric' })

/** "agora", "há 5 min", "há 3 h", "há 2 dias" */
function ago(iso: string, now = Date.now()) {
  const m = Math.round((now - new Date(iso).getTime()) / 60000)
  if (m < 2) return 'agora'
  if (m < 60) return `há ${m} min`
  const h = Math.round(m / 60)
  if (h < 24) return `há ${h} h`
  const d = Math.round(h / 24)
  return `há ${d} ${d === 1 ? 'dia' : 'dias'}`
}

const daysSince = (iso: string) => Math.floor((Date.now() - new Date(iso).getTime()) / 86400000)

/** "Chrome · Windows" a partir do user-agent (aproximado, só para reconhecer as sessões). */
function device(ua: string | null) {
  if (!ua) return { label: 'Desconhecido', phone: false }
  const b = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'Browser'
  const o = /Android/.test(ua) ? 'Android' : /iPhone|iPad/.test(ua) ? 'iOS' : /Windows/.test(ua) ? 'Windows' : /Mac OS X/.test(ua) ? 'macOS' : /Linux/.test(ua) ? 'Linux' : ''
  return { label: o ? `${b} · ${o}` : b, phone: /Android|iPhone|iPad|Mobile/.test(ua) }
}

export default function AccountPage() {
  const me = useMe()
  const { hash } = useLocation()
  // /conta#convites (vindo do menu da conta): desce até à secção quando já existe
  useEffect(() => {
    if (!hash || !me.data) return
    const t = setTimeout(() => document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 150)
    return () => clearTimeout(t)
  }, [hash, me.data])
  if (me.isPending) return <Loading />
  if (!me.data) return null
  return (
    <div className="acc">
      <Identity me={me.data} />
      <PlayerProfile />
      <Security />
      <TrackerSection />
      {me.data.is_admin && <Invites />}
      <DataZone />
    </div>
  )
}

// ---------- identidade ----------

function Identity({ me }: { me: Me }) {
  const logout = useLogout()
  const nav = useNavigate()
  const card = useCard()
  const trainings = useTrainings()
  const profile = useProfile()
  const weeks = card.data?.weeks ?? []
  const w = weeks.at(-1)
  const tier = w ? tierFor(w.overall, weeks.at(-2)?.overall) : null
  const pos = card.data && card.data.position.calibrated && card.data.position.peladinhas >= MIN_PELADINHAS ? card.data.position.main : profile.data?.position ?? card.data?.chosen
  return (
    <section className="acc-id">
      <svg className="acc-shield" width="78" height="120" viewBox="0 0 340 520" role="img" aria-label={w && tier ? `Cartão ${tier.name}, média ${w.overall}` : 'Cartão'}>
        <path d={CARD_PATH} fill={tier?.c ?? '#1EE89D'} />
        <path d={CARD_PATH} fill={tier?.bg ?? '#0c1b15'} transform="translate(17 26) scale(.9)" />
        <text x="170" y="290" textAnchor="middle" fill={tier?.c ?? '#1EE89D'} className="acc-shield-n">{w?.overall ?? '–'}</text>
        <text x="170" y="400" textAnchor="middle" fill="#eaf6f0" className="acc-shield-p">{pos ?? ''}</text>
      </svg>
      <div className="acc-id-txt">
        <h1>{me.name}</h1>
        <p className="note">{me.email}{profile.data && <> · membro desde {monthYear.format(new Date(profile.data.member_since))}</>}</p>
        <p className="acc-id-sum">
          {trainings.data && <><b>{trainings.data.length} treinos</b><span className="dot">·</span></>}
          {w && tier && <>cartão <b style={{ color: tier.c }}>{tier.name} {w.overall}</b></>}
          {me.is_admin && <><span className="dot">·</span><span className="g">administrador</span></>}
        </p>
      </div>
      <button className="ghost-btn" onClick={() => logout.mutate(undefined, { onSettled: () => nav('/login', { replace: true }) })}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="m16 17 5-5-5-5" /><path d="M21 12H9" /></svg>
        Sair
      </button>
    </section>
  )
}

// ---------- perfil de jogador ----------

function PlayerProfile() {
  const q = useProfile()
  if (q.isPending) return <section className="acc-sec"><Loading what="a carregar o perfil" /></section>
  if (q.isError) return <section className="acc-sec"><ErrorBox error={q.error} /></section>
  return <ProfileForm key={q.data.member_since} p={q.data} />
}

const num = (s: string) => (s.trim() === '' ? null : Number(s.replace(',', '.')))

function ProfileForm({ p }: { p: Profile }) {
  const save = useSaveProfile()
  const trainings = useTrainings()
  const card = useCard()
  const [name, setName] = useState(p.card_name ?? '')
  const [weight, setWeight] = useState(p.weight_kg?.toString().replace('.', ',') ?? '')
  const [height, setHeight] = useState(p.height_cm?.toString() ?? '')
  const [year, setYear] = useState(p.birth_year?.toString() ?? '')
  const [foot, setFoot] = useState<Foot | null>(p.foot)
  const [pos, setPos] = useState<string | null>(p.position)
  const [level, setLevel] = useState<Level>(p.level ?? 'amador')

  const kg = num(weight), by = num(year)
  const mins = trainings.data?.length ? trainings.data.reduce((a, t) => a + t.minutes, 0) / trainings.data.length : 75
  const pel = card.data?.position
  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    save.mutate({ card_name: name || null, position: pos, foot, weight_kg: kg, height_cm: num(height), birth_year: by, level })
  }

  return (
    <section className="acc-sec">
      <div className="eyebrow g">Perfil de jogador</div>
      <h2>O que aparece no cartão e entra nos cálculos</h2>
      <p className="lead">O peso, a altura e a idade servem para estimar as calorias e a frequência cardíaca máxima. Só tu vês estes valores.</p>
      <form className="prof" onSubmit={submit}>
        <div className="prof-fields">
          <label className="wide">Nome no cartão<input value={name} maxLength={12} placeholder="ex.: SEBAS" onChange={(e) => setName(e.target.value.toUpperCase())} /></label>
          <label>Peso (kg)<input inputMode="decimal" value={weight} onChange={(e) => setWeight(e.target.value)} placeholder="72" /></label>
          <label>Altura (cm)<input inputMode="numeric" value={height} onChange={(e) => setHeight(e.target.value)} placeholder="178" /></label>
          <label>Ano de nascimento<input inputMode="numeric" value={year} onChange={(e) => setYear(e.target.value)} placeholder="2004" /></label>
          <div className="lbl">Pé preferido
            <div className="seg" role="group" aria-label="Pé preferido">
              {(['esquerdo', 'direito', 'ambos'] as Foot[]).map((f) => (
                <button type="button" key={f} aria-pressed={foot === f} onClick={() => setFoot(foot === f ? null : f)}>{f[0].toUpperCase() + f.slice(1)}</button>
              ))}
            </div>
          </div>
          <div className="lbl wide">Escala do cartão
            <div className="seg" role="group" aria-label="Escala do cartão">
              <button type="button" aria-pressed={level === 'amador'} onClick={() => setLevel('amador')}>Amador</button>
              <button type="button" aria-pressed={level === 'profissional'} onClick={() => setLevel('profissional')}>Profissional</button>
            </div>
            <span className="note">{level === 'amador' ? 'Os números comparam-te com jogadores amadores.' : 'Os números comparam-te com profissionais (da literatura): ficam mais baixos.'}</span>
          </div>
          <div className="wide prof-save">
            <button className="play" type="submit" disabled={save.isPending}>Guardar perfil</button>
            {save.isSuccess && !save.isPending && <span className="g" role="status">Guardado.</span>}
            {kg != null && kg > 0 && <span className="note">Cerca de {kcal(kg, mins)} kcal por treino{by && by > 1900 ? ` · FC máx. ≈ ${hrMax(by)} bpm` : ''}</span>}
          </div>
          <div className="wide"><FormError error={save.error} /></div>
        </div>

        <div className="prof-pos">
          <div className="prof-pos-head">
            <span className="note">Posição escolhida · toca numa zona</span>
            <b>{pos ? POS_NAMES[pos] : 'Nenhuma'}</b>
          </div>
          <div className="posfield">
            <svg viewBox="0 0 300 200" aria-hidden="true">
              <g stroke="rgba(234,246,240,.45)" strokeWidth="1.2" fill="none">
                <rect x="6" y="6" width="288" height="188" /><rect x="6" y="62" width="34" height="76" /><rect x="260" y="62" width="34" height="76" /><line x1="150" y1="6" x2="150" y2="194" />
              </g>
            </svg>
            <div className="posfield-cells" role="radiogroup" aria-label="Posição escolhida">
              {GRID.flat().map((c) => (
                <button type="button" key={c} role="radio" aria-checked={pos === c} aria-label={POS_NAMES[c]} onClick={() => setPos(pos === c ? null : c)}>{c}</button>
              ))}
            </div>
          </div>
          <div className="pgrid-axis"><span>← Defesa</span><span>Ataque →</span></div>
          <p className="note">
            Usada no cartão e nos pesos da média geral{pel?.calibrated ? <> enquanto houver menos de {MIN_PELADINHAS} peladinhas</> : <> até o campo estar calibrado</>}.
            {pel && pel.calibrated && pel.peladinhas >= MIN_PELADINHAS && <> Neste momento o cartão já usa a posição calculada: <b className="g">{pel.main} · {pel.peladinhas} peladinhas</b>.</>}
          </p>
        </div>
      </form>
    </section>
  )
}

// ---------- segurança ----------

const Check = () => <span className="st-ic ok"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5" /></svg></span>
const Warn = () => <span className="st-ic warn" aria-hidden="true">!</span>

function Security() {
  const sec = useSecurity()
  const [open, setOpen] = useState(false)
  const s = sec.data
  const pwDays = s ? daysSince(s.password_changed_at) : 0
  const allGood = s ? s.failed_logins_30d === 0 : true
  return (
    <section className="acc-sec">
      <div className="eyebrow g">Segurança</div>
      <h2>{sec.isPending ? 'A verificar…' : allGood ? 'Está tudo em ordem' : 'Houve tentativas de entrar na tua conta'}</h2>
      {sec.isError && <ErrorBox error={sec.error} />}
      <div className="st-list">
        <div className="st-row">
          <Check />
          <div><b>Palavra-passe</b><span className="note">{s ? (pwDays === 0 ? 'Mudada hoje' : `Mudada há ${pwDays} ${pwDays === 1 ? 'dia' : 'dias'}`) : '…'} · mínimo 12 caracteres, verificada contra as mais comuns</span></div>
          <button className="ghost-btn" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Fechar' : 'Mudar'}</button>
        </div>
        {open && <PasswordForm onDone={() => setOpen(false)} />}
        <div className="st-row">
          {s && s.failed_logins_30d > 0 ? <Warn /> : <Check />}
          <div><b>Tentativas falhadas</b><span className="note">{s ? `${s.failed_logins_30d} nos últimos 30 dias` : '…'} · 5 falhas seguidas bloqueiam a conta 15 minutos</span></div>
        </div>
        <div className="st-row">
          <span className="st-ic soon"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg></span>
          <div><b>Verificação em dois passos</b><span className="note">Código de uma app de autenticação ao entrar</span></div>
          <span className="pill-soon">Em breve</span>
        </div>
      </div>
      <Devices />
    </section>
  )
}

function PasswordForm({ onDone }: { onDone: () => void }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [local, setLocal] = useState<string | null>(null)
  const qc = useQueryClient()
  const m = useMutation({
    mutationFn: () => api<void>('/api/auth/password', { method: 'POST', body: { current, new: next } }),
    onSuccess: () => {
      setCurrent(''); setNext(''); setConfirm('')
      qc.invalidateQueries({ queryKey: ['sessions'] }); qc.invalidateQueries({ queryKey: ['security'] })
      setTimeout(onDone, 1500)
    },
  })
  return (
    <form className="pw" onSubmit={(e) => {
      e.preventDefault()
      if (next !== confirm) { setLocal('As palavras-passe novas não são iguais.'); return }
      setLocal(null)
      m.mutate()
    }}>
      <label>Atual<input type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} /></label>
      <label>Nova (12+ caracteres)<input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} /></label>
      <label>Repetir a nova<input type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} /></label>
      <p className="note">As outras sessões são terminadas quando mudas a palavra-passe.</p>
      <button className="play" type="submit" disabled={m.isPending}>Guardar</button>
      <div className="wide">
        <FormError error={local ? new Error(local) : m.error} />
        {m.isSuccess && <p className="g" role="status">Palavra-passe mudada.</p>}
      </div>
    </form>
  )
}

function Devices() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['sessions'], queryFn: () => api<SessionInfo[]>('/api/auth/sessions') })
  const refresh = () => { qc.invalidateQueries({ queryKey: ['sessions'] }); qc.invalidateQueries({ queryKey: ['security'] }) }
  const end = useMutation({ mutationFn: (id: number) => api<void>(`/api/auth/sessions/${id}`, { method: 'DELETE' }), onSuccess: refresh })
  const others = useMutation({ mutationFn: () => api<void>('/api/auth/sessions/revoke-others', { method: 'POST' }), onSuccess: refresh })
  return (
    <>
      <div className="dev-head">
        <h3>Dispositivos com sessão aberta</h3>
        {(q.data?.length ?? 0) > 1 && <button className="danger-btn" onClick={() => others.mutate()} disabled={others.isPending}>Terminar as outras</button>}
      </div>
      {q.isPending ? <Loading /> : q.isError ? <ErrorBox error={q.error} /> : (
        <ul className="dev-list">
          {q.data.map((s) => {
            const d = device(s.user_agent)
            return (
              <li key={s.id}>
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke={s.current ? '#1EE89D' : '#9db7ab'} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  {d.phone ? <><rect x="7" y="2" width="10" height="20" rx="2" /><path d="M11 18h2" /></> : <><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M2 20h20" /></>}
                </svg>
                <div>
                  <b>{d.label}</b>{s.current && <span className="tag-this">este dispositivo</span>}
                  <span className="note">{s.current ? 'Ativo agora' : `Último uso ${ago(s.last_seen_at)}`} · entrou a {when(s.created_at)}{s.ip ? ` · ${s.ip}` : ''}</span>
                </div>
                {!s.current && <button className="ghost-btn" onClick={() => end.mutate(s.id)} disabled={end.isPending}>Terminar</button>}
              </li>
            )
          })}
        </ul>
      )}
    </>
  )
}

// ---------- convites ----------

function Invites() {
  const qc = useQueryClient()
  const [note, setNote] = useState('')
  const [email, setEmail] = useState('')
  const [created, setCreated] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const q = useQuery({ queryKey: ['invites'], queryFn: () => api<InviteInfo[]>('/api/admin/invites') })
  const create = useMutation({
    mutationFn: () => api<InviteInfo & { code: string }>('/api/admin/invites', { method: 'POST', body: { note: note || null, email: email || null, days: 7 } }),
    onSuccess: (r) => { setCreated(r.code); setCopied(false); setNote(''); setEmail(''); qc.invalidateQueries({ queryKey: ['invites'] }) },
  })
  const cancel = useMutation({
    mutationFn: (id: number) => api<void>(`/api/admin/invites/${id}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['invites'] }),
  })
  const link = created ? `${location.origin}/app/registo?convite=${created}` : ''
  return (
    <section className="acc-sec" id="convites">
      <div className="eyebrow g">Convites · só administrador</div>
      <h2>Quem pode criar conta</h2>
      <p className="lead">Cada convite serve uma vez e dura 7 dias. O código só aparece agora: guarda-o ou envia o link.</p>
      <form className="inv-form" onSubmit={(e) => { e.preventDefault(); create.mutate() }}>
        <label>Para quem<input maxLength={120} value={note} onChange={(e) => setNote(e.target.value)} placeholder="ex.: um colega de equipa" /></label>
        <label>Só para este email (opcional)<input type="email" maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <button className="play" type="submit" disabled={create.isPending}>Criar convite</button>
      </form>
      <FormError error={create.error} />
      {created && (
        <div className="inv-new" role="status">
          <code>{created}</code>
          <button className="ghost-btn" onClick={() => { void copyText(link).then((ok) => setCopied(ok)) }}>{copied ? 'Link copiado' : 'Copiar link'}</button>
        </div>
      )}
      {q.data && q.data.length > 0 && (
        <ul className="tickets">
          {q.data.map((i) => (
            <li key={i.id} className={i.status === 'ativo' ? undefined : 'off'}>
              <div>
                <b>{i.note || i.email || `Convite #${i.id}`}</b>
                <span className="note">{i.used_at ? `Usado a ${when(i.used_at)}` : `Criado ${when(i.created_at)} · expira ${when(i.expires_at)}`}{i.email ? ` · só ${i.email}` : ''}</span>
              </div>
              <span className={`inv-st inv-${i.status}`}>{i.status}</span>
              {i.status === 'ativo' && <button className="ghost-btn" onClick={() => cancel.mutate(i.id)}>Cancelar</button>}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

// ---------- dados ----------

function DataZone() {
  const nav = useNavigate()
  const del = useDeleteAccount()
  const [exportErr, setExportErr] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [asking, setAsking] = useState(false)
  const [pw, setPw] = useState('')
  const [typed, setTyped] = useState('')
  return (
    <section className="acc-sec">
      <div className="data-row">
        <div>
          <h2>Os teus dados</h2>
          <p className="lead">Tudo o que o Calssist guarda sobre ti, num ficheiro, ou apagado de vez.</p>
        </div>
        <div className="data-btns">
          <button className="ghost-btn" disabled={busy} onClick={async () => { setBusy(true); setExportErr(null); try { await downloadExport() } catch (e) { setExportErr(e) } finally { setBusy(false) } }}>
            {busy ? 'A preparar…' : 'Exportar tudo (.json)'}
          </button>
          <button className="danger-btn" aria-expanded={asking} onClick={() => setAsking(!asking)}>Apagar conta</button>
        </div>
      </div>
      <FormError error={exportErr} />
      {asking && (
        <form className="del" onSubmit={(e) => { e.preventDefault(); del.mutate(pw, { onSuccess: () => nav('/login', { replace: true }) }) }}>
          <p><b>Isto apaga a conta, as sessões e o perfil, e não dá para desfazer.</b> Os treinos também serão apagados quando existirem no servidor.</p>
          <label>Palavra-passe<input type="password" autoComplete="current-password" required value={pw} onChange={(e) => setPw(e.target.value)} /></label>
          <label>Escreve APAGAR para confirmar<input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" /></label>
          <button className="danger-btn solid" type="submit" disabled={typed !== 'APAGAR' || !pw || del.isPending}>Apagar a conta de vez</button>
          <div className="wide"><FormError error={del.error} /></div>
        </form>
      )}
    </section>
  )
}
