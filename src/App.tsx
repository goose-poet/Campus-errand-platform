import type { ReactNode } from 'react'
import { AuthProvider, useAuth } from './contexts/AuthContext'
import { ToastProvider } from './components/common/Toast'
import AppLayout from './components/layout/AppLayout'
import LoginPage from './pages/LoginPage'
import TaskBoardPage from './pages/TaskBoardPage'
import TaskCreatePage from './pages/TaskCreatePage'
import TaskDetailPage from './pages/TaskDetailPage'
import MyPage from './pages/MyPage'
import WalletPage from './pages/WalletPage'
import AdminPage from './pages/AdminPage'

// 无路由库：按 location.hash 派发（GitHub Pages 子路径下用 hash 路由避免刷新 404）。
function Router() {
  const { session } = useAuth()
  if (!session) return <LoginPage />

  const path = location.hash.replace(/^#/, '') || '/'
  const taskMatch = path.match(/^\/tasks\/(\d+)\/?$/)

  let page: ReactNode
  if (taskMatch) page = <TaskDetailPage taskId={Number(taskMatch[1])} />
  else if (path === '/tasks/new') page = <TaskCreatePage />
  else if (path === '/my') page = <MyPage />
  else if (path === '/wallet') page = <WalletPage />
  else if (path === '/admin')
    page = session.user.role === 'admin' ? <AdminPage /> : <p className="alert">无访问权限</p>
  else page = <TaskBoardPage />

  return <AppLayout>{page}</AppLayout>
}

export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <Router />
      </ToastProvider>
    </AuthProvider>
  )
}
