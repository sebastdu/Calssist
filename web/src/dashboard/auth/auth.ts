import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, api } from '../http'

export interface Me { id: number; email: string; name: string; is_admin: boolean }
export interface SessionInfo { id: number; created_at: string; last_seen_at: string; ip: string | null; user_agent: string | null; current: boolean }
export interface InviteInfo { id: number; email: string | null; note: string | null; created_at: string; expires_at: string; used_at: string | null; revoked_at: string | null; status: string }

/** Utilizador com sessão, ou null se não houver login (401). */
export function useMe() {
  return useQuery({
    queryKey: ['me'],
    queryFn: async () => {
      try { return await api<Me>('/api/auth/me') } catch (e) { if (e instanceof ApiError && e.status === 401) return null; throw e }
    },
    staleTime: 5 * 60_000,
    retry: false,
  })
}

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { email: string; password: string }) => api<Me>('/api/auth/login', { method: 'POST', body: b }),
    onSuccess: (me) => { qc.clear(); qc.setQueryData(['me'], me) },
  })
}

export function useRegister() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (b: { invite: string; email: string; name: string; password: string }) => api<Me>('/api/auth/register', { method: 'POST', body: b }),
    onSuccess: (me) => { qc.clear(); qc.setQueryData(['me'], me) },
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/api/auth/logout', { method: 'POST' }),
    // apaga tudo o que estava em memória (dados de treinos incluídos)
    onSettled: () => { qc.clear(); qc.setQueryData(['me'], null) },
  })
}

/** Só aceita caminhos internos do dashboard (evita redirecionar para outro site depois do login). */
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.includes('\\')) return '/'
  return next
}
