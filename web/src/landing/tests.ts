/**
 * Testes reais do protótipo, mostrados na landing (secção "Testes").
 * Para acrescentar um teste novo, junta uma entrada aqui; o mais recente primeiro.
 * estado: 'ok' = dentro do esperado · 'atencao' = funcionou com limitações
 */
export interface TestResult {
  date: string          // dd/mm/aaaa
  test: string
  result: string
  note: string
  state: 'ok' | 'atencao'
}

export const TESTS: TestResult[] = [
  {
    date: '16/12/2026', test: 'Precisão do GPS', state: 'ok',
    result: 'Variação de 2–5 m nos testes em campo',
    note: 'Normal num GPS que usa apenas a banda L1.',
  },
  {
    date: '16/12/2026', test: 'Distância', state: 'ok',
    result: '3 voltas ao campo: 858 m, num perímetro de 305 m',
    note: 'Bate certo, com os cantos cortados.',
  },
  {
    date: '16/12/2026', test: 'Envio pelo hotspot', state: 'atencao',
    result: '3 tentativas, 2 com sucesso',
    note: 'Falha provável por sinal fraco (telemóvel no bolso ou longe). Os dados ficaram guardados no tracker e foram enviados depois, sem perdas.',
  },
]
