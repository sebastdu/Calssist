import { useQuery } from '@tanstack/react-query'
import { api } from './api'

export const useTrainings = () => useQuery({ queryKey: ['trainings'], queryFn: api.getTrainings })
export const useSession = (id: string) => useQuery({ queryKey: ['session', id], queryFn: () => api.getSession(id) })
/** como useSession, mas sem pedido quando não há id */
export const useMaybeSession = (id?: string) => useQuery({ queryKey: ['session', id], queryFn: () => api.getSession(id!), enabled: !!id })
export const useCard = () => useQuery({ queryKey: ['card'], queryFn: api.getCard })
