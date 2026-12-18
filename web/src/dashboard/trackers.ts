/** Trackers emparelhados (GET/POST/PATCH/DELETE /api/trackers). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './http'

export interface TrackerInfo {
  id: string
  name: string
  hw: string | null
  fw: string | null
  paired_at: string
  last_seen_at: string | null
  revoked: boolean
}

export interface PairingCode {
  code: string
  expires_at: string
}

/** Lista dos trackers. Com `watch`, volta a pedir de 3 em 3 s (enquanto se espera pelo emparelhamento). */
export const useTrackers = (watch = false) =>
  useQuery({ queryKey: ['trackers'], queryFn: () => api<TrackerInfo[]>('/api/trackers'), refetchInterval: watch ? 3000 : false })

export const usePairingCode = () =>
  useMutation({ mutationFn: () => api<PairingCode>('/api/trackers/pairing-code', { method: 'POST' }) })

export function useRenameTracker() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) => api<TrackerInfo>(`/api/trackers/${id}`, { method: 'PATCH', body: { name } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['trackers'] }),
  })
}

export function useRevokeTracker() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`/api/trackers/${id}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['trackers'] }),
  })
}
