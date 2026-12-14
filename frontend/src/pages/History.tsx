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

export default function History() {
  const { profile, refreshProfile, setProfile } = useAuth()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [validation, setValidation] = useState('')
  const [notice, setNotice] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const isbn = String(form.get('isbn')).trim()
    const ratingValue = String(form.get('rating'))
    setError('')
    setNotice('')
    if (!isbn) {
      setValidation('Enter the ISBN printed on the book.')
      return
    }
    setValidation('')
    setBusy(true)
    try {
      if (ratingValue) {
        await api.addRating({ isbn, rating: Number(ratingValue) })
        setNotice('Rating saved — it’s now in your reading history.')
      } else {
        await api.addHistory(isbn)
        setNotice('Added to your reading history.')
      }
      const fresh = await refreshProfile()
      if (fresh) setProfile(fresh)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  const entries = profile?.history ?? []

  return (
    <Shell>
      <h1>My Reading History</h1>
      <p className="lede">Everything you’ve read and rated in one place.</p>

      <form className="recommend-form history-form" onSubmit={submit} aria-busy={busy}>
        <fieldset disabled={busy} className="rating-fields">
          <label htmlFor="history-isbn">
            Book ISBN
            <input id="history-isbn" name="isbn" placeholder="e.g. 0002005018"
                   maxLength={128} required />
          </label>
          <label htmlFor="history-rating">
            Your rating <small>optional</small>
            <select id="history-rating" name="rating" defaultValue="">
              <option value="">No rating yet</option>
              {[10, 9, 8, 7, 6, 5, 4, 3, 2, 1].map((value) => (
                <option key={value} value={value}>{value} / 10</option>
              ))}
            </select>
          </label>
          <button className="button primary" type="submit">
            {busy ? 'Saving…' : 'Add to my history'}
          </button>
        </fieldset>
        <ErrorNote message={validation || error} />
        {notice && !error && <p className="notice" role="status">{notice}</p>}
      </form>

      <section className="results" aria-labelledby="history-heading">
        <h2 id="history-heading">
          {entries.length} book{entries.length === 1 ? '' : 's'}
        </h2>
        {entries.length > 0 ? (
          <ul className="history-list">
            {entries.map((entry) => (
              <li className="history-row" key={`${entry.source}-${entry.isbn}`}>
                <div className="min-w-0">
                  <h3>{entry.title ?? 'Title unavailable'}</h3>
                  <p className="book-author">{entry.author ?? 'Author unavailable'}</p>
                  <p className="book-reason">
                    {formatDate(entry.added_at)}
                    {entry.source === 'bookcrossing' && ' · from your linked reading history'}
                  </p>
                </div>
                <div className="history-side">
                  {entry.rating !== null && <span className="rating-badge">{entry.rating} / 10</span>}
                  <small className="isbn">ISBN {entry.isbn}</small>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted" role="status">
            No books yet. Add your first book above — or rate one after you finish it.
          </p>
        )}
      </section>
    </Shell>
  )
}
