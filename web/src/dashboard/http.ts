/**
 * Cliente da API do Calssist.
 * - cookies de sessão vão sozinhos (mesma origem); o JavaScript nunca vê o token de sessão (HttpOnly)
 * - em pedidos que alteram dados manda o header X-CSRF-Token com o valor do cookie CSRF
 * - erros viram ApiError com o status e a mensagem do servidor
 */

export class ApiError extends Error {
  readonly status: number
  readonly problems: string[]
  constructor(status: number, message: string, problems: string[] = []) {
    super(message)
    this.status = status
    this.problems = problems
  }
}

const CSRF_COOKIES = ['__Host-calssist_csrf', 'calssist_csrf']

function readCsrf(): string | null {
  const jar = Object.fromEntries(document.cookie.split('; ').filter(Boolean).map((c) => {
    const i = c.indexOf('=')
    return [c.slice(0, i), decodeURIComponent(c.slice(i + 1))]
  }))
  for (const n of CSRF_COOKIES) if (jar[n]) return jar[n]
  return null
}

let csrfReady: Promise<void> | null = null
/** Garante que existe o cookie CSRF (o servidor cria-o em GET /api/auth/csrf). */
export function ensureCsrf(): Promise<void> {
  if (readCsrf()) return Promise.resolve()
  csrfReady ??= fetch('/api/auth/csrf', { credentials: 'same-origin' }).then(() => { csrfReady = null })
  return csrfReady
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = init.method ?? 'GET'
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (method !== 'GET') {
    await ensureCsrf()
    headers['X-CSRF-Token'] = readCsrf() ?? ''
  }
  if (init.body !== undefined) headers['Content-Type'] = 'application/json'

  let res: Response
  try {
    res = await fetch(path, { method, headers, credentials: 'same-origin', body: init.body !== undefined ? JSON.stringify(init.body) : undefined })
  } catch {
    throw new ApiError(0, 'Sem ligação ao servidor.')
  }
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const d = data?.detail
    if (typeof d === 'string') throw new ApiError(res.status, d)
    if (d && typeof d === 'object' && !Array.isArray(d)) throw new ApiError(res.status, d.message ?? 'Erro.', d.problems ?? [])
    if (Array.isArray(d)) throw new ApiError(res.status, 'Verifica os campos do formulário.')
    // resposta sem JSON da API: normalmente a API não está a correr ou o /api não chega até ela
    if (res.status === 502 || res.status === 503 || res.status === 504) throw new ApiError(res.status, `Não foi possível falar com a API (HTTP ${res.status}). Ela está a correr (vê a porta em web/.env.local)?`)
    if (res.status === 404 && !data) throw new ApiError(res.status, 'A API não respondeu (HTTP 404). Abre o site pelo npm run dev (porta 5173) com a API a correr, ou pela porta da API.')
    throw new ApiError(res.status, res.status >= 500 ? `Erro no servidor (HTTP ${res.status}). Tenta daqui a pouco.` : `Pedido inválido (HTTP ${res.status}).`)
  }
  return data as T
}
