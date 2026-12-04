import { useState } from 'react'
import type { Bid, TaskStatus } from '../../types'
import { acceptBid } from '../../services/api'
import { useAuth } from '../../contexts/AuthContext'
import { useToast } from '../common/Toast'
import Badge from '../common/Badge'
import Button from '../common/Button'
import Modal from '../common/Modal'
import { bidStatusMeta, formatMoney } from '../../utils/format'

interface Props {
  bids: Bid[]
  reward: number
  taskStatus: TaskStatus
  requesterId: number
  onChanged: () => void
}

export default function BidList({ bids, reward, taskStatus, requesterId, onChanged }: Props) {
  const { user } = useAuth()
  const { push } = useToast()
  const [confirm, setConfirm] = useState<Bid | null>(null)
  const [busy, setBusy] = useState(false)

  const isOwner = user?.id === requesterId
  const canSelect = isOwner && taskStatus === 'open'

  const doAccept = async () => {
    if (!confirm || !user) return
    setBusy(true)
    try {
      await acceptBid(confirm.id)
      push('Runner selected; other bids were rejected')
      setConfirm(null)
      onChanged()
    } catch (e) {
      push(e instanceof Error ? e.message : 'Action failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  if (!bids.length) return <p className="note">No bids yet</p>

  return (
    <>
      <ul className="bids">
        {bids.map((b) => {
          const meta = bidStatusMeta[b.status] ?? { label: b.status, className: 'b-cancelled' }
          return (
            <li key={b.id}>
              <div className="flex items-center justify-between gap-3">
                <span className="avatar">{b.runner_name.slice(0, 1).toUpperCase()}</span>
                <div>
                  <strong>{b.runner_name}</strong>{' '}
                  <span className="note">★ {b.runner_rating.toFixed(1)}</span>
                  <div className="note">
                    {b.eta_minutes} min · {formatMoney(b.quoted_fee_cents ?? reward)} CNY
                    {b.quoted_fee_cents === null && '(by reward)'}
                  </div>
                </div>
              </div>
              <div className="flex items-center justify-between gap-3">
                <Badge tone={meta.tone}>{meta.label}</Badge>
                {canSelect && b.status === 'pending' && (
                  <Button variant="primary" size="sm" onClick={() => setConfirm(b)}>
                    Select
                  </Button>
                )}
              </div>
            </li>
          )
        })}
      </ul>

      <Modal
        open={confirm != null}
        title="Select this runner?"
        onClose={() => setConfirm(null)}
        footer={
          <>
            <Button onClick={() => setConfirm(null)}>Cancel</Button>
            <Button variant="primary" loading={busy} onClick={doAccept}>
              Confirm selection
            </Button>
          </>
        }
      >
        <p className="note" style={{ margin: 0 }}>
          After confirming, the task’s <b>other bids will be rejected</b>; the escrowed funds are held until the task is completed.
        </p>
      </Modal>
    </>
  )
}
