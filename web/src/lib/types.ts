/** Uma amostra do GPS (5 Hz). x,y em metros no referencial do campo (105 × 68). v em km/h. */
export interface Sample {
  t: number
  x: number
  y: number
  v: number
}

export interface Phase {
  name: string
  /** início e fim em segundos */
  a: number
  b: number
  desc: string
  /** 'peladinha' = jogo no fim do treino; só estas fases contam para a posição do cartão */
  kind?: 'peladinha'
  /** sentido do ataque nesta fase: 1 = para x crescente, -1 = para x decrescente */
  attack?: 1 | -1
}

/** Um treino já processado: amostras + métricas acumuladas por índice (o que a API vai devolver). */
export interface Session {
  hz: number
  samples: Sample[]
  /** velocidade suavizada (média de 1 s) */
  smooth: Float32Array
  /** distância acumulada em metros */
  dist: Float32Array
  /** velocidade máxima até ao índice */
  vmax: Float32Array
  /** número de sprints até ao índice */
  sprints: Uint16Array
  /** segundos ativos (> 3 km/h) até ao índice */
  active: Float32Array
  phases: Phase[]
}

export interface TrainingSummary {
  day: string
  km: number
  vmax: number
}
