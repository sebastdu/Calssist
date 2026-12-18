/** Perfil de jogador e estado da segurança (GET/PUT /api/account/...). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './http'

export type Foot = 'esquerdo' | 'direito' | 'ambos'
export type Level = 'amador' | 'profissional'

export interface Profile {
  card_name: string | null
  position: string | null
  foot: Foot | null
  weight_kg: number | null
  height_cm: number | null
  birth_year: number | null
  /** escala do cartão de jogador */
  level: Level
  member_since: string
}
export type ProfileIn = Omit<Profile, 'member_since'>

export interface SecurityInfo {
  password_changed_at: string
  failed_logins_30d: number
  open_sessions: number
  two_factor: boolean
}

export const useProfile = () => useQuery({ queryKey: ['profile'], queryFn: () => api<Profile>('/api/account/profile') })

export function useSaveProfile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (p: ProfileIn) => api<Profile>('/api/account/profile', { method: 'PUT', body: p }),
    // a posição e a escala mudam o cartão
    onSuccess: (p) => { qc.setQueryData(['profile'], p); qc.invalidateQueries({ queryKey: ['card'] }) },
  })
}

export const useSecurity = () => useQuery({ queryKey: ['security'], queryFn: () => api<SecurityInfo>('/api/account/security') })

export function useDeleteAccount() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (password: string) => api<void>('/api/account/delete', { method: 'POST', body: { password, confirm: 'APAGAR' } }),
    onSuccess: () => { qc.clear(); qc.setQueryData(['me'], null) },
  })
}

/** Descarrega o JSON com os dados da conta. */
export async function downloadExport() {
  const r = await fetch('/api/account/export', { credentials: 'same-origin' })
  if (!r.ok) throw new Error('Não foi possível exportar os dados.')
  const url = URL.createObjectURL(await r.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = 'calssist_os_meus_dados.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/**
 * Estimativa de calorias de um treino de futebol: MET × peso × horas.
 * MET 7 (futebol, treino geral), segundo o Compendium of Physical Activities.
 */
export const kcal = (weightKg: number, minutes: number) => Math.round(7 * weightKg * (minutes / 60))

/** Frequência cardíaca máxima estimada (Tanaka: 208 − 0,7 × idade). */
export const hrMax = (birthYear: number, now = new Date()) => Math.round(208 - 0.7 * (now.getFullYear() - birthYear))
