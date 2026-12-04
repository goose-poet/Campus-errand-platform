import type { ReactNode } from 'react'
import { useAuth } from '../../contexts/AuthContext'

export default function AuthGuard({ children }: { children: ReactNode }) {
  const { session } = useAuth()
  if (!session) {
    location.replace('/login')
    return null
  }
  return <>{children}</>
}
