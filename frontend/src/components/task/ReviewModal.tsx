import { useState } from 'react'
import { submitReview } from '../../services/api'
import { useAuth } from '../../contexts/AuthContext'
import { chipClass, FIELD_CLASS } from '../../utils/format'
import { useToast } from '../common/Toast'
import Button from '../common/Button'
import Modal from '../common/Modal'

const TAGS = ['On time', 'Polite', 'Item in good condition', 'Easy to communicate', 'Fast', 'Fair price']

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
      push('Review submitted')
      onDone()
    } catch (e) {
      const code = (e as { code?: string }).code
      push(code === 'DUPLICATE' ? 'This task has already been reviewed' : e instanceof Error ? e.message : 'Review failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open={open}
      title="Rate this service"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" loading={busy} onClick={submit}>
            Submit review
          </Button>
        </>
      }
    >
      <div className="grid" style={{ gap: 16 }}>
        <div>
          <span className="stars" style={{ fontSize: 26 }}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button key={n} className="px-1 text-slate-400 transition hover:text-amber-500" style={{ fontSize: 22 }} onClick={() => setRating(n)} aria-label={`${n} stars`}>
                {n <= rating ? '★' : '☆'}
              </button>
            ))}
          </span>
          <span className="note" style={{ marginLeft: 8 }}>
            {rating} stars
          </span>
        </div>

        <div>
          <p className="note" style={{ margin: '0 0 8px' }}>
            Tags (up to 3)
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
          Comment (≤255 characters)
          <textarea rows={3} maxLength={255} value={comment} onChange={(e) => setComment(e.target.value)} className={FIELD_CLASS} />
        </label>
      </div>
    </Modal>
  )
}
