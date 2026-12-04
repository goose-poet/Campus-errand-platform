import { useCallback } from 'react'
import { adminStats } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../contexts/AuthContext'
import StatCard from '../components/common/StatCard'
import Button from '../components/common/Button'
import DailyTrendChart from '../components/admin/DailyTrendChart'
import CategoryPie from '../components/admin/CategoryPie'
import DisputeTable from '../components/admin/DisputeTable'
import { formatMoney } from '../utils/format'

export default function AdminPage() {
    const { data: stats, loading, error, reload } = useApi(useCallback(() => adminStats(), []), [])

  if (loading) return <p className="note">Loading…</p>
  if (error || !stats) {
    return (
      <section className="page">
        <p className="alert">{error || 'Failed to load data'}</p>
        <Button onClick={reload}>Retry</Button>
      </section>
    )
  }

  return (
    <div>
      <div className="mb-[18px] grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard label="Total orders" value={String(stats.total_tasks)} />
        <StatCard label="Today's orders" value={String(stats.today_tasks)} hint={stats.kpi_date} />
        <StatCard label="Completion rate" value={`${stats.completion_rate.toFixed(1)}%`} hint={`Last ${stats.window_days} days`} />
        <StatCard label="Overdue rate" value={`${stats.late_rate.toFixed(1)}%`} />
        <StatCard label="GMV" value={`${formatMoney(stats.gmv_cents)} CNY`} hint={`Commission ${formatMoney(stats.commission_cents)} CNY`} />
      </div>

      <div className="grid-2">
        <section className="page">
          <h2>{stats.window_days}-day order trend</h2>
          {stats.daily.length === 0 ? (
            <p className="note">No order data yet</p>
          ) : (
            <DailyTrendChart data={stats.daily} />
          )}
        </section>
        <section className="page">
          <h2>Orders by category</h2>
          <CategoryPie data={stats.categories} />
        </section>
      </div>

      <section className="page">
        <h2>Dispute queue</h2>
        <DisputeTable disputes={stats.disputes} onChanged={reload} />
      </section>
    </div>
  )
}
