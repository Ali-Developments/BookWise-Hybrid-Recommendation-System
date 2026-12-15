import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api, type RecommendationBook, type UserState } from './api'
import { useAuth } from './auth'

export function BackendStatus() {
  const [status, setStatus] = useState<'checking' | 'ready' | 'offline'>('checking')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let next: number | undefined
    async function check() {
      try {
        const ready = await api.ready(controller.signal)
        if (!controller.signal.aborted) setStatus(ready ? 'ready' : 'offline')
      } catch {
        if (!controller.signal.aborted) setStatus('offline')
      }
      if (!controller.signal.aborted) next = window.setTimeout(check, 8000)
    }
    void check()
    return () => {
      controller.abort()
      window.clearTimeout(next)
    }
  }, [attempt])

  return (
    <div className="connection">
      <span className="status-pill" data-status={status} role="status">
        <span className="status-dot" />
        {status === 'ready' ? 'Connected' : status === 'checking' ? 'Checking…' : 'Offline'}
      </span>
      {status === 'offline' && (
        <button className="retry" type="button" onClick={() => setAttempt((n) => n + 1)}>
          Retry
        </button>
      )}
    </div>
  )
}

function explanation(book: RecommendationBook): string {
  if ('matched_constraints' in book) {
    const fields = book.matched_constraints.map((field) =>
      field === 'title phrase' ? 'title' : field === 'earliest year' || field === 'latest year' ? 'year' : field,
    )
    return fields.length ? `Matches your ${[...new Set(fields)].join(' and ')} filters.` : 'Matches your preferences.'
  }
  const content = book.contributing.find((item) => item.source === 'content' && item.explanation)
  if (content?.explanation) return content.explanation.split(' (cosine')[0] + '.'
  if (book.fallback_level || book.contributing.some((item) => item.source === 'popularity')) {
    return 'Popular with BookCrossing readers.'
  }
  if (book.contributing.some((item) => item.source === 'collaborative')) {
    return 'Based on ratings for books similar to ones in your history.'
  }
  if (book.contributing.some((item) => item.source === 'matrix_factorization')) {
    return 'Suggested from patterns in your ratings.'
  }
  return book.explanation
}

export function RecommendationCard({ book, position }: { book: RecommendationBook; position: number }) {
  return (
    <li className="book-card">
      <span className="rank" aria-label={`Rank ${'rank' in book ? book.rank : position}`}>
        {String('rank' in book ? book.rank : position).padStart(2, '0')}
      </span>
      <div className="min-w-0">
        <h3>{book.title ?? 'Title unavailable'}</h3>
        <p className="book-author">{book.author ?? 'Author unavailable'}</p>
        <p className="book-reason">{explanation(book)}</p>
      </div>
      <small className="isbn">ISBN {book.isbn}</small>
    </li>
  )
}

export function ErrorNote({ message }: { message: string }) {
  if (!message) return null
  return <p className="error" role="alert">{message}</p>
}

export function BookList({ books }: { books: RecommendationBook[] }) {
  return (
    <ol className="book-list">
      {books.map((book, index) => (
        <RecommendationCard key={book.isbn} book={book} position={index + 1} />
      ))}
    </ol>
  )
}

/** Friendly wording for account states; no model or dataset jargon. */
export function stateCopy(state: UserState | undefined): { title: string; text: string } {
  switch (state) {
    case 'existing_dataset_reader':
      return {
        title: 'Your reading history is linked',
        text: 'Recommendations are shaped by the books you have already read.',
      }
    case 'returning_user':
      return {
        title: 'Recommendations improve as you read',
        text: 'Rate a few books or add them to your history to make your picks more personal.',
      }
    default:
      return {
        title: 'Welcome — let’s set your taste',
        text: 'Tell us an author or a title you enjoy and we’ll take it from there.',
      }
  }
}

/** Shared page frame: brand header, connection state, account actions. */
export function Shell({ children }: { children: ReactNode }) {
  const { user, signOut } = useAuth()
  return (
    <>
      <header className="site-header">
        <div className="page-width flex min-w-0 flex-wrap items-center justify-between gap-3">
          <Link to={user ? '/dashboard' : '/'} className="brand">
            <span className="book-mark" aria-hidden="true" />BookWise — Smart Book Recommendations
          </Link>
          <div className="header-actions">
            <BackendStatus />
            {user && (
              <>
                <Link className="link-button" to="/catalog">Browse books</Link>
                <span className="header-user">{user.full_name}</span>
                <button className="link-button" type="button" onClick={() => void signOut()}>
                  Sign out
                </button>
              </>
            )}
          </div>
        </div>
      </header>
      <main className="page-width">{children}</main>
    </>
  )
}
