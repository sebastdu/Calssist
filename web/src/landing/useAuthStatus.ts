import { useEffect, useState } from 'react'

export interface AuthStatus { authenticated: boolean; name?: string }

/**
 * A landing é HTML pré-renderizado (igual para todos), por isso a sessão só se sabe no browser:
 * pergunta ao /api/auth/status depois de carregar. Enquanto não sabe (ou se a API não responder), devolve null.
 */
export function useAuthStatus(): AuthStatus | null {
  const [st, setSt] = useState<AuthStatus | null>(null)
  useEffect(() => {
    const ctrl = new AbortController()
    fetch('/api/auth/status', { credentials: 'same-origin', signal: ctrl.signal })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => { if (d && typeof d.authenticated === 'boolean') setSt(d) })
      .catch(() => { /* sem API (ex.: só o site estático): fica o botão "Entrar" */ })
    return () => ctrl.abort()
  }, [])
  return st
}
