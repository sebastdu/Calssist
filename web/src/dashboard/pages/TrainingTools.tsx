import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, type TrainingItem } from '../api'
import type { Phase } from '../../lib/types'
import { FormError } from '../auth/AuthShell'

const mins = (s: number) => Math.round(s / 60)

/**
 * Por baixo do campo: marcar onde foi a peladinha (conta para a Resistência do cartão)
 * e, se o tracker falhou a meio, ver as partes juntadas e separá-las.
 */
export function TrainingTools({ t, phases, end }: { t: TrainingItem; phases: Phase[]; end: number }) {
  const qc = useQueryClient()
  const pel = phases.find((p) => p.kind === 'peladinha')
  const total = mins(end)
  // sem sugestão: um palpite errado (ex.: apanhar os alongamentos) estragava a Resistência
  const [a, setA] = useState(pel ? String(mins(pel.a)) : '')
  const [b, setB] = useState(pel ? String(mins(pel.b)) : '')
  const refresh = () => Promise.all(['trainings', 'card', 'session'].map((k) => qc.invalidateQueries({ queryKey: [k] })))
  const save = useMutation({ mutationFn: (body: Parameters<typeof api.patchTraining>[1]) => api.patchTraining(t.id, body), onSuccess: refresh })
  const split = useMutation({ mutationFn: api.splitTraining, onSuccess: refresh })

  const na = Number(a), nb = Number(b)
  const valid = a !== '' && b !== '' && na >= 0 && nb <= total && nb - na >= 5
  const len = nb - na

  return (
    <div className="tools">
      <form className="tools-pel" onSubmit={(e) => { e.preventDefault(); if (valid) save.mutate({ peladinha: { start_s: na * 60, end_s: Math.min(nb * 60, Math.floor(end)) } }) }}>
        <b>★ Peladinha</b>
        <label>dos <input inputMode="numeric" value={a} onChange={(e) => setA(e.target.value.replace(/\D/g, ''))} aria-label="Início da peladinha (minuto)" placeholder="35" />'</label>
        <label>aos <input inputMode="numeric" value={b} onChange={(e) => setB(e.target.value.replace(/\D/g, ''))} aria-label="Fim da peladinha (minuto)" placeholder="65" />'</label>
        <button className="play" type="submit" disabled={!valid || save.isPending}>{pel ? 'Atualizar' : 'Marcar'}</button>
        {pel && <button type="button" className="ghost-btn" disabled={save.isPending} onClick={() => save.mutate({ peladinha: null })}>Tirar</button>}
        <span className="note">
          {a === '' && b === '' ? 'Escreve em que minutos foi a peladinha (vê na faixa de intensidade acima). Não incluas os alongamentos do fim.'
            : !valid ? `Entre 0' e ${total}', com pelo menos 5 min.`
            : len < 20 ? 'Fica marcada, mas só conta para a Resistência com 20 min ou mais.'
            : 'Conta para a Resistência do cartão (2.ª metade comparada com a 1.ª).'}
        </span>
        <FormError error={save.error} />
      </form>

      {t.parts && t.parts.length > 1 && (
        <div className="tools-parts">
          <b>Treino juntado</b>
          <span className="note">O tracker parou a meio e gravou {t.parts.length} sessões. Contam como um treino só (a pausa não conta como tempo de treino).</span>
          <ul>
            {t.parts.slice(1).map((p) => (
              <li key={p.training_id}>
                <span>Parte {t.parts!.indexOf(p) + 1} · a partir do minuto {mins(p.offset_s)}{p.pause_s != null ? ` · pausa de ${Math.max(1, mins(p.pause_s))} min` : ''}</span>
                <button type="button" className="ghost-btn" disabled={split.isPending} onClick={() => split.mutate(p.training_id)}>Separar</button>
              </li>
            ))}
          </ul>
          <FormError error={split.error} />
        </div>
      )}
    </div>
  )
}
