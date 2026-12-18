import { useEffect, useMemo, type ReactNode } from 'react'
import { Logo } from '../../components/Logo'
import { ChalkArt, ChalkDefs } from '../../components/Chalk'
import { ReplayPitch } from '../../components/ReplayPitch'
import { ReplayController } from '../../lib/replay'
import { demoSession } from '../../lib/demo'
import { fmt } from '../../lib/format'

/**
 * Moldura das páginas de entrada (login e registo), no estilo da landing:
 * à esquerda um "ecrã de transmissão" com o replay de um treino a correr em loop e giz no quadro,
 * à direita o formulário. No telemóvel o replay fica numa faixa curta por cima.
 */
export function AuthShell({ title, subtitle, children, footer }: { title: string; subtitle?: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <main className="auth">
      <ChalkDefs />
      <AuthVisual />
      <section className="auth-main">
        <div className="auth-form">
          <a className="brand" href="/"><Logo size={34} />Calssist</a>
          <h1>{title}</h1>
          {subtitle && <p className="auth-sub">{subtitle}</p>}
          {children}
          {footer && <div className="auth-foot">{footer}</div>}
        </div>
      </section>
    </main>
  )
}

function AuthVisual() {
  const replay = useMemo(() => {
    const r = new ReplayController(demoSession())
    r.setMode('trail')
    r.setSpeed(160)
    return r
  }, [])
  const s = replay.session
  const last = replay.last

  // replay em loop (sem animação se o sistema pedir "reduzir movimento")
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { replay.setMode('heat'); return }
    replay.play(0)
    const unsub = replay.subscribe(() => { if (!replay.state.playing && replay.state.idx >= replay.last) setTimeout(() => replay.play(0), 1200) })
    return () => { unsub(); replay.dispose() }
  }, [replay])

  return (
    <aside className="auth-visual" aria-hidden="true">
      <ChalkArt name="formation" className="auth-chalk a" />
      <ChalkArt name="runs" className="auth-chalk b" />
      <div className="auth-screen">
        <ReplayPitch replay={replay} />
        <div className="auth-l3">
          <span className="l3-tag">CALSSIST</span>
          <span className="l3-main">Cada treino, visto como um jogo na TV.</span>
        </div>
        <div className="auth-stats">
          <div><b>{fmt(s.dist[last] / 1000, 2)}</b><small>km</small></div>
          <div><b>{fmt(s.vmax[last])}</b><small>km/h máx.</small></div>
          <div><b>{s.sprints[last]}</b><small>sprints</small></div>
        </div>
      </div>
    </aside>
  )
}

export function FormError({ error }: { error: unknown }) {
  if (!error) return null
  const msg = error instanceof Error ? error.message : 'Algo correu mal.'
  const problems = (error as { problems?: string[] }).problems ?? []
  return (
    <div className="form-err" role="alert">
      <p>{msg}</p>
      {problems.length > 0 && <ul>{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
    </div>
  )
}
