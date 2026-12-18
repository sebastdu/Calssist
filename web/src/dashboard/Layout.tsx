import { Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from 'react-router'
import { Logo } from '../components/Logo'
import { ChalkDefs } from '../components/Chalk'
import { CARD_PATH } from '../components/cardShape'
import { ErrorBox, Loading } from './Status'
import { type Me, useLogout, useMe } from './auth/auth'
import { useCard, useTrainings } from './queries'
import { tierFor } from '../lib/card'
import './nav.css'

// ícones das secções (traço, cor do texto)
const ICONS = {
  dia: <><rect x="3" y="5" width="18" height="14" rx="1.5" /><path d="M12 5v14" /><circle cx="12" cy="12" r="2.6" /></>,
  evo: <path d="M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6l-7-3Z" />,
  stats: <><path d="M4 20V10" /><path d="M10 20V4" /><path d="M16 20v-7" /><path d="M21 20H3" /></>,
  conta: <><circle cx="12" cy="8" r="4" /><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" /></>,
}
const Icon = ({ name }: { name: keyof typeof ICONS }) => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONS[name]}</svg>
)

const DAY = 86400000
const daysSince = (iso: string) => Math.floor((Date.now() - new Date(`${iso}T12:00:00Z`).getTime()) / DAY)

/** Moldura das páginas com sessão. Sem sessão manda para /login e volta para aqui depois de entrar. */
export function Layout() {
  const { pathname, search } = useLocation()
  const me = useMe()
  if (me.isPending) return <Loading />
  if (me.isError) return <main className="band"><div className="wrap"><ErrorBox error={me.error} /></div></main>
  if (!me.data) return <Navigate to={`/login?next=${encodeURIComponent(pathname + search)}`} replace />
  return <Shell me={me.data} />
}

function Shell({ me }: { me: Me }) {
  const { pathname } = useLocation()
  // "Dia" fica ativo também dentro de um dia ou de uma sessão
  const inDay = pathname === '/' || pathname.startsWith('/dia/') || pathname.startsWith('/sessao/')
  const tabs = [
    { to: '/', label: 'Dia', icon: 'dia' as const, on: inDay },
    { to: '/evolucao', label: 'Evolução', icon: 'evo' as const, on: pathname.startsWith('/evolucao') },
    { to: '/stats', label: 'Stats', icon: 'stats' as const, on: pathname.startsWith('/stats') },
  ]
  const compact = useCompactOnScroll()

  return (
    <>
      <ChalkDefs />
      <header className={`dnav${compact ? ' compact' : ''}`}>
        <div className="wrap dnav-in">
          <a className="brand" href="/">
            <Logo />Calssist
            <span className="demo-dot" title="Dados simulados: os treinos ainda não vêm do tracker" aria-label="Dados simulados" />
          </a>
          <Tabs tabs={tabs} />
          <div className="dnav-right">
            <LastTraining />
            <CardChip />
            <UserMenu me={me} />
          </div>
        </div>
      </header>

      <main className="band dmain">
        <div className="wrap">
          <Suspense fallback={<Loading />}>
            <Outlet />
          </Suspense>
        </div>
      </main>

      <nav className="dbottom" aria-label="Secções">
        {[...tabs, { to: '/conta', label: 'Conta', icon: 'conta' as const, on: pathname.startsWith('/conta') }].map((t) => (
          <Link key={t.to} to={t.to} className={t.on ? 'cur' : undefined} aria-current={t.on ? 'page' : undefined}>
            <Icon name={t.icon} /><span>{t.label}</span>
          </Link>
        ))}
      </nav>
    </>
  )
}

/** Separadores com o traço verde que desliza para o atual. */
function Tabs({ tabs }: { tabs: { to: string; label: string; icon: keyof typeof ICONS; on: boolean }[] }) {
  const box = useRef<HTMLDivElement>(null)
  const ind = useRef<HTMLSpanElement>(null)
  const cur = tabs.findIndex((t) => t.on)
  useLayoutEffect(() => {
    const place = () => {
      const el = box.current?.querySelectorAll('a')[cur] as HTMLElement | undefined
      const s = ind.current
      if (!s) return
      if (!el) { s.style.opacity = '0'; return }
      s.style.opacity = '1'
      s.style.transform = `translateX(${el.offsetLeft}px)`
      s.style.width = `${el.offsetWidth}px`
    }
    place()
    addEventListener('resize', place)
    return () => removeEventListener('resize', place)
  }, [cur])
  return (
    <nav className="dtabs" ref={box} aria-label="Secções">
      {tabs.map((t) => (
        <NavLink key={t.to} to={t.to} className={t.on ? 'cur' : undefined} aria-current={t.on ? 'page' : undefined}>
          <Icon name={t.icon} />{t.label}
        </NavLink>
      ))}
      <span className="dtabs-ind" ref={ind} aria-hidden="true" />
    </nav>
  )
}

