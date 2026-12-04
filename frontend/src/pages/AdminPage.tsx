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

  if (loading) return <p className="note">加载中…</p>
  if (error || !stats) {
    return (
      <section className="page">
        <p className="alert">{error || '数据加载失败'}</p>
        <Button onClick={reload}>重试</Button>
      </section>
    )
  }

  return (
    <div>
      <div className="mb-[18px] grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard label="累计单量" value={String(stats.total_tasks)} />
        <StatCard label="今日单量" value={String(stats.today_tasks)} hint={stats.kpi_date} />
        <StatCard label="完成率" value={`${stats.completion_rate.toFixed(1)}%`} hint={`近 ${stats.window_days} 天`} />
        <StatCard label="逾期率" value={`${stats.late_rate.toFixed(1)}%`} />
        <StatCard label="GMV" value={`${formatMoney(stats.gmv_cents)} 元`} hint={`佣金 ${formatMoney(stats.commission_cents)} 元`} />
      </div>

      <div className="grid-2">
        <section className="page">
          <h2>近 {stats.window_days} 天单量趋势</h2>
          {stats.daily.length === 0 ? (
            <p className="note">暂无单量数据</p>
          ) : (
            <DailyTrendChart data={stats.daily} />
          )}
        </section>
        <section className="page">
          <h2>分类单量分布</h2>
          <CategoryPie data={stats.categories} />
        </section>
      </div>

      <section className="page">
        <h2>纠纷队列</h2>
        <DisputeTable disputes={stats.disputes} onChanged={reload} />
      </section>
    </div>
  )
}
