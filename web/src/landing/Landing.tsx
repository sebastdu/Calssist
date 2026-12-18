import { useEffect, useMemo } from 'react'
import { demoHistory, demoSession } from '../lib/demo'
import { ReplayController } from '../lib/replay'
import { animOn, useRevealAll } from '../hooks/motion'
import { Nav } from '../components/Nav'
import { ChalkDefs } from '../components/Chalk'
import { useAuthStatus } from './useAuthStatus'
import { Hero } from './sections/Hero'
import { HowItWorks } from './sections/HowItWorks'
import { SessionBreakdown } from './sections/SessionBreakdown'
import { Evolution } from './sections/Evolution'
import { Hardware } from './sections/Hardware'
import { Tests } from './sections/Tests'
import { Closing } from './sections/Closing'

const LINKS = [
  { href: '#replay', label: 'Replay' },
  { href: '#como', label: 'Como funciona' },
  { href: '#treino', label: 'O treino' },
  { href: '#evolucao', label: 'Evolução' },
  { href: '#hardware', label: 'Hardware' },
  { href: '#testes', label: 'Testes' },
]

export function Landing() {
  const replay = useMemo(() => new ReplayController(demoSession()), [])
  const history = useMemo(() => demoHistory(), [])
  useRevealAll()

  // abertura: o treino "corre" em 1,3 s até ao fim (placar a subir, mapa de calor a encher)
  useEffect(() => {
    if (!animOn()) return
    let raf = 0, t0: number | null = null
    const f = (ts: number) => {
      t0 ??= ts
      const k = Math.min(1, (ts - t0) / 1300)
      replay.seek((1 - (1 - k) ** 3) * replay.last)
      if (k < 1) raf = requestAnimationFrame(f)
    }
    raf = requestAnimationFrame(f)
    return () => { cancelAnimationFrame(raf); replay.seek(replay.last) }
  }, [replay])

  useEffect(() => () => replay.dispose(), [replay])

  // com sessão: "Abrir dashboard"; sem sessão (ou ainda a confirmar): "Entrar"
  const auth = useAuthStatus()
  const cta = auth?.authenticated
    ? { href: '/app/', label: 'Abrir dashboard', title: auth.name ? `Com sessão como ${auth.name}` : undefined }
    : { href: '/app/login', label: 'Entrar' }

  return (
    <>
      <ChalkDefs />
      <Nav links={LINKS} replay={replay} cta={cta} />
      <main>
        <Hero replay={replay} />
        <HowItWorks />
        <SessionBreakdown replay={replay} />
        <Evolution history={history} />
        <Hardware />
        <Tests />
        <Closing replay={replay} />
      </main>
    </>
  )
}
