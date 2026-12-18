import { useEffect, useState } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router'
import { safeNext, useLogin, useMe } from './auth'
import { AuthShell, FormError } from './AuthShell'
import { Field, SubmitButton } from './Field'
import { ensureCsrf } from '../http'

export default function LoginPage() {
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const me = useMe()
  const login = useLogin()
  const nav = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [tries, setTries] = useState(0)

  useEffect(() => { void ensureCsrf() }, [])

  if (me.data) return <Navigate to={next} replace />

  return (
    <AuthShell title="Entrar" subtitle="Os teus treinos, o replay e a evolução." footer={<>Não tens conta? O registo só é possível com um convite.</>}>
      <form
        className="auth-fields"
        onSubmit={(e) => {
          e.preventDefault()
          login.mutate({ email, password }, { onSuccess: () => nav(next, { replace: true }), onError: () => setTries((t) => t + 1) })
        }}
      >
        <Field label="Email" icon="mail" type="email" autoComplete="username" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
        <Field label="Palavra-passe" icon="lock" type="password" autoComplete="current-password" required maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} />
        <FormError key={tries} error={login.error} />
        <SubmitButton pending={login.isPending} pendingText="A entrar…">Entrar</SubmitButton>
      </form>
    </AuthShell>
  )
}
