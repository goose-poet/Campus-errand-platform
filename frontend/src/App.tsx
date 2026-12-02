import { useEffect, useState } from 'react'
import TaskDetailPage from './pages/TaskDetailPage'
import { login, logout } from './services/api'
import type { Session } from './types'

const KEY = 'campus-errand.session'
function savedSession(): Session | null {
  try {
    const session = JSON.parse(localStorage.getItem(KEY) || 'null')
    return session?.user?.id && session.token ? session : null
  } catch { return null }
}
export default function App() {
  const [session, setSession] = useState(savedSession)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const taskId = Number(location.pathname.match(/^\/tasks\/(\d+)\/?$/)?.[1])
  function clear() { localStorage.removeItem(KEY); setSession(null) }
  useEffect(() => {
    window.addEventListener('session-expired', clear)
    return () => window.removeEventListener('session-expired', clear)
  }, [])
  return <main>
    <nav><a href="/">校园跑腿</a>{session && <span>{session.user.username}　<button disabled={busy}
      onClick={async () => {
        setBusy(true)
        try { await logout(session.token); clear(); setError('') }
        catch (e) { setError(e instanceof Error ? e.message : '退出失败') }
        finally { setBusy(false) }
      }}>退出</button></span>}</nav>
    {error && <p role="alert">{error}</p>}
    {!session ? <section><h1>登录</h1><form onSubmit={async event => {
      event.preventDefault()
      const fields = new FormData(event.currentTarget)
      setBusy(true)
      setError('')
      try {
        const next = await login(String(fields.get('username')), String(fields.get('password')))
        localStorage.setItem(KEY, JSON.stringify(next))
        setSession(next)
      } catch (e) { setError(e instanceof Error ? e.message : '登录失败') }
      finally { setBusy(false) }
    }}>
      <label>用户名<input name="username" autoComplete="username" required/></label>
      <label>密码<input type="password" name="password" autoComplete="current-password" required/></label>
      <button disabled={busy}>登录</button>
    </form></section> : taskId > 0 ?
      <TaskDetailPage key={session.user.id+'-'+taskId} taskId={taskId} session={session}/> :
      <section><h1>查看订单</h1><form onSubmit={event => {
        event.preventDefault()
        location.assign('/tasks/' + Number(new FormData(event.currentTarget).get('id')))
      }}><label>订单号<input type="number" name="id" min="1" required/></label><button>查看订单</button></form></section>}
  </main>
}
