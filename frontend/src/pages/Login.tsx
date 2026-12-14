import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ErrorNote, Shell } from '../components'
import { useAuth } from '../auth'

export default function Login() {
  const { signIn, busy, error, clearError } = useAuth()
  const navigate = useNavigate()
  const [validation, setValidation] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const email = String(form.get('email')).trim()
    const password = String(form.get('password'))
    clearError()
    if (!email || !password) {
      setValidation('Enter your email and password.')
      return
    }
    setValidation('')
    try {
      await signIn(email, password)
      navigate('/dashboard', { replace: true })
    } catch {
      // The shared auth error message is rendered below.
    }
  }

  return (
    <Shell>
      <div className="auth-card">
        <h1>Welcome back</h1>
        <p className="muted">Sign in to see your recommendations.</p>
        <form onSubmit={submit} aria-busy={busy}>
          <fieldset disabled={busy} className="stack">
            <label htmlFor="login-email">
              Email
              <input id="login-email" name="email" type="email" autoComplete="email" required />
            </label>
            <label htmlFor="login-password">
              Password
              <input id="login-password" name="password" type="password"
                     autoComplete="current-password" required />
            </label>
            <button className="button primary" type="submit">
              {busy ? 'Signing in…' : 'Sign In'}
            </button>
          </fieldset>
          <ErrorNote message={validation || error} />
        </form>
        <p className="auth-switch">
          New to BookWise? <Link to="/signup">Create an account</Link>
        </p>
      </div>
    </Shell>
  )
}
