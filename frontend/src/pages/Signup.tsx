import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ErrorNote, Shell } from '../components'
import { useAuth } from '../auth'

export default function Signup() {
  const { signUp, busy, error, clearError } = useAuth()
  const navigate = useNavigate()
  const [validation, setValidation] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const fullName = String(form.get('full_name')).trim()
    const email = String(form.get('email')).trim()
    const password = String(form.get('password'))
    clearError()
    if (fullName.length < 2) {
      setValidation('Enter your full name.')
      return
    }
    if (!email) {
      setValidation('Enter your email address.')
      return
    }
    if (password.length < 8) {
      setValidation('Use a password with at least 8 characters.')
      return
    }
    setValidation('')
    try {
      await signUp(fullName, email, password)
      navigate('/onboarding', { replace: true })
    } catch {
      // The shared auth error message is rendered below.
    }
  }

  return (
    <Shell>
      <div className="auth-card">
        <h1>Create your account</h1>
        <p className="muted">A minute now, better picks from your very first visit.</p>
        <form onSubmit={submit} aria-busy={busy}>
          <fieldset disabled={busy} className="stack">
            <label htmlFor="signup-name">
              Full name
              <input id="signup-name" name="full_name" autoComplete="name" required />
            </label>
            <label htmlFor="signup-email">
              Email
              <input id="signup-email" name="email" type="email" autoComplete="email" required />
            </label>
            <label htmlFor="signup-password">
              Password <small>at least 8 characters</small>
              <input id="signup-password" name="password" type="password"
                     autoComplete="new-password" minLength={8} required />
            </label>
            <button className="button primary" type="submit">
              {busy ? 'Creating your account…' : 'Create Account'}
            </button>
          </fieldset>
          <ErrorNote message={validation || error} />
        </form>
        <p className="auth-switch">
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </div>
    </Shell>
  )
}
