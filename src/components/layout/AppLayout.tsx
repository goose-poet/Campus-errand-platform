import type { ReactNode } from 'react'
import Topbar from './Topbar'

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <div className="app">
      <Topbar />
      {children}
    </div>
  )
}
