import { Link, Navigate } from 'react-router-dom'
import { Shell } from '../components'
import { useAuth } from '../auth'

export default function Landing() {
  const { user, bootstrapping } = useAuth()
  if (bootstrapping) return <p className="muted boot-notice" role="status">Loading…</p>
  if (user) return <Navigate to="/dashboard" replace />

  return (
    <Shell>
      <section className="landing">
        <h1>Find your next great read.</h1>
        <p className="landing-intro">
          BookWise suggests books you’ll enjoy — from your reading history when you have one,
          and from your favourite authors and titles when you’re just getting started.
        </p>
        <div className="landing-actions">
          <Link className="button primary" to="/signup">Create Account</Link>
          <Link className="button secondary" to="/login">Sign In</Link>
        </div>
        <ul className="landing-points">
          <li>Personal picks that grow with every book you rate.</li>
          <li>Start with the authors you already love.</li>
          <li>Simple, private, and free to use.</li>
        </ul>
      </section>
    </Shell>
  )
}
