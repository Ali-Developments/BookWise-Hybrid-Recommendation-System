import { useEffect, useState, type FormEvent } from 'react'
import { api, errorMessage, type CatalogBook, type CatalogPage } from '../api'
import { ErrorNote, Shell } from '../components'
import { useAuth } from '../auth'

function StarPicker({ value, onChange, disabled }: { value: number; onChange: (v: number) => void; disabled?: boolean }) {
  const labels = ['1 star', '2 stars', '3 stars', '4 stars', '5 stars']
  return (
    <div className="star-picker compact" role="radiogroup" aria-label="Rate this book">
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          aria-label={labels[n - 1]}
          className={n <= value ? 'star on' : 'star'}
          disabled={disabled}
          onClick={() => onChange(n)}
        >
          ★
        </button>
      ))}
      <span className="muted small star-hint">{value > 0 ? `${value}/5` : ''}</span>
    </div>
  )
}

function CatalogCard({ book, onRated }: { book: CatalogBook; onRated: () => void }) {
  const [stars, setStars] = useState(0)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  async function submit() {
    if (stars < 1) { setErr('Select 1-5 stars first.'); return }
    setBusy(true); setErr(''); setMsg('')
    try {
      await api.addRating({ isbn: book.isbn, rating: stars })
      setMsg(`Saved ${stars}/5`)
      onRated()
    } catch (failure) {
      setErr(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className="catalog-card">
      {book.cover_url ? (
        <img className="catalog-cover" src={book.cover_url} alt="" loading="lazy" />
      ) : (
        <div className="catalog-cover placeholder" aria-hidden="true">No cover</div>
      )}
      <div className="catalog-main">
        <h3>{book.title || 'Untitled book'}</h3>
        <p className="book-author">{book.author || 'Unknown author'}</p>
        <p className="isbn">ISBN {book.isbn}{book.publication_year ? ` (${book.publication_year})` : ''}</p>
        {book.publisher && <p className="muted small">{book.publisher}</p>}
        <div className="catalog-rate">
          <StarPicker value={stars} onChange={setStars} disabled={busy} />
          <button className="button secondary small" type="button" onClick={() => void submit()} disabled={busy || stars < 1}>
            {busy ? 'Saving...' : 'Rate'}
          </button>
          {msg && <span className="notice small" role="status">{msg}</span>}
          {err && <span className="error small" role="alert">{err}</span>}
        </div>
      </div>
    </li>
  )
}

export default function Catalog() {
  const { refreshProfile, setProfile } = useAuth()
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<CatalogPage | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    api.catalog({ q: search || undefined, page, page_size: 12 })
      .then((res) => { if (!cancelled) setData(res) })
      .catch((e) => { if (!cancelled) setError(errorMessage(e)) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [search, page])

  function onSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPage(1)
    setSearch(q.trim())
  }

  async function onRated() {
    const fresh = await refreshProfile()
    if (fresh) setProfile(fresh)
  }

  return (
    <Shell>
      <h1>Browse Books</h1>
      <p className="muted">Explore the Book-Crossing catalog. Search by title or author, then rate books (1-5 stars) to save them to your history.</p>

      <form className="catalog-search status-card" onSubmit={onSearch} role="search">
        <label htmlFor="catalog-q">Search catalog</label>
        <div className="catalog-search-row">
          <input id="catalog-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Title, author, or ISBN" />
          <button className="button primary" type="submit">Search</button>
          {search && <button className="button secondary" type="button" onClick={() => { setQ(''); setSearch(''); setPage(1) }}>Clear</button>}
        </div>
      </form>

      {loading && <p className="muted" role="status">Loading books...</p>}
      <ErrorNote message={error} />

      {!loading && !error && data && (
        <>
          <p className="muted small" aria-live="polite">
            {data.total.toLocaleString()} books{data.query ? ` matching "${data.query}"` : ''} - page {data.page} of {data.total_pages}
          </p>
          {data.items.length === 0 ? (
            <p className="muted">No books found. Try a different title or author.</p>
          ) : (
            <ul className="catalog-grid">
              {data.items.map((book) => <CatalogCard key={book.isbn} book={book} onRated={onRated} />)}
            </ul>
          )}
          <div className="catalog-pager">
            <button className="button secondary" type="button" disabled={data.page <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))}>Previous</button>
            <span className="muted">Page {data.page} / {data.total_pages}</span>
            <button className="button secondary" type="button" disabled={data.page >= data.total_pages} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        </>
      )}
    </Shell>
  )
}
