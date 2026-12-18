import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router'
import { useMe, useRegister } from './auth'
import { AuthShell, FormError } from './AuthShell'
import { Field, SubmitButton } from './Field'
import { ensureCsrf } from '../http'

const MIN = 12

export default function RegisterPage() {
  const [params] = useSearchParams()
  const me = useMe()
  const reg = useRegister()
  const nav = useNavigate()
  const [invite, setInvite] = useState(params.get('convite') ?? '')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [local, setLocal] = useState<string | null>(null)
  const [tries, setTries] = useState(0)

  useEffect(() => { void ensureCsrf() }, [])
  if (me.data) return <Navigate to="/" replace />

  const len = [...password].length
  const pct = Math.min(1, len / MIN)
  return (
    <AuthShell title="Criar conta" subtitle="Precisas do código de convite que recebeste." footer={<>Já tens conta? <Link to="/login">Entrar</Link></>}>
      <form
        className="auth-fields"
        onSubmit={(e) => {
          e.preventDefault()
          if (password !== confirm) { setLocal('As palavras-passe não são iguais.'); setTries((t) => t + 1); return }
          setLocal(null)
          reg.mutate({ invite, name, email, password }, { onSuccess: () => nav('/', { replace: true }), onError: () => setTries((t) => t + 1) })
        }}
      >
        <Field label="Código de convite" icon="ticket" className="mono" required autoComplete="off" spellCheck={false} maxLength={40} value={invite} onChange={(e) => setInvite(e.target.value)} />
        <Field label="Nome" icon="user" required autoComplete="name" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
        <Field label="Email" icon="mail" type="email" required autoComplete="email" maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} />
        <Field
          label="Palavra-passe" icon="lock" type="password" required autoComplete="new-password" minLength={MIN} maxLength={128}
          value={password} onChange={(e) => setPassword(e.target.value)} ok={len >= MIN}
          hint={
            <>
              <span className="meter" aria-hidden="true"><i style={{ transform: `scaleX(${pct})` }} className={len >= MIN ? 'full' : ''} /></span>
              <span className={len >= MIN ? 'good' : ''}>{len >= MIN ? `${len} caracteres` : `${len}/${MIN} caracteres`} · uma frase de 3 ou 4 palavras funciona bem</span>
            </>
          }
        />
        <Field label="Repetir palavra-passe" icon="lock" type="password" required autoComplete="new-password" maxLength={128} value={confirm} onChange={(e) => setConfirm(e.target.value)} ok={confirm.length > 0 && confirm === password} />
        <FormError key={tries} error={local ? new Error(local) : reg.error} />
        <SubmitButton pending={reg.isPending} pendingText="A criar…">Criar conta</SubmitButton>
      </form>
    </AuthShell>
  )
}
