import { useState } from 'react'
import type { TaskStatus } from '../../types'
import { advanceStatus } from '../../services/api'
import { useAuth } from '../../contexts/AuthContext'
import { useToast } from '../common/Toast'
import Button from '../common/Button'

const NEXT_LABEL: Partial<Record<TaskStatus, string>> = {
  purchasing: '开始购买',
  delivering: '开始配送',
  completed: '确认收货',
}

interface Props {
  taskId: number
  nextStatuses: TaskStatus[]
  onDone: () => void
}

/** 只消费 task.next_statuses（S20 按查看者算好）；数组为空时整块不渲染 */
export default function StatusStepper({ taskId, nextStatuses, onDone }: Props) {
  const { session } = useAuth()
  const { toast } = useToast()
  const [loading, setLoading] = useState<TaskStatus | null>(null)

  if (!nextStatuses || nextStatuses.length === 0) return null

  const handle = async (s: TaskStatus) => {
    if (!session) return
    setLoading(s)
    try {
      await advanceStatus(session.token, taskId, s)
      toast(`已推进到「${NEXT_LABEL[s] ?? s}」`)
      onDone()
    } catch (e) {
      toast(e instanceof Error ? e.message : '操作失败', 'err')
    } finally {
      setLoading(null)
    }
  }

  return (
    <div className="stepper">
      <span className="note">下一步：</span>
      {nextStatuses.map((s) => (
        <Button key={s} variant={s === 'completed' ? 'primary' : 'secondary'} loading={loading === s} onClick={() => handle(s)}>
          {NEXT_LABEL[s] ?? s}
        </Button>
      ))}
    </div>
  )
}
