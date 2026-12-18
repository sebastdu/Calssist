/** Zonas de velocidade (km/h): os mesmos limites da API (backend/app/metrics.py). */
export const ZONE_COLORS = ['#6f9a8a', '#1EE89D', '#ffc83d', '#ff5a4e'] as const
export const ZONE_NAMES = ['andar', 'trote', 'corrida', 'sprint'] as const
export const ZONE_LIMITS = [7.2, 14.4, 19.8] as const
/** "Sprint" no site = esforço acima de 19,8 km/h durante pelo menos 1 s (na API: hsr_efforts) */
export const SPRINT_KMH = 19.8

export const zone = (v: number) => (v < 7.2 ? 0 : v < 14.4 ? 1 : v < 19.8 ? 2 : 3)