/** "Último treino há 6 dias" → leva a esse dia. (Com o tracker passa a mostrar a sincronização.) */
function LastTraining() {
  const q = useTrainings()
  const last = q.data?.map((t) => t.date).sort().at(-1)
  if (!last) return null
  const d = daysSince(last)
  return (
    <Link className="chip last" to={`/dia/${last}`} title="Ir para o último treino">
      <i className={d <= 3 ? 'fresh' : undefined} aria-hidden="true" />
      Último treino {d <= 0 ? 'hoje' : d === 1 ? 'ontem' : `há ${d} dias`}
    </Link>
  )
}

/** Brasão pequeno com a média e a cor do nível. Brilha uma vez quando o nível sobe. */
function CardChip() {
  const q = useCard()
  const w = q.data?.weeks.at(-1), prev = q.data?.weeks.at(-2)
  const tier = w ? tierFor(w.overall, prev?.overall) : null
  const [glow, setGlow] = useState(false)
  useEffect(() => {
    if (!tier || !w) return
    const key = 'calssist_tier_visto', now = `${w.from}:${tier.id}`
    let seen: string | null = null
    try { seen = localStorage.getItem(key); localStorage.setItem(key, now) } catch { /* sem armazenamento: não faz mal */ }
    const prevTier = prev ? tierFor(prev.overall).id : null
    if (seen !== now && prevTier && prevTier !== tier.id) {
      const t0 = setTimeout(() => setGlow(true), 0), t1 = setTimeout(() => setGlow(false), 2600)
      return () => { clearTimeout(t0); clearTimeout(t1) }
    }
  }, [tier, w, prev])
  if (!w || !tier) return null
  return (
    <Link className={`cchip${glow ? ' glow' : ''}`} to="/evolucao" title={`Cartão ${tier.name} · média ${w.overall}`} style={{ '--c': tier.c, '--rgb': tier.rgb } as React.CSSProperties}>
      <svg width="26" height="40" viewBox="0 0 340 520" aria-hidden="true">
        <path d={CARD_PATH} fill={tier.c} />
        <path d={CARD_PATH} fill={tier.bg} transform="translate(26 40) scale(.85)" />
      </svg>
      <b>{w.overall}</b>
      <span className="sr-only">Cartão {tier.name}, média {w.overall}</span>
    </Link>
  )
}

/** Avatar com a inicial e um menu pequeno: Conta, Convites (admin) e Sair. */
function UserMenu({ me }: { me: Me }) {
  const [open, setOpen] = useState(false)
  const btn = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  const nav = useNavigate()
  const logout = useLogout()
  const { pathname } = useLocation()
  useEffect(() => {
    if (!open) return
    menu.current?.querySelector<HTMLElement>('[role=menuitem]')?.focus()
    const out = (e: PointerEvent) => { if (!menu.current?.contains(e.target as Node) && !btn.current?.contains(e.target as Node)) setOpen(false) }
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setOpen(false); btn.current?.focus() }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault()
        const items = [...(menu.current?.querySelectorAll<HTMLElement>('[role=menuitem]') ?? [])]
        const i = items.indexOf(document.activeElement as HTMLElement)
        items[(i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length]?.focus()
      }
    }
    addEventListener('pointerdown', out)
    addEventListener('keydown', key)
    return () => { removeEventListener('pointerdown', out); removeEventListener('keydown', key) }
  }, [open])
  const go = (to: string) => { setOpen(false); nav(to) }
  const initial = (me.name.trim()[0] ?? '?').toUpperCase()
  return (
    <div className="umenu">
      <button ref={btn} className={`avatar${pathname.startsWith('/conta') ? ' cur' : ''}`} aria-haspopup="menu" aria-expanded={open} aria-label={`Conta de ${me.name}`} onClick={() => setOpen(!open)}>
        {initial}
      </button>
      {open && (
        <div className="umenu-pop" role="menu" ref={menu} aria-label="Conta">
          <div className="umenu-head"><b>{me.name}</b><small>{me.email}</small></div>
          <button role="menuitem" onClick={() => go('/conta')}><Icon name="conta" />A minha conta</button>
          {me.is_admin && <button role="menuitem" onClick={() => go('/conta#convites')}><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 7h18v4a2 2 0 0 0 0 4v4H3v-4a2 2 0 0 0 0-4Z" /></svg>Convites</button>}
          <button role="menuitem" className="out" onClick={() => logout.mutate(undefined, { onSettled: () => nav('/login', { replace: true }) })}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="m16 17 5-5-5-5" /><path d="M21 12H9" /></svg>
            Sair
          </button>
        </div>
      )}
    </div>
  )
}

/** true quando se está a descer a página (a barra encolhe); volta a false ao subir. */
function useCompactOnScroll() {
  const [c, setC] = useState(false)
  useEffect(() => {
    let last = scrollY, queued = false
    const calc = () => {
      queued = false
      const y = scrollY
      if (Math.abs(y - last) > 6) { setC(y > 80 && y > last); last = y }
    }
    const on = () => { if (!queued) { queued = true; requestAnimationFrame(calc) } }
    addEventListener('scroll', on, { passive: true })
    return () => removeEventListener('scroll', on)
  }, [])
  return c
}
