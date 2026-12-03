import type { TaskLog } from '../../types'
import Badge from '../common/Badge'
import { statusMeta } from '../../utils/format'

/** 渲染 task.timeline[]，按时间升序；空数组显示「暂无记录」 */
export default function TaskTimeline({ timeline }: { timeline: TaskLog[] }) {
  if (!timeline || timeline.length === 0) {
    return <p className="note">暂无记录</p>
  }
  return (
    <ol className="timeline">
      {timeline.map((e) => (
        <li key={e.id}>
          <div className="row" style={{ gap: 6 }}>
            {e.from_status && (
              <>
                <Badge className={statusMeta(e.from_status).className}>{statusMeta(e.from_status).label}</Badge>
                <span className="note">→</span>
              </>
            )}
            <Badge className={statusMeta(e.to_status).className}>{statusMeta(e.to_status).label}</Badge>
            {e.note && <span className="note">{e.note}</span>}
          </div>
          <div className="when">{e.created_at.replace('T', ' ').slice(0, 19)}</div>
        </li>
      ))}
    </ol>
  )
}
