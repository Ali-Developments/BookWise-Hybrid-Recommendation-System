import { useCallback, useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { api, errorMessage, type RecommendationBook, type RoutedResults } from '../api'
import { BookList, ErrorNote, Shell } from '../components'
import { useAuth } from '../auth'

const METHOD_COPY: Record<RoutedResults['method'], string> = {
  hybrid: "Picked from books like the ones you've read",
  knowledge: 'Based on the preferences you saved',
  cold_start: 'Popular with readers right now',
}

export default function Recommend() {
  const { profile, refreshProfile, setProfile } = useAuth()
  const [result, setResult] = useState<RoutedResults | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setBusy(true)
    setError('')
    try {
      const routed = await api.myRecommendations(10)
      setResult(routed)
      const fresh = await refreshProfile()
      if (fresh) setProfile(fresh)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }, [refreshProfile, setProfile])

  useEffect(() => {
    if (profile && profile.state !== 'new_user' && !result && !busy) void load()
    // Only trigger once per profile state; load handles its own refresh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile?.state])

  // New accounts always start with onboarding so their first picks use a
  // real preference instead of a blank profile.
  if (profile?.state === 'new_user') return <Navigate to="/onboarding" replace />

  const books: RecommendationBook[] = result?.items ?? []

  return (
    <Shell>
      <h1>Your recommendations</h1>
      {profile && (
        <p className="lede">
          {profile.state === 'existing_dataset_reader'
            ? 'Shaped by the reading history linked to your account.'
            : profile.state === 'returning_user'
              ? "Based on what you've told us so far - it improves with every book you add."
              : 'One moment while we prepare your picks.'}
        </p>
      )}

      <div className="recommend-toolbar">
        <button className="button primary" type="button" disabled={busy} onClick={() => void load()}>
          {busy ? 'Finding books...' : 'Get My Recommendations'}
        </button>
      </div>
      <ErrorNote message={error} />

      {busy && !books.length && <p className="muted" role="status">Looking through the catalog...</p>}

      {!busy && !error && result && (
        <section className="results" aria-labelledby="results-heading">
          <h2 id="results-heading">{METHOD_COPY[result.method]}</h2>
          {books.length > 0 ? (
            <BookList books={books} />
          ) : (
            <p className="muted" role="status">
              Nothing matched just yet. Add a preference or read a few more books and try again.
            </p>
          )}
        </section>
      )}

      {!busy && !error && !result && books.length === 0 && (
        <p className="muted" role="status">Preparing your first recommendations...</p>
      )}
    </Shell>
  )
}
