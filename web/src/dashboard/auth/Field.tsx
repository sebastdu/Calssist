import { useId, useState, type InputHTMLAttributes, type ReactNode } from 'react'

/**
 * Campo de formulário animado das páginas de entrada:
 * - etiqueta "flutuante" (está dentro do campo e sobe quando escreves ou entras nele)
 * - ícone à esquerda, linha verde que corre da esquerda para a direita ao entrar no campo
 * - campos de palavra-passe: botão com olho que abre/fecha e aviso de Caps Lock
 */

type Icon = 'mail' | 'lock' | 'user' | 'ticket'

const ICONS: Record<Icon, ReactNode> = {
  mail: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3.5 6.5 12 13l8.5-6.5" /></>,
  lock: <><rect x="4.5" y="10.5" width="15" height="10" rx="2" /><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" /><path d="M12 14.5v2.5" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 20c1.4-3.6 4.4-5.5 8-5.5s6.6 1.9 8 5.5" /></>,
  ticket: <><path d="M3 8.5V6h18v2.5a2.5 2.5 0 0 0 0 5V18H3v-4.5a2.5 2.5 0 0 0 0-5Z" /><path d="M14 6v12" strokeDasharray="2 2" /></>,
}

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'placeholder'> & {
  label: string
  icon: Icon
  hint?: ReactNode
  /** estado extra à direita (ex.: ✓ quando as palavras-passe coincidem) */
  ok?: boolean
}

export function Field({ label, icon, hint, ok, type = 'text', className = '', ...input }: Props) {
  const id = useId()
  const isPw = type === 'password'
  const [show, setShow] = useState(false)
  const [caps, setCaps] = useState(false)
  const hintId = hint || caps ? `${id}-h` : undefined
  const checkCaps = (e: React.KeyboardEvent<HTMLInputElement>) => setCaps(e.getModifierState?.('CapsLock') ?? false)

  return (
    <div className={`fld-wrap ${className}`}>
      <div className={`fld${ok ? ' fld-ok' : ''}${isPw ? ' fld-pw' : ''}`}>
        <svg className="fld-ic" viewBox="0 0 24 24" aria-hidden="true">{ICONS[icon]}</svg>
        <input
          id={id}
          {...input}
          type={isPw && show ? 'text' : type}
          placeholder=" "
          aria-describedby={hintId}
          onKeyUp={isPw ? checkCaps : input.onKeyUp}
          onKeyDown={isPw ? checkCaps : input.onKeyDown}
          onBlur={(e) => { if (isPw) setCaps(false); input.onBlur?.(e) }}
        />
        <label htmlFor={id} className="fld-lbl">{label}</label>
        <span className="fld-line" aria-hidden="true" />
        {ok && <svg className="fld-check" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5 10 17l9-10" /></svg>}
        {isPw && (
          <button
            type="button"
            className={`eye${show ? ' open' : ''}`}
            onClick={() => setShow((s) => !s)}
            aria-label={show ? 'Esconder palavra-passe' : 'Mostrar palavra-passe'}
            aria-pressed={show}
            title={show ? 'Esconder' : 'Mostrar'}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path className="eye-lid" d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" />
              <circle className="eye-pupil" cx="12" cy="12" r="3.2" />
              <path className="eye-slash" d="M4 4l16 16" pathLength={1} />
            </svg>
          </button>
        )}
      </div>
      {(hint || caps) && (
        <div id={hintId} className="fld-hint">
          {caps && <span className="caps" role="status">⇪ Caps Lock está ligado</span>}
          {hint}
        </div>
      )}
    </div>
  )
}

/** Botão principal com brilho a passar, seta que avança e "a carregar". */
export function SubmitButton({ pending, children, pendingText }: { pending: boolean; children: ReactNode; pendingText: string }) {
  return (
    <button className={`btn-go${pending ? ' busy' : ''}`} type="submit" disabled={pending} aria-busy={pending}>
      <span className="btn-txt">{pending ? pendingText : children}</span>
      {pending
        ? <span className="spin" aria-hidden="true" />
        : <svg className="btn-arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h15M13 6l6 6-6 6" /></svg>}
    </button>
  )
}
