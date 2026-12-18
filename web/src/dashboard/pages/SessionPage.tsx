import { useEffect, useMemo } from 'react'
import { Link, useParams } from 'react-router'
import { useSession, useTrainings } from '../queries'
import { ErrorBox, Loading } from '../Status'
import type { Session } from '../../lib/types'
import { ReplayController } from '../../lib/replay'
import { indexAt } from '../../lib/metrics'
import { ReplayPitch } from '../../components/ReplayPitch'
import { ReplayControls } from '../../components/ReplayControls'
import { Scoreboard } from '../../components/Scoreboard'
import { Timeline, ZoneLegend } from '../../components/Timeline'
import { PhaseCard } from '../../components/PhaseCard'
import { longDay } from '../dates'

export default function SessionPage() {
  const { id = '' } = useParams()
  const q = useSession(id)
  const t = useTrainings().data?.find((x) => x.id === id)
  if (q.isPending) return <Loading what="a carregar o treino" />
  if (q.isError) return <ErrorBox error={q.error} />
  return <SessionView key={id} session={q.data} title={t ? `${longDay(t.date)} · ${t.start}` : 'Treino'} date={t?.date} />
}

function SessionView({ session, title, date }: { session: Session; title: string; date?: string }) {
  const replay = useMemo(() => new ReplayController(session), [session])
  useEffect(() => () => replay.dispose(), [replay])
  const top = () => document.getElementById('replay')?.scrollIntoView({ behavior: 'smooth', block: 'start' })

  return (
    <div className="page">
      <header className="page-head">
        <div>
          {date && <Link className="back" to={`/dia/${date}`}>← Dia</Link>}
          <h1>{title}</h1>
        </div>
      </header>
      <div className="session-grid" id="replay">
        <div>
          <ReplayPitch replay={replay} />
          <ReplayControls replay={replay} />
        </div>
        <Scoreboard replay={replay} />
      </div>
      <section className="card">
        <h2>Velocidade ao longo do treino</h2>
        <Timeline replay={replay} onSeek={top} />
        <ZoneLegend />
      </section>
      <section>
        <h2>Fases</h2>
        <div className="phases">
          {session.phases.map((p) => (
            <PhaseCard key={p.name} session={session} phase={p} onOpen={() => { top(); replay.play(indexAt(session, p.a)) }} />
          ))}
        </div>
      </section>
    </div>
  )
}
