import { useAuth } from '../../contexts/AuthContext'
import { DEMO_USERS } from '../../mock/mockApi'
import { formatMoney } from '../../utils/format'

const NAV = [
  { href: '/', label: '广场' },
  { href: '/my', label: '我的' },
  { href: '/wallet', label: '钱包' },
]

export default function Topbar() {
  const { session, logout, switchDemo } = useAuth()
  const path = location.hash.replace(/^#/, '') || '/'

  return (
    <div className="topbar">
      <div style={{ display: 'flex', alignItems: 'center', gap: 20, flexWrap: 'wrap' }}>
        <a className="brand" href="#/">
          🎓 校园跑腿
        </a>
        <nav>
          {NAV.map((n) => (
            <a key={n.href} href={'#' + n.href} className={path === n.href ? 'active' : ''}>
              {n.label}
            </a>
          ))}
          {session?.user.role === 'admin' && (
            <a href="#/admin" className={path === '/admin' ? 'active' : ''}>
              后台
            </a>
          )}
        </nav>
      </div>

      <div className="me">
        {/* 演示用：身份切换（真实项目删除） */}
        <select
          value={session?.user.id ?? 0}
          onChange={(e) => switchDemo(Number(e.target.value))}
          style={{ fontSize: 12, padding: '4px 6px' }}
        >
          {DEMO_USERS.map((u) => (
            <option key={u.id} value={u.id}>
              {u.username}（{u.role === 'admin' ? '管理员' : u.runner_status === 'approved' ? '跑腿员' : '需求方'}）
            </option>
          ))}
        </select>
        <span>余额 {session ? formatMoney(session.user.balance_cents) : '-'}</span>
        <span>{session?.user.username}</span>
        <button className="btn btn-sm" onClick={() => logout()}>
          退出
        </button>
      </div>
    </div>
  )
}
