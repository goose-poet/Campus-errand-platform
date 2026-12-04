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
            { k: 'requester', label: 'Posted by me' },
            { k: 'runner', label: 'Accepted by me' },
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
        <p className="note">Loading…</p>
      ) : !data || data.results.length === 0 ? (
        <EmptyState title={tab === 'requester' ? 'No tasks published yet' : 'No tasks accepted yet'} />
      ) : (
        <div>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Task</th>
                  <th className="px-4 py-2 font-medium">Category</th>
                  <th className="px-4 py-2 font-medium">Reward</th>
                  <th className="px-4 py-2 font-medium">Deadline</th>
                  <th className="px-4 py-2 font-medium">Status</th>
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
                    <td className="px-4 py-2">{formatMoney(t.reward_cents)} CNY</td>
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
