import { useSyncExternalStore } from 'react'
import type { ReplayController } from '../lib/replay'

/** Estado do replay para componentes que mostram números (placar, controlos, cursor da timeline). */
export const useReplay = (r: ReplayController) => useSyncExternalStore(r.subscribe, r.getSnapshot, r.getSnapshot)
