import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { Navigate, Outlet, useNavigate } from 'react-router-dom'
import {
  api, errorMessage, getToken, setToken, setUnauthorizedHandler,
  type AccountProfile, type AccountUser,
} from './api'

interface AuthValue {
  user: AccountUser | null
  profile: AccountProfile | null
  bootstrapping: boolean
  busy: boolean
  error: string
  signIn: (email: string, password: string) => Promise<void>
  signUp: (fullName: string, email: string, password: string) => Promise<void>
  signOut: () => Promise<void>
  refreshProfile: () => Promise<AccountProfile | null>
  setProfile: (profile: AccountProfile | null) => void
  clearError: () => void
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate()
  const [user, setUser] = useState<AccountUser | null>(null)
  const [profile, setProfile] = useState<AccountProfile | null>(null)
  const [bootstrapping, setBootstrapping] = useState(Boolean(getToken()))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null)
      setProfile(null)
      navigate('/login')
    })
    return () => setUnauthorizedHandler(null)
  }, [navigate])

  const refreshProfile = useCallback(async () => {
    if (!getToken()) return null
    try {
      const next = await api.me()
      setUser(next.user)
      setProfile(next)
      return next
    } catch (failure) {
      if ((failure as { response?: { status?: number } }).response?.status === 401) {
        setUser(null)
        setProfile(null)
      }
      return null
    }
  }, [])

  useEffect(() => {
    void (async () => {
      if (getToken()) await refreshProfile()
      setBootstrapping(false)
    })()
  }, [refreshProfile])

  const adopt = useCallback((result: { token: string; user: AccountUser }) => {
    setToken(result.token)
    setUser(result.user)
  }, [])

  const signIn = useCallback(async (email: string, password: string) => {
    setBusy(true)
    setError('')
    try {
      adopt(await api.login({ email, password }))
      await refreshProfile()
    } catch (failure) {
      setError(errorMessage(failure))
      throw failure
    } finally {
      setBusy(false)
    }
  }, [adopt, refreshProfile])

  const signUp = useCallback(async (fullName: string, email: string, password: string) => {
    setBusy(true)
    setError('')
    try {
      adopt(await api.register({ full_name: fullName, email, password }))
      await refreshProfile()
    } catch (failure) {
      setError(errorMessage(failure))
      throw failure
    } finally {
      setBusy(false)
    }
  }, [adopt, refreshProfile])

  const signOut = useCallback(async () => {
    try {
      await api.logout()
    } catch {
      // A dead session still ends locally below.
    }
    setToken(null)
    setUser(null)
    setProfile(null)
    navigate('/')
  }, [navigate])

  const value = useMemo<AuthValue>(() => ({
    user, profile, bootstrapping, busy, error,
    signIn, signUp, signOut, refreshProfile, setProfile, clearError: () => setError(''),
  }), [user, profile, bootstrapping, busy, error, signIn, signUp, signOut, refreshProfile])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider.')
  return value
}

function BootNotice() {
  return <p className="muted boot-notice" role="status">Loading your account…</p>
}

/** Requires a signed-in account; otherwise sends the visitor to sign in. */
export function ProtectedRoute() {
  const { user, bootstrapping } = useAuth()
  if (bootstrapping) return <BootNotice />
  return user ? <Outlet /> : <Navigate to="/login" replace />
}

/** Sign-in and sign-up pages; an account already belongs in the dashboard. */
export function PublicOnlyRoute() {
  const { user, bootstrapping } = useAuth()
  if (bootstrapping) return <BootNotice />
  return user ? <Navigate to="/dashboard" replace /> : <Outlet />
}
