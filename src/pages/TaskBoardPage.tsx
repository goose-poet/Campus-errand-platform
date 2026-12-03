import { listTasks } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../contexts/AuthContext'
import Badge from '../components/common/Badge'
import EmptyState from '../components/common/EmptyState'
import { CATEGORY_LABEL, formatLeft, formatMoney, statusMeta } from '../utils/format'

/** 订单广场 —— 任务 E9 交付，此处为最小可用版 */
export default function TaskBoardPage() {
  const { session } = useAuth()
  const token = session?.token ?? ''
  const { data, loading } = useApi(() => listTasks(token, {}), [token])

  if (loading) return <p className="note">加载中…</p>
  if (!data || data.results.length === 0) return <EmptyState title="暂无待接单任务" />

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>订单</th>
            <th>分类</th>
            <th>发布者</th>
            <th>悬赏</th>
            <th>截止</th>
            <th>投标</th>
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
              <td>{t.requester_name}</td>
              <td>{formatMoney(t.reward_cents)} 元</td>
              <td>{formatLeft(t.minutes_left)}</td>
              <td>{t.pending_bids} 人</td>
              <td>
                <Badge className={statusMeta(t.status).className}>{statusMeta(t.status).label}</Badge>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
