import { Link } from 'react-router-dom'
import { Shell, stateCopy } from '../components'
import { useAuth } from '../auth'

export default function Dashboard() {
  const { user, profile } = useAuth()
  const copy = stateCopy(profile?.state)
  const firstName = user?.full_name.split(/\s+/)[0] ?? 'there'

  return (
    <Shell>
      <h1>Welcome back, {firstName}.</h1>

      <section className="status-card" aria-labelledby="status-heading">
        <h2 id="status-heading">{profile ? copy.title : 'Preparing your recommendations…'}</h2>
        <p className="muted">{profile ? copy.text : 'One moment while we load your account.'}</p>
        {profile?.state === 'new_user' && (
          <Link className="button primary" to="/onboarding">Set your preferences</Link>
        )}
      </section>

      <nav className="dashboard-grid" aria-label="Account sections">
        <Link className="dash-card" to="/recommend">
          <h3>Get My Recommendations</h3>
          <p className="muted">Books picked for you, ready in one click.</p>
        </Link>
        <Link className="dash-card" to="/catalog">
          <h3>Browse Books</h3>
          <p className="muted">Search the catalog and rate books (1-5 stars).</p>
        </Link>
        <Link className="dash-card" to="/history">
          <h3>My Reading History</h3>
          <p className="muted">
            {profile ? `${profile.history.length} book${profile.history.length === 1 ? '' : 's'} so far` : 'The books you’ve read and rated.'}
          </p>
        </Link>
        <Link className="dash-card" to="/profile">
          <h3>My Profile</h3>
          <p className="muted">Your account details and ratings.</p>
        </Link>
      </nav>
    </Shell>
  )
}
