import { useState, type FormEvent } from 'react'
import { api, errorMessage } from '../api'
import { ErrorNote, Shell } from '../components'
import { useAuth } from '../auth'

function formatDate(value: string | null): string {
  if (!value) return 'Added earlier'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Added earlier'
    : `Added ${date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })}`
}

function StarPicker({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const labels = ['1 star', '2 stars', '3 stars', '4 stars', '5 stars']
  return (
    <div className="star-picker" role="radiogroup" aria-label="Your rating">
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          aria-label={labels[n - 1]}
          className={n <= value ? 'star on' : 'star'}
          onClick={() => onChange(n)}
        >
          {'\u2605'}
        </button>
      ))}
      <span className="muted small star-hint">{value > 0 ? `${value} / 5` : 'Select 1-5 stars'}</span>
    </div>
  )
}

export default function History() {
  const { profile, refreshProfile, setProfile } = useAuth()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [validation, setValidation] = useState('')
  const [notice, setNotice] = useState('')
  const [stars, setStars] = useState(0)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formEl = event.currentTarget
    const form = new FormData(formEl)
    const isbn = String(form.get('isbn')).trim()
    setError('')
    setNotice('')
    if (!isbn) {
      setValidation('Enter the ISBN printed on the book.')
      return
    }
    setValidation('')
    setBusy(true)
    try {
      if (stars > 0) {
        await api.addRating({ isbn, rating: stars })
        setNotice('Rating saved. You can find it in My Profile.')
      } else {
        await api.addHistory(isbn)
        setNotice('Book added to your reading history.')
      }
      formEl.reset()
      setStars(0)
      const fresh = await refreshProfile()
      if (fresh) setProfile(fresh)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  const history = profile?.history ?? []

  return (
    <Shell>
      <h1>My Reading History</h1>
      <p className="muted">Books you have read and rated. This helps us recommend more for you.</p>

      <form className="history-form status-card" onSubmit={submit} aria-busy={busy}>
        <h2>Add a book you have read</h2>
        <fieldset disabled={busy} className="rating-fields">
          <label htmlFor="history-isbn">
            ISBN
            <input id="history-isbn" name="isbn" placeholder="e.g. 0446310786" required />
          </label>
          <div>
            <span className="field-label">Your rating <small>(optional)</small></span>
            <StarPicker value={stars} onChange={setStars} />
          </div>
          <button className="button primary" type="submit">
            {busy ? 'Saving...' : stars > 0 ? 'Save rating' : 'Add book'}
          </button>
        </fieldset>
        <ErrorNote message={validation || error} />
        {notice && !error && <p className="notice" role="status">{notice}</p>}
      </form>

      <section aria-labelledby="history-heading">
        <h2 id="history-heading">Books you have read</h2>
        {history.length === 0 ? (
          <p className="muted">No books yet. Add one above when you have finished reading it.</p>
        ) : (
          <ul className="history-list">
            {history.map((entry) => (
              <li key={`${entry.source}-${entry.isbn}`} className="history-item">
                <div className="history-main">
                  <p className="history-title">{entry.title || 'Book record'}</p>
                  <p className="book-author">{entry.author || 'Unknown author'}</p>
                  <p className="isbn">ISBN {entry.isbn}</p>
                </div>
                <div className="history-meta">
                  {entry.rating != null && (
                    <span className="rating-chip" aria-label={`Your rating: ${entry.rating} out of 5 stars`}>
                      {'\u2605'.repeat(entry.rating)}{'\u2606'.repeat(5 - entry.rating)} <span className="muted">{entry.rating}/5</span>
                    </span>
                  )}
                  <span className="muted small">{formatDate(entry.added_at)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </Shell>
  )
}
