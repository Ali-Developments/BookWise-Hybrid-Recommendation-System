import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorMessage, type RecommendationBook } from '../api'
import { BookList, ErrorNote, Shell } from '../components'
import { useAuth } from '../auth'

export default function Onboarding() {
  const { profile, setProfile, refreshProfile } = useAuth()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [validation, setValidation] = useState('')
  const [books, setBooks] = useState<RecommendationBook[] | null>(null)

  const initialAuthor = profile?.preferences?.author ?? ''
  const initialTitle = profile?.preferences?.title_contains ?? ''

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const author = String(form.get('author')).trim()
    const title = String(form.get('title')).trim()
    setError('')
    if (!author && !title) {
      setValidation('Add at least an author or part of a title you enjoy.')
      return
    }
    setValidation('')
    setBusy(true)
    try {
      await api.savePreferences({ author: author || null, title_contains: title || null })
      const fresh = await refreshProfile()
      if (fresh) setProfile(fresh)
      const results = await api.myRecommendations(10)
      setBooks(results.items)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Shell>
      <h1>What do you like to read?</h1>
      <p className="lede">
        Tell us one or two things you enjoy. We’ll use them right away — and your
        recommendations will keep improving as you read more.
      </p>

      <form className="recommend-form onboarding-form" onSubmit={submit} aria-busy={busy}>
        <fieldset disabled={busy} className="knowledge-fields">
          <label htmlFor="onboarding-author">
            Favourite author <small>optional</small>
            <input id="onboarding-author" name="author" defaultValue={initialAuthor}
                   placeholder="e.g. Agatha Christie" maxLength={300} />
          </label>
          <label htmlFor="onboarding-title">
            Title you enjoyed <small>optional</small>
            <input id="onboarding-title" name="title" defaultValue={initialTitle}
                   placeholder="e.g. Murder on the Orient Express" maxLength={300} />
          </label>
        </fieldset>
        <div className="onboarding-actions">
          <button className="button primary" type="submit">
            {busy ? 'Finding books…' : 'Get Recommendations'}
          </button>
          <button className="button secondary" type="button" disabled={busy}
                  onClick={() => navigate('/dashboard')}>
            Skip for now
          </button>
        </div>
        <ErrorNote message={validation || error} />
      </form>

      {books && (
        <section className="results" aria-labelledby="onboarding-results">
          <h2 id="onboarding-results">Picked for you</h2>
          {books.length > 0 ? (
            <>
              <BookList books={books} />
              <p className="muted note">
                Enjoy these — they’ll get even more personal with every book you rate.
              </p>
            </>
          ) : (
            <p className="muted" role="status">
              No books matched those filters yet. Try a different author or title.
            </p>
          )}
          <button className="button secondary" type="button" onClick={() => navigate('/recommend')}>
            Go to my recommendations
          </button>
        </section>
      )}
    </Shell>
  )
}
