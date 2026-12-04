import { useState } from 'react'
import type { Dispute } from '../../types'
import { adminResolveDispute } from '../../services/api'
import { useAuth } from '../../contexts/AuthContext'
import { useToast } from '../common/Toast'
import Badge from '../common/Badge'
import Button from '../common/Button'
import Modal from '../common/Modal'
import EmptyState from '../common/EmptyState'
import { DISPUTE_REASON_LABEL, DISPUTE_STATUS_LABEL } from '../../utils/format'

const STATUS_CLASS: Record<string, string> = {
  open: 'b-disputed',
  reviewing: 'b-purchasing',
  refunded: 'b-completed',
  released: 'b-completed',
  rejected: 'b-cancelled',
}

type Action = 'refund' | 'release' | 'reject'

interface Props {
  disputes: Dispute[]
  onChanged: () => void
}

export default function DisputeTable({ disputes, onChanged }: Props) {
  const { session } = useAuth()
  const { toast } = useToast()
  const [active, setActive] = useState<Dispute | null>(null)
  const [action, setAction] = useState<Action>('refund')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const doResolve = async () => {
    if (!active || !session) return
    if (!note.trim()) {
      toast('请填写裁决备注', 'err')
      return
    }
    setBusy(true)
    try {
      await adminResolveDispute(session.token, active.id, { action, note: note.trim() })
      toast('裁决已生效')
      setActive(null)
      setNote('')
      onChanged()
    } catch (e) {
      toast(e instanceof Error ? e.message : '操作失败', 'err')
    } finally {
      setBusy(false)
    }
  }

  if (!disputes || disputes.length === 0) return <EmptyState title="暂无纠纷" />

  return (
    <>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>订单</th>
              <th>原因</th>
              <th>状态</th>
              <th>挂起时长</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {disputes.map((d) => (
              <tr key={d.id}>
                <td>
                  #{d.task_id} {d.task_title}
                </td>
                <td>{DISPUTE_REASON_LABEL[d.reason] ?? d.reason}</td>
                <td>
                  <Badge className={STATUS_CLASS[d.status] ?? 'b-cancelled'}>{DISPUTE_STATUS_LABEL[d.status] ?? d.status}</Badge>
                </td>
                <td>{d.pending_hours ? `${d.pending_hours} 小时` : '—'}</td>
                <td>
                  <Button size="sm" onClick={() => setActive(d)}>
                    裁决
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Modal
        open={active != null}
        title={`裁决纠纷 #${active?.task_id ?? ''}`}
        onClose={() => setActive(null)}
        wide
        footer={
          <>
            <Button onClick={() => setActive(null)}>取消</Button>
            <Button variant="primary" loading={busy} onClick={doResolve}>
              提交裁决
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
                处理方式
              </p>
              <div className="row" style={{ gap: 8 }}>
                {(
                  [
                    { k: 'refund', label: '退款给需求方' },
                    { k: 'release', label: '放款给跑腿员' },
                    { k: 'reject', label: '驳回申诉' },
                  ] as const
                ).map((o) => (
                  <button key={o.k} className={`chip${action === o.k ? ' on' : ''}`} onClick={() => setAction(o.k)}>
                    {o.label}
                  </button>
                ))}
              </div>
            </div>
            <label>
              备注（必填）
              <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="说明裁决依据…" />
            </label>
          </div>
        )}
      </Modal>
    </>
  )
}
