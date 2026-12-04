import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { myTasks } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../contexts/AuthContext'
import Badge from '../components/common/Badge'
import EmptyState from '../components/common/EmptyState'
import Pagination from '../components/common/Pagination'
import { CATEGORY_LABEL, chipClass, formatLeft, formatMoney, statusMeta } from '../utils/format'

export default function MyPage() {
  const { user } = useAuth()
  const [tab, setTab] = useState<'requester' | 'runner'>('requester')
  const [page, setPage] = useState(1)
  const { data, loading } = useApi(useCallback(() => myTasks({ role: tab, page }), [tab, page]), [tab, page])

  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-2">
        {(
          [
            { k: 'requester', label: '我发布的' },
            { k: 'runner', label: '我接的' },
          ] as const
        ).map((t) => (
          <button
            key={t.k}
            className={chipClass(tab === t.k)}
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
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">订单</th>
                  <th className="px-4 py-2 font-medium">分类</th>
                  <th className="px-4 py-2 font-medium">悬赏</th>
                  <th className="px-4 py-2 font-medium">截止</th>
                  <th className="px-4 py-2 font-medium">状态</th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((t) => (
                  <tr key={t.id} className="border-t border-slate-100">
                    <td className="px-4 py-2">
                      <Link
                        to={`/tasks/${t.id}`}
                        className="font-medium text-brand-600 transition hover:text-brand-700 hover:underline"
                      >
                        {t.title}
                      </Link>
                    </td>
                    <td className="px-4 py-2">{CATEGORY_LABEL[t.category] ?? t.category}</td>
                    <td className="px-4 py-2">{formatMoney(t.reward_cents)} 元</td>
                    <td className="px-4 py-2">{formatLeft(t.minutes_left)}</td>
                    <td className="px-4 py-2">
                      <Badge tone={statusMeta[t.status].tone}>{statusMeta[t.status].label}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={data.page} pageSize={data.page_size} total={data.count} onChange={setPage} />
        </div>
      )}
    </div>
  )
}
