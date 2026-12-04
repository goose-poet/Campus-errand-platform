import { useState } from 'react'
import { useAuth } from '../contexts/AuthContext'
import Button from '../components/common/Button'
import { DEMO_USERS } from '../mock/mockApi'

export default function LoginPage() {
  const { login, switchDemo } = useAuth()
  const [username, setUsername] = useState('student01')
  const [password, setPassword] = useState('12345678')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    setErr('')
    setBusy(true)
    try {
      await login(username, password)
    } catch (e) {
      setErr(e instanceof Error ? e.message : '登录失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div style={{ maxWidth: 400, margin: '80px auto', padding: 24 }}>
      <h1>🎓 校园跑腿</h1>
      <section className="page">
        <form
          className="grid"
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <label>
            用户名
            <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" />
          </label>
          <label>
            密码
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          </label>
          {err && <p className="alert">{err}</p>}
          <Button variant="primary" loading={busy}>
            登录 / 注册
          </Button>
        </form>
      </section>
      <section className="page">
        <p className="note" style={{ marginTop: 0 }}>
          演示身份（点击直接进入，mock 模式）：
        </p>
        <div className="row" style={{ gap: 8 }}>
          {DEMO_USERS.map((u) => (
            <button key={u.id} className="chip" onClick={() => switchDemo(u.id)}>
              {u.username}
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}
