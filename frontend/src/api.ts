import axios from 'axios'

export interface HybridRequest {
  user_id?: number
  top_n: number
}

export interface KnowledgeRequest {
  user_id?: number
  top_n: number
  constraints: { author?: string; title_contains?: string }
}

export interface RatingRequest {
  user_id: number
  isbn: string
}

interface Book {
  isbn: string
  title: string | null
  author: string | null
}

interface Contribution {
  source: string
  rank: number
  score: number
  explanation: string | null
}

export interface HybridBook extends Book {
  score: number
  rank: number
  contributing: Contribution[]
  explanation: string
  fallback_level: 'popularity' | null
}

export interface KnowledgeBook extends Book {
  publisher: string | null
  publication_year: number | null
  preference_score: number
  matched_constraints: string[]
  matched_preferences: string[]
}

interface Results<T> {
  items: T[]
  reason: 'no_candidates' | null
}

export interface RatingResult extends RatingRequest {
  rating: number
  model: 'explicit_matrix_factorization'
}

export interface HybridResults extends Results<HybridBook> {
  scenario: string
  strategy: string
}

// ---------------------------------------------------------- account contracts
export interface AccountUser {
  id: number
  full_name: string
  email: string
  registered_at: string
}

export interface AuthResult {
  token: string
  user: AccountUser
}

export type UserState = 'new_user' | 'returning_user' | 'existing_dataset_reader'

export interface Preferences {
  author: string | null
  title_contains: string | null
}

export interface HistoryEntry {
  isbn: string
  title: string | null
  author: string | null
  added_at: string | null
  rating: number | null
  source: 'app' | 'bookcrossing'
}

export interface RatingEntry {
  isbn: string
  title: string | null
  author: string | null
  rating: number
  created_at: string
}

export interface CatalogBook {
  isbn: string
  title: string | null
  author: string | null
  cover_url: string | null
  publisher: string | null
  publication_year: number | null
}

export interface CatalogPage {
  items: CatalogBook[]
  page: number
  page_size: number
  total: number
  total_pages: number
  query: string | null
}

export interface AccountProfile {
  user: AccountUser
  state: UserState
  dataset_reader_id: number | null
  preferences: Preferences | null
  history: HistoryEntry[]
  ratings: RatingEntry[]
}

export interface RoutedResults {
  method: 'hybrid' | 'knowledge' | 'cold_start'
  state: UserState
  items: (HybridBook | KnowledgeBook)[]
  reason: 'no_candidates' | null
}

export type RecommendationBook = HybridBook | KnowledgeBook

interface ApiError {
  error?: { code: string; message: string }
}

const TOKEN_KEY = 'bookwise_token'

let token: string | null = localStorage.getItem(TOKEN_KEY)
let unauthorized: (() => void) | null = null

export function setToken(next: string | null) {
  token = next
  if (next) localStorage.setItem(TOKEN_KEY, next)
  else localStorage.removeItem(TOKEN_KEY)
}

export function getToken(): string | null {
  return token
}

/** Registered by the auth provider so a stale token redirects to sign-in. */
export function setUnauthorizedHandler(handler: (() => void) | null) {
  unauthorized = handler
}

const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/',
  timeout: 20_000,
})

client.interceptors.request.use((config) => {
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

client.interceptors.response.use(undefined, (error) => {
  const failure = axios.isAxiosError(error) ? (error.response?.data as ApiError | undefined) : undefined
  if (error.response?.status === 401 && failure?.error?.code === 'not_authenticated' && token) {
    setToken(null)
    unauthorized?.()
  }
  return Promise.reject(error)
})

export const api = {
  async ready(signal: AbortSignal) {
    const { data } = await client.get<{ status: 'ready' }>('/health/ready', { signal, timeout: 4000 })
    return data.status === 'ready'
  },
  // Existing recommendation and prediction contracts (unchanged).
  async catalog(params: { q?: string; page?: number; page_size?: number }) {
    return (await client.get<CatalogPage>('/api/v1/catalog/books', { params })).data
  },
  async hybrid(payload: HybridRequest) {
    return (await client.post<HybridResults>('/api/v1/recommendations/hybrid', payload)).data
  },
  async knowledge(payload: KnowledgeRequest) {
    return (await client.post<Results<KnowledgeBook>>('/api/v1/recommendations/knowledge-based', payload)).data
  },
  async rating(payload: RatingRequest) {
    return (await client.post<RatingResult>('/api/v1/predictions/rating', payload)).data
  },
  // Accounts and account-scoped activity.
  async register(payload: { full_name: string; email: string; password: string }) {
    return (await client.post<AuthResult>('/api/v1/auth/register', payload)).data
  },
  async login(payload: { email: string; password: string }) {
    return (await client.post<AuthResult>('/api/v1/auth/login', payload)).data
  },
  async logout() {
    return (await client.post<{ status: 'ok' }>('/api/v1/auth/logout')).data
  },
  async me() {
    return (await client.get<AccountProfile>('/api/v1/auth/me')).data
  },
  async savePreferences(payload: { author?: string | null; title_contains?: string | null }) {
    return (await client.put<{ preferences: Preferences; state: UserState }>(
      '/api/v1/users/me/preferences', payload,
    )).data
  },
  async linkReader(readerId: number) {
    return (await client.post<{ dataset_reader_id: number; state: UserState }>(
      '/api/v1/users/me/reader-link', { reader_id: readerId },
    )).data
  },
  async addHistory(isbn: string) {
    return (await client.post<HistoryEntry>('/api/v1/users/me/history', { isbn })).data
  },
  async addRating(payload: { isbn: string; rating: number }) {
    return (await client.post<RatingEntry>('/api/v1/users/me/ratings', payload)).data
  },
  async myRecommendations(topN = 10) {
    return (await client.post<RoutedResults>('/api/v1/users/me/recommendations', { top_n: topN })).data
  },
}

export function errorMessage(error: unknown): string {
  if (!axios.isAxiosError<ApiError>(error)) return 'Something went wrong. Please try again.'
  switch (error.response?.data?.error?.code) {
    case 'email_taken': return 'An account with this email already exists. Try signing in instead.'
    case 'invalid_credentials': return 'That email and password combination is not correct.'
    case 'not_authenticated': return 'Please sign in to continue.'
    case 'unknown_user': return 'Reader ID not found. Check the number and try again.'
    case 'unknown_isbn': return 'That ISBN is not in the catalog.'
    case 'unknown_reader': return 'That reading-history ID does not exist.'
    case 'unusable_reader': return 'That reading history has no usable books yet.'
    case 'reader_linked': return 'That reading history is already linked to another account.'
    case 'rating_unavailable': return 'There is not enough rating information for this reader and book.'
    case 'prediction_disabled': return 'Rating predictions are currently unavailable.'
    case 'invalid_request': return 'Check the fields and try again.'
    case 'not_ready': return 'The recommendation service is starting. Try again shortly.'
    default:
      if (!error.response) return 'Could not connect to the recommendation service. Please try again.'
      return 'The recommendation service could not finish this request. Please try again.'
  }
}
