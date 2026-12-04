import { useState } from 'react'
import { myTasks } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../contexts/AuthContext'
import Badge from '../components/common/Badge'
import EmptyState from '../components/common/EmptyState'
import Pagination from '../components/common/Pagination'
import { CATEGORY_LABEL, formatLeft, formatMoney, statusMeta } from '../utils/format'

export default function MyPage() {
  const { session } = useAuth()
  const token = session?.token ?? ''
  const [tab, setTab] = useState<'requester' | 'runner'>('requester')
  const [page, setPage] = useState(1)
  const { data, loading } = useApi(() => myTasks(token, { role: tab, page }), [tab, page, token])

  return (
    <div>
      <div className="row" style={{ marginBottom: 16 }}>
        {(
          [
            { k: 'requester', label: '我发布的' },
            { k: 'runner', label: '我接的' },
          ] as const
        ).map((t) => (
          <button
            key={t.k}
            className={`chip${tab === t.k ? ' on' : ''}`}
            onClick={() => {
              setTab(t.k)
              setPage(1)
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <p className="note">加载中…</p>
      ) : !data || data.results.length === 0 ? (
        <EmptyState title={tab === 'requester' ? '还没有发布过订单' : '还没有接过单'} />
      ) : (
        <div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>订单</th>
                  <th>分类</th>
                  <th>悬赏</th>
                  <th>截止</th>
                  <th>状态</th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((t) => (
                  <tr key={t.id}>
                    <td>
                      <a href={`#/tasks/${t.id}`}>{t.title}</a>
                    </td>
                    <td>{CATEGORY_LABEL[t.category] ?? t.category}</td>
                    <td>{formatMoney(t.reward_cents)} 元</td>
                    <td>{formatLeft(t.minutes_left)}</td>
                    <td>
                      <Badge className={statusMeta(t.status).className}>{statusMeta(t.status).label}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={data.page} pageSize={data.page_size} count={data.count} onChange={setPage} />
        </div>
      )}
    </div>
  )
}
