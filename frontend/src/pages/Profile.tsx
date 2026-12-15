import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, errorMessage, type RatingResult } from '../api'
import { ErrorNote, Shell, stateCopy } from '../components'
import { useAuth } from '../auth'

function formatDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(undefined, { year: 'numeric', month: 'long', day: 'numeric' })
}

export default function Profile() {
  const { user, profile, refreshProfile, setProfile, signOut } = useAuth()
  const [linkBusy, setLinkBusy] = useState(false)
  const [linkError, setLinkError] = useState('')
  const [linkNotice, setLinkNotice] = useState('')
  const [prediction, setPrediction] = useState<RatingResult | null>(null)
  const [predictBusy, setPredictBusy] = useState(false)
  const [predictError, setPredictError] = useState('')

  const copy = stateCopy(profile?.state)
  const linked = Boolean(profile?.dataset_reader_id)

  async function link(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const readerId = Number(String(new FormData(event.currentTarget).get('reader_id')).trim())
    setLinkError('')
    setLinkNotice('')
    if (!Number.isInteger(readerId) || readerId < 1) {
      setLinkError('Enter the reading-history ID as a whole number.')
      return
    }
    setLinkBusy(true)
    try {
      await api.linkReader(readerId)
      const fresh = await refreshProfile()
      if (fresh) setProfile(fresh)
      setLinkNotice('Your reading history is now linked.')
    } catch (failure) {
      setLinkError(errorMessage(failure))
    } finally {
      setLinkBusy(false)
    }
  }

  async function predict(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const isbn = String(new FormData(event.currentTarget).get('predict_isbn')).trim()
    setPredictError('')
    setPrediction(null)
    if (!isbn || !profile?.dataset_reader_id) return
    setPredictBusy(true)
    try {
      setPrediction(await api.rating({ user_id: profile.dataset_reader_id, isbn }))
    } catch (failure) {
      setPredictError(errorMessage(failure))
    } finally {
      setPredictBusy(false)
    }
  }

  const ratings = profile?.ratings ?? []

  return (
    <Shell>
      <h1>My Profile</h1>

      <section className="profile-grid" aria-label="Account details">
        <div className="status-card">
          <h2>{user?.full_name}</h2>
          <dl className="detail-list">
            <div><dt>Email</dt><dd>{user?.email}</dd></div>
            <div><dt>Member since</dt><dd>{user ? formatDate(user.registered_at) : '—'}</dd></div>
            <div><dt>Status</dt><dd>{profile ? copy.title : 'Loading…'}</dd></div>
            <div>
              <dt>Reading history</dt>
              <dd>{linked ? 'Linked to your account' : 'Not linked yet'}</dd>
            </div>
          </dl>
          <p className="muted">{profile ? copy.text : ''}</p>
        </div>

        <div className="status-card">
          <h2>Your preferences</h2>
          {profile?.preferences ? (
            <dl className="detail-list">
              {profile.preferences.author && (
                <div><dt>Favourite author</dt><dd>{profile.preferences.author}</dd></div>
              )}
              {profile.preferences.title_contains && (
                <div><dt>Title you enjoyed</dt><dd>{profile.preferences.title_contains}</dd></div>
              )}
            </dl>
          ) : (
            <p className="muted">No preferences saved yet.</p>
          )}
          <Link className="button secondary" to="/onboarding">Edit preferences</Link>
        </div>
      </section>

      {!linked && (
        <section className="status-card" aria-labelledby="link-heading">
          <h2 id="link-heading">Already read on BookCrossing?</h2>
          <p className="muted">
            If you have a BookCrossing reading-history ID, link it once and your past
            reading will shape your recommendations. This is optional — you can skip it.
          </p>
          <form onSubmit={link} aria-busy={linkBusy}>
            <fieldset disabled={linkBusy} className="rating-fields">
              <label htmlFor="link-reader">
                Reading-history ID
                <input id="link-reader" name="reader_id" inputMode="numeric"
                       placeholder="e.g. 8" required />
              </label>
              <button className="button secondary" type="submit">
                {linkBusy ? 'Checking…' : 'Link my history'}
              </button>
            </fieldset>
            <ErrorNote message={linkError} />
            {linkNotice && !linkError && <p className="notice" role="status">{linkNotice}</p>}
          </form>
        </section>
      )}

      <section className="results" aria-labelledby="ratings-heading">
        <h2 id="ratings-heading">Ratings you've submitted</h2>
        {ratings.length > 0 ? (
          <ul className="history-list">
            {ratings.map((entry) => (
              <li className="history-row" key={entry.isbn}>
                <div className="min-w-0">
                  <h3>{entry.title ?? 'Title unavailable'}</h3>
                  <p className="book-author">{entry.author ?? 'Author unavailable'}</p>
                </div>
                <div className="history-side">
                  <span className="rating-badge" aria-label={`Your rating ${entry.rating} out of 5 stars`}>{'\u2605'.repeat(entry.rating)}{'\u2606'.repeat(5-entry.rating)} {entry.rating}/5</span>
                  <small className="isbn">ISBN {entry.isbn}</small>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted" role="status">
            You haven't rated any books yet — add one from your reading history.
          </p>
        )}
      </section>

      {linked && profile?.dataset_reader_id && (
        <section className="status-card" aria-labelledby="predict-heading">
          <h2 id="predict-heading">Preview a model score</h2>
          <p className="muted">See the internal 1-10 model estimate for a book (not a 1-5 star review).</p>
          <form onSubmit={predict} aria-busy={predictBusy}>
            <fieldset disabled={predictBusy} className="rating-fields">
              <label htmlFor="predict-isbn">
                ISBN
                <input id="predict-isbn" name="predict_isbn" placeholder="e.g. 0002005018"
                       maxLength={128} required />
              </label>
              <button className="button secondary" type="submit">
                {predictBusy ? 'Predicting…' : 'Predict rating'}
              </button>
            </fieldset>
            <ErrorNote message={predictError} />
            {prediction && !predictError && (
              <p role="status" className="prediction-result">
                <strong>{prediction.rating.toFixed(2)} / 10</strong> Internal model estimate (not a 1-5 star review)
              </p>
            )}
          </form>
        </section>
      )}

      <div className="profile-actions">
        <button className="button secondary" type="button" onClick={() => void signOut()}>
          Sign out
        </button>
      </div>
    </Shell>
  )
}
