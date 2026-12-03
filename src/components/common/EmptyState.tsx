import type { ReactNode } from 'react'

export default function EmptyState({ title = '暂无数据', description, action }: { title?: string; description?: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <div className="icon">📭</div>
      <p style={{ margin: '8px 0 4px', fontWeight: 600 }}>{title}</p>
      {description && <p className="note" style={{ margin: 0 }}>{description}</p>}
      {action && <div style={{ marginTop: 12 }}>{action}</div>}
    </div>
  )
}
