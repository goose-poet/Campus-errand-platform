import { useState } from 'react'
import type { Dispute } from '../../types'
import { adminResolveDispute } from '../../services/api'
import { useAuth } from '../../contexts/AuthContext'
import { useToast } from '../common/Toast'
import Badge from '../common/Badge'
import Button from '../common/Button'
import Modal from '../common/Modal'
import EmptyState from '../common/EmptyState'
import {
  chipClass, DISPUTE_REASON_LABEL, DISPUTE_STATUS_LABEL, DISPUTE_STATUS_TONE, FIELD_CLASS,
} from '../../utils/format'


type Action = 'refund' | 'release' | 'reject'

interface Props {
  disputes: Dispute[]
  onChanged: () => void
}

export default function DisputeTable({ disputes, onChanged }: Props) {
  const { user } = useAuth()
  const { push } = useToast()
  const [active, setActive] = useState<Dispute | null>(null)
  const [action, setAction] = useState<Action>('refund')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const doResolve = async () => {
    if (!active || !user) return
    if (!note.trim()) {
      push('Enter a ruling note', 'error')
      return
    }
    setBusy(true)
    try {
      await adminResolveDispute(active.id, { action, note: note.trim() })
      push('Ruling applied')
      setActive(null)
      setNote('')
      onChanged()
    } catch (e) {
      push(e instanceof Error ? e.message : 'Action failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  if (!disputes || disputes.length === 0) return <EmptyState title="No disputes yet" />

  return (
    <>
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-slate-500">
            <tr>
              <th className="px-4 py-2 font-medium">Task</th>
              <th className="px-4 py-2 font-medium">Reason</th>
              <th className="px-4 py-2 font-medium">Status</th>
              <th className="px-4 py-2 font-medium">Pending time</th>
              <th className="px-4 py-2 font-medium"></th>
            </tr>
          </thead>
          <tbody>
            {disputes.map((d) => (
              <tr key={d.id}>
                <td className="px-4 py-2">
                  #{d.task_id} {d.task_title}
                </td>
                <td className="px-4 py-2">{DISPUTE_REASON_LABEL[d.reason] ?? d.reason}</td>
                <td className="px-4 py-2">
                  <Badge tone={DISPUTE_STATUS_TONE[d.status] ?? 'gray'}>{DISPUTE_STATUS_LABEL[d.status] ?? d.status}</Badge>
                </td>
                <td className="px-4 py-2">{d.pending_hours ? `${d.pending_hours} h` : '—'}</td>
                <td className="px-4 py-2">
                  <Button size="sm" onClick={() => setActive(d)}>
                    Ruling
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Modal
        open={active != null}
        title={`Ruling on dispute #${active?.task_id ?? ''}`}
        onClose={() => setActive(null)}
        wide
        footer={
          <>
            <Button onClick={() => setActive(null)}>Cancel</Button>
            <Button variant="primary" loading={busy} onClick={doResolve}>
              Submit ruling
            </Button>
          </>
        }
      >
        {active && (
          <div style={{ display: 'grid', gap: 16 }}>
            <div>
              <strong>{DISPUTE_REASON_LABEL[active.reason] ?? active.reason}</strong>
              <p className="note" style={{ background: '#f7faf8', padding: 12, borderRadius: 8, margin: '8px 0 0' }}>
                {active.description}
              </p>
            </div>
            <div>
              <p className="note" style={{ margin: '0 0 8px' }}>
                Resolution
              </p>
              <div className="flex flex-wrap gap-2">
                {(
                  [
                    { k: 'refund', label: 'Refund to requester' },
                    { k: 'release', label: 'Release to runner' },
                    { k: 'reject', label: 'Reject dispute' },
                  ] as const
                ).map((o) => (
                  <button key={o.k} className={chipClass(action === o.k)} onClick={() => setAction(o.k)}>
                    {o.label}
                  </button>
                ))}
              </div>
            </div>
            <label className="block space-y-1 text-sm text-slate-700">
              Note (required)
              <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Explain the basis for the ruling…" className={FIELD_CLASS} />
            </label>
          </div>
        )}
      </Modal>
    </>
  )
}
