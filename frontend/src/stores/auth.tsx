import { createContext, useContext, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { User } from '../types'

interface AuthState {
  user: User | null
  permissions: string[]
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => void
  isAdmin: boolean
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [permissions, setPermissions] = useState<string[]>([])
  const [loading, setLoading] = useState(true)

  const loadMe = async () => {
    if (!localStorage.getItem('pm_token')) {
      setLoading(false)
      return
    }
    try {
      const { data } = await api.get('/me')
      setUser(data.user)
      setPermissions(data.permissions)
    } catch {
      localStorage.removeItem('pm_token')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void loadMe() }, [])

  const login = async (email: string, password: string) => {
    const { data } = await api.post('/auth/login', { email, password })
    localStorage.setItem('pm_token', data.access_token)
    setUser(data.user)
    const me = await api.get('/me')
    setPermissions(me.data.permissions)
  }

  const logout = () => {
    void api.post('/auth/logout').catch(() => undefined)
    localStorage.removeItem('pm_token')
    setUser(null)
    setPermissions([])
  }

  const isAdmin = (user?.roles || []).some((r) => ['super_admin', 'ops_admin', 'readonly_ops'].includes(r))
  return <AuthContext.Provider value={{ user, permissions, loading, login, logout, isAdmin }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
