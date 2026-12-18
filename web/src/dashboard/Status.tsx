import { Link, isRouteErrorResponse, useRouteError } from 'react-router'
import { ChalkLoader } from '../components/ChalkNote'
import { ChalkDefs } from '../components/Chalk'
import { ApiError } from './http'
import { NotFoundError } from './api'

export const Loading = ({ what = 'a carregar' }: { what?: string }) => <ChalkLoader what={what} />

type Kind = 'notfound' | 'offline' | 'session' | 'server' | 'crash'

/** Cada erro é um "lance" do jogo: fora de jogo, cartão amarelo (temporário), cartão vermelho (partiu). */
const COPY: Record<Kind, { tag: string; title: string; text: string; art: 'flag' | 'yellow' | 'red' }> = {
  notfound: { tag: 'Fora de jogo', title: 'Esta página não existe', text: 'O endereço está errado ou o treino já foi apagado.', art: 'flag' },
  offline: { tag: 'Cartão amarelo', title: 'Sem ligação ao servidor', text: 'Verifica a internet e tenta outra vez. Os teus dados estão guardados.', art: 'yellow' },
  session: { tag: 'Cartão amarelo', title: 'A sessão terminou', text: 'Por segurança, entra outra vez na tua conta.', art: 'yellow' },
  server: { tag: 'Cartão amarelo', title: 'O servidor não respondeu bem', text: 'Pode ser momentâneo. Tenta outra vez daqui a pouco.', art: 'yellow' },
  crash: { tag: 'Cartão vermelho', title: 'Algo correu mal nesta página', text: 'Não foi nada que tenhas feito. Tenta outra vez; se repetir, os detalhes abaixo ajudam a encontrar o problema.', art: 'red' },
}

function kindOf(error: unknown): Kind {
  if (error instanceof NotFoundError) return 'notfound'
  if (isRouteErrorResponse(error)) return error.status === 404 ? 'notfound' : 'server'
  if (error instanceof ApiError) {
    if (error.status === 401) return 'session'
    if (error.status === 404) return 'notfound'
    return error.status >= 500 ? 'server' : 'crash'
  }
  if (error instanceof TypeError && /fetch|network|load failed/i.test(error.message)) return 'offline'
  return 'crash'
}

function detailOf(error: unknown) {
  if (isRouteErrorResponse(error)) return `${error.status} ${error.statusText}`
  if (error instanceof Error) return `${error.name}: ${error.message}`
  return String(error)
}

/** Desenho a giz: bandeirola de fiscal (fora de jogo) ou um cartão a ser mostrado. */
function Art({ kind }: { kind: 'flag' | 'yellow' | 'red' }) {
  if (kind === 'flag') return (
    <svg className="eb-art" viewBox="0 0 120 120" aria-hidden="true" focusable="false">
      <g filter="url(#chalk)" className="eb-chalk">
        <path d="M38 108 L44 14" />
        <path d="M44 16 L96 22 L90 40 L98 58 L42 52" className="eb-flag" />
        <path d="M44 16 L96 22 M90 40 L98 58" />
        <path d="M60 30 L74 46 M74 30 L60 46" className="eb-thin" />
      </g>
    </svg>
  )
  return (
    <svg className="eb-art" viewBox="0 0 120 120" aria-hidden="true" focusable="false">
      <g filter="url(#chalk)" className="eb-chalk">
        <path d="M42 18 L86 24 L78 100 L34 94 Z" className={kind === 'red' ? 'eb-red' : 'eb-yellow'} />
        <path d="M24 70 C18 78 20 92 30 98 M30 98 C38 104 52 104 58 96" className="eb-thin" />
      </g>
    </svg>
  )
}

export function ErrorBox({ error, page = false }: { error: unknown; page?: boolean }) {
  const kind = kindOf(error)
  const c = COPY[kind]
  return (
    <div className={`eb eb-${c.art}${page ? ' eb-page' : ''}`} role="alert">
      {page && <ChalkDefs />}
      <Art kind={c.art} />
      <div className="eb-body">
        <span className="eb-tag">{c.tag}</span>
        <h2>{c.title}</h2>
        <p className="lead">{c.text}</p>
        <div className="eb-actions">
          {kind === 'session'
            ? <a className="play eb-btn" href="/app/login">Entrar</a>
            : kind !== 'notfound' && <button className="play" onClick={() => window.location.reload()}>Tentar outra vez</button>}
          <Link className="eb-btn eb-ghost" to="/">Voltar ao dia</Link>
        </div>
        {kind !== 'notfound' && kind !== 'session' && (
          <details className="eb-details">
            <summary>Detalhes técnicos</summary>
            <code>{detailOf(error)}</code>
          </details>
        )}
      </div>
    </div>
  )
}

export const NotFound = () => <ErrorBox error={new NotFoundError('Esta página não existe.')} />

/** Erro de rota (página inexistente, falha a carregar o código da página, erro ao desenhar a página). */
export function RouteError() {
  const e = useRouteError()
  return <main className="band"><div className="wrap"><ErrorBox error={e} page /></div></main>
}
