import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReplayController } from '../lib/replay'
import { useReplay } from '../hooks/useReplay'
import { fmt, mmss } from '../lib/format'
import { ZONE_COLORS, zone } from '../lib/zones'
import { Logo } from './Logo'

export interface NavLink { href: string; label: string }

const useIsoLayoutEffect = typeof window === 'undefined' ? useEffect : useLayoutEffect
const pad = (n: number) => String(n).padStart(2, '0')

/**
 * Navegação da landing, ao estilo de uma transmissão:
 * - links numerados com um marcador verde que desliza para a secção atual
 * - placar ao vivo do replay quando o campo sai do ecrã (clicar volta ao campo)
 * - botão para o dashboard, menu em painel no telemóvel
 * - encolhe ao descer, volta ao normal ao subir; barra de progresso de leitura em baixo
 */
export function Nav({ links, replay, pitchId = 'replay', cta }: {
  links: NavLink[]
  replay?: ReplayController
  pitchId?: string
  cta?: { href: string; label: string; title?: string }
}) {
  const bar = useRef<HTMLDivElement>(null)
  const linksRef = useRef<HTMLDivElement>(null)
  const ind = useRef<HTMLSpanElement>(null)
  const menuBtn = useRef<HTMLButtonElement>(null)
  const sheet = useRef<HTMLDivElement>(null)
  const wrap = useRef<HTMLDivElement>(null)
  const [collapsed, setCollapsed] = useState(false)
  const [cur, setCur] = useState(-1)
  const [compact, setCompact] = useState(false)
  const [showBug, setShowBug] = useState(false)
  const [open, setOpen] = useState(false)

  // progresso, secção atual e modo compacto
  useEffect(() => {
    let queued = false, lastY = scrollY
    const calc = () => {
      queued = false
      const y = scrollY, max = document.documentElement.scrollHeight - innerHeight
      bar.current?.style.setProperty('--p', String(max > 0 ? y / max : 0))
      let c = -1
      links.forEach((l, i) => {
        const el = document.querySelector(l.href)
        if (el && el.getBoundingClientRect().top < innerHeight * 0.4) c = i
      })
      setCur(c)
      if (Math.abs(y - lastY) > 6) { setCompact(y > 80 && y > lastY); lastY = y }
    }
    const on = () => { if (!queued) { queued = true; requestAnimationFrame(calc) } }
    addEventListener('scroll', on, { passive: true })
    addEventListener('resize', on)
    calc()
    return () => { removeEventListener('scroll', on); removeEventListener('resize', on) }
  }, [links])

  // placar ao vivo: aparece quando o campo do replay deixa de se ver
  useEffect(() => {
    const pitch = document.getElementById(pitchId)?.querySelector('.pitch')
    if (!replay || !pitch) return
    const io = new IntersectionObserver(([e]) => setShowBug(!e.isIntersecting && e.boundingClientRect.top < 0), { rootMargin: '-70px 0px 0px 0px' })
    io.observe(pitch)
    return () => io.disconnect()
  }, [replay, pitchId])

  // os links cabem? Soma a largura natural de cada peça (os links continuam medíveis mesmo escondidos)
  // e recolhe-os para o menu quando não há espaço. Volta a medir quando o placar aparece e quando as fontes carregam.
  useEffect(() => {
    const w = wrap.current
    if (!w) return
    const check = () => {
      const cs = getComputedStyle(w)
      const avail = w.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)
      const gap = parseFloat(cs.columnGap) || 0
      const parts = ([...w.children] as HTMLElement[]).filter((e) =>
        !e.classList.contains('menu-btn') && getComputedStyle(e).display !== 'none' && (!e.classList.contains('bug') || e.classList.contains('on')))
      const need = parts.reduce((s, e) => s + (e.classList.contains('links') ? e.scrollWidth : e.offsetWidth), 0) + gap * (parts.length - 1)
      const c = need > avail - 8
      setCollapsed(c)
      if (!c) setOpen(false)
    }
    check()
    const ro = new ResizeObserver(check)
    ro.observe(w)
    document.fonts?.ready.then(check)
    return () => ro.disconnect()
  }, [showBug, cta?.label])

  // marcador que desliza para o link ativo
  useIsoLayoutEffect(() => {
    const place = () => {
      const box = linksRef.current, m = ind.current
      const a = box?.querySelectorAll('a')[cur] as HTMLElement | undefined
      if (!m) return
      if (!a) { m.style.opacity = '0'; return }
      m.style.opacity = '1'
      m.style.transform = `translateX(${a.offsetLeft}px)`
      m.style.width = `${a.offsetWidth}px`
    }
    place()
    addEventListener('resize', place)
    return () => removeEventListener('resize', place)
  }, [cur])

  // menu do telemóvel: Esc fecha, bloqueia o scroll da página, foco entra e volta ao botão
  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    sheet.current?.querySelector('a')?.focus()
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    addEventListener('keydown', onKey)
    const btn = menuBtn.current
    return () => {
      document.body.style.overflow = prev
      removeEventListener('keydown', onKey)
      btn?.focus()
    }
  }, [open])

  const toPitch = () => document.getElementById(pitchId)?.scrollIntoView({ behavior: 'smooth' })

  return (
    <nav className={`nav site${compact && !open ? ' compact' : ''}${open ? ' open' : ''}${collapsed ? ' collapsed' : ''}`}>
      <div className="wrap" ref={wrap}>
        <a className="brand" href="#top"><Logo />Calssist</a>
        {replay && <ScoreBug replay={replay} show={showBug && !open} onClick={toPitch} />}
        <div className="links" ref={linksRef}>
          {links.map((l, i) => (
            <a key={l.href} href={l.href} className={i === cur ? 'cur' : undefined} aria-current={i === cur ? 'true' : undefined}>
              <span className="num">{pad(i + 1)}</span>{l.label}
            </a>
          ))}
          <span className="ind" ref={ind} aria-hidden="true" />
        </div>
        {cta && <a key={cta.label} className="nav-cta" href={cta.href} title={cta.title}>{cta.label}<span aria-hidden="true">→</span></a>}
        <button className="menu-btn" ref={menuBtn} aria-expanded={open} aria-controls="site-menu" aria-label={open ? 'Fechar menu' : 'Abrir menu'} onClick={() => setOpen((o) => !o)}>
          <span /><span />
        </button>
      </div>
      <div className="prog" ref={bar} />
      <div className="sheet" id="site-menu" ref={sheet} hidden={!open}>
        <div className="wrap">
          {links.map((l, i) => (
            <a key={l.href} href={l.href} className={i === cur ? 'cur' : undefined} onClick={() => setOpen(false)}
              style={{ '--k': i } as React.CSSProperties}>
              <span className="num">{pad(i + 1)}</span>{l.label}
            </a>
          ))}
          {cta && <a key={cta.label} className="sheet-cta" href={cta.href}>{cta.label} →</a>}
        </div>
      </div>
    </nav>
  )
}

/** Placar compacto do replay (como o "score bug" no canto do ecrã de uma transmissão). */
function ScoreBug({ replay, show, onClick }: { replay: ReplayController; show: boolean; onClick: () => void }) {
  const { idx, playing } = useReplay(replay)
  const s = replay.session
  const v = s.smooth[idx]
  return (
    <button className={`bug${show ? ' on' : ''}${playing ? ' playing' : ''}`} onClick={onClick} tabIndex={show ? 0 : -1} aria-hidden={!show}
      aria-label={`Voltar ao replay: minuto ${mmss(s.samples[idx].t)}, ${fmt(s.dist[idx] / 1000, 2)} km`}>
      <span className="bug-tag" aria-hidden="true" />
      <span className="bug-clock">{mmss(s.samples[idx].t)}</span>
      <span className="bug-km">{fmt(s.dist[idx] / 1000, 2)}<i>km</i></span>
      <span className="bug-spd" style={{ borderLeftColor: ZONE_COLORS[zone(v)] }}>{fmt(v)}<i>km/h</i></span>
    </button>
  )
}
