import { useState } from 'react'
import { submitReview } from '../../services/api'
import { useAuth } from '../../contexts/AuthContext'
import { chipClass, FIELD_CLASS } from '../../utils/format'
import { useToast } from '../common/Toast'
import Button from '../common/Button'
import Modal from '../common/Modal'

const TAGS = ['准时', '礼貌', '物品完好', '沟通顺畅', '速度快', '价格合理']

interface Props {
  open: boolean
  taskId: number
  onClose: () => void
  onDone: () => void
}

export default function ReviewModal({ open, taskId, onClose, onDone }: Props) {
  const { user } = useAuth()
  const { push } = useToast()
  const [rating, setRating] = useState(5)
  const [tags, setTags] = useState<string[]>([])
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)

  const toggleTag = (t: string) =>
    setTags((prev) => (prev.includes(t) ? prev.filter((x) => x !== t) : prev.length >= 3 ? prev : [...prev, t]))

  const submit = async () => {
    if (!user) return
    setBusy(true)
    try {
      await submitReview(taskId, { rating, tags, comment: comment || undefined })
      push('评价成功')
      onDone()
    } catch (e) {
      const code = (e as { code?: string }).code
      push(code === 'DUPLICATE' ? '该订单已评价过' : e instanceof Error ? e.message : '评价失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open={open}
      title="评价本次服务"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>取消</Button>
          <Button variant="primary" loading={busy} onClick={submit}>
            提交评价
          </Button>
        </>
      }
    >
      <div className="grid" style={{ gap: 16 }}>
        <div>
          <span className="stars" style={{ fontSize: 26 }}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button key={n} className="px-1 text-slate-400 transition hover:text-amber-500" style={{ fontSize: 22 }} onClick={() => setRating(n)} aria-label={`${n} 星`}>
                {n <= rating ? '★' : '☆'}
              </button>
            ))}
          </span>
          <span className="note" style={{ marginLeft: 8 }}>
            {rating} 星
          </span>
        </div>

        <div>
          <p className="note" style={{ margin: '0 0 8px' }}>
            标签（最多 3 个）
          </p>
          <div className="flex flex-wrap gap-2">
            {TAGS.map((t) => (
              <button key={t} className={chipClass(tags.includes(t))} onClick={() => toggleTag(t)}>
                {t}
              </button>
            ))}
          </div>
        </div>

        <label className="block space-y-1 text-sm text-slate-700">
          评论（≤255 字）
          <textarea rows={3} maxLength={255} value={comment} onChange={(e) => setComment(e.target.value)} className={FIELD_CLASS} />
        </label>
      </div>
    </Modal>
  )
}
