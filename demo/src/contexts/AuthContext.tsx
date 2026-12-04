import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import type { Session } from '../types'
import { login as apiLogin, logout as apiLogout } from '../services/api'
import { DEMO_USERS, setMockUserId } from '../mock/mockApi'

const KEY = 'campus-errand.session'

function savedSession(): Session | null {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) || 'null') as Session | null
    return s?.user?.id && s.token ? s : null
  } catch {
    return null
  }
}

interface AuthContextValue {
  session: Session | null
  login: (username: string, password: string) => Promise<void>
  logout: () => Promise<void>
  switchDemo: (userId: number) => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(savedSession)

  useEffect(() => {
    const onExpired = () => {
      localStorage.removeItem(KEY)
      setSession(null)
    }
    window.addEventListener('session-expired', onExpired)
    return () => window.removeEventListener('session-expired', onExpired)
  }, [])

  const value = useMemo<AuthContextValue>(() => {
    const apply = (s: Session | null) => {
      if (s) {
        localStorage.setItem(KEY, JSON.stringify(s))
        setMockUserId(s.user.id)
      } else {
        localStorage.removeItem(KEY)
      }
      setSession(s)
    }
    return {
      session,
      login: async (username, password) => {
        const next = await apiLogin(username, password)
        apply(next)
      },
      logout: async () => {
        if (session) {
          try {
            await apiLogout(session.token)
          } catch {
            // 忽略登出失败，仍清理本地态
          }
        }
        apply(null)
      },
      switchDemo: (userId) => {
        const user = DEMO_USERS.find((u) => u.id === userId)
        if (user) apply({ user, token: 'demo-token' })
      },
    }
  }, [session])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
