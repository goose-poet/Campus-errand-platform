import { useCallback, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { cancelTask, getTask, listBids, openDispute, submitBid } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../contexts/AuthContext'
import Badge from '../components/common/Badge'
import Button from '../components/common/Button'
import Modal from '../components/common/Modal'
import { useToast } from '../components/common/Toast'
import StatusStepper from '../components/task/StatusStepper'
import TaskTimeline from '../components/task/TaskTimeline'
import BidList from '../components/task/BidList'
import ReviewModal from '../components/task/ReviewModal'
import {
  CATEGORY_LABEL, DISPUTE_REASON_LABEL, FIELD_CLASS, formatLeft, formatMoney, statusMeta, toCents,
} from '../utils/format'

const DISPUTE_REASONS = ['not_delivered', 'wrong_item', 'damaged', 'late', 'other']
const TERMINAL = ['completed', 'cancelled', 'expired']

export default function TaskDetailPage() {
  const navigate = useNavigate();
  const { id } = useParams();
  // 有浏览历史就回上一页（我的 / 广场都能回到原位置），直接打开则回广场。
  const canGoBack = (window.history.state?.idx ?? 0) > 0;
  const taskId = Number(id);
  const { user, refreshUser } = useAuth()
  const { push } = useToast()

  const { data: task, loading, error, reload } = useApi(useCallback(() => getTask(taskId), [taskId]), [taskId])
  const { data: bids, reload: reloadBids } = useApi(useCallback(() => listBids(taskId), [taskId]), [taskId])
  const refresh = useCallback(() => {
    reload()
    reloadBids()
  }, [reload, reloadBids])

  // F-5 投标弹窗
  const [bidOpen, setBidOpen] = useState(false)
  const [eta, setEta] = useState(30)
  const [quote, setQuote] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  // F-6 评价
  const [reviewOpen, setReviewOpen] = useState(false)

  // 取消订单（仅 open 状态的发布者可用）
  const [cancelOpen, setCancelOpen] = useState(false)
  const [cancelReason, setCancelReason] = useState('')
  const [cancelling, setCancelling] = useState(false)

  // F-7 申诉
  const [disputeOpen, setDisputeOpen] = useState(false)
  const [reason, setReason] = useState(DISPUTE_REASONS[0])
  const [desc, setDesc] = useState('')
  const [disputing, setDisputing] = useState(false)

  if (loading) return <p className="note">Loading the task…</p>
  if (error || !task) {
    return (
      <section className="page">
        <p className="alert">{error || 'Task not found or failed to load'}</p>
        <Button onClick={reload}>Retry</Button>
      </section>
    )
  }

  const isOwner = user?.id === task.requester_id
  const isRunner = user?.id === task.runner_id
  const mayBid =
    !isOwner &&
    !task.my_bid &&
    task.status === 'open' &&
    new Date(task.deadline).getTime() > Date.now() &&
    user?.runner_status === 'approved' &&
    user.credit_score >= 60
  const mayReview = task.status === 'completed' && isOwner && !task.has_review
  const mayDispute = (isOwner || isRunner) && !TERMINAL.includes(task.status)
  const mayCancel = isOwner && task.status === 'open'

  const submitBidForm = async () => {
    const etaN = Number(eta)
    if (etaN < 1 || etaN > 600) {
      push('Estimated delivery must be 1–600 minutes', 'error')
      return
    }
    const quoteCents = quote === '' ? undefined : toCents(quote)
    if (quoteCents !== undefined && quoteCents > task.reward_cents) {
      push('Offer cannot exceed the task reward', 'error')
      return
    }
    setBusy(true)
    try {
      await submitBid(task.id, { eta_minutes: etaN, quoted_fee_cents: quoteCents, message: message || undefined })
      push('Bid placed')
      setBidOpen(false)
      refresh()
    } catch (e) {
      push(e instanceof Error ? e.message : 'Bid failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  const submitDispute = async () => {
    if (desc.trim().length < 10) {
      push('Dispute description needs at least 10 characters', 'error')
      return
    }
    setDisputing(true)
    try {
      await openDispute(task.id, { reason, description: desc.trim() })
      push('Dispute submitted; the task is now in dispute')
      setDisputeOpen(false)
      refresh()
    } catch (e) {
      push(e instanceof Error ? e.message : 'Dispute failed', 'error')
    } finally {
      setDisputing(false)
    }
  }

  const doCancel = async () => {
    const reason = cancelReason.trim()
    if (!reason) {
      push('Enter a cancellation reason', 'error')
      return
    }
    setCancelling(true)
    try {
      const result = await cancelTask(task.id, reason)
      push(`Task cancelled; ${formatMoney(result.refund_cents)} CNY refunded`, 'success')
      setCancelOpen(false)
      setCancelReason('')
      refresh()
      // 余额变了，顶栏数字要跟着更新。
      void refreshUser().catch(() => undefined)
    } catch (e) {
      push(e instanceof Error ? e.message : 'Cancel failed, please retry', 'error')
    } finally {
      setCancelling(false)
    }
  }

  const printVisible = task.category === 'print' && task.print_pages != null

  return (
    <div>
      <header className="page">
        <div className="page-title">
          <button
            type="button"
            onClick={() => (canGoBack ? navigate(-1) : navigate('/'))}
            className="note transition hover:text-brand-600"
          >
            ← Back
          </button>
          <h1 style={{ margin: 0 }}>{task.title}</h1>
          <Badge tone={statusMeta[task.status].tone}>{statusMeta[task.status].label}</Badge>
          <Badge tone="gray">{CATEGORY_LABEL[task.category] ?? task.category}</Badge>
          <span className="note" style={{ marginLeft: 'auto' }}>
            ⏱ {formatLeft(task.minutes_left)}
          </span>
        </div>
      </header>

      <div className="grid-2">
        <section className="page" style={{ margin: 0 }}>
          <h2>Task details</h2>
          <dl className="dl">
            <div>
              <dt>Pickup point</dt>
              <dd>{task.pickup_location}</dd>
            </div>
            <div>
              <dt>Delivery address</dt>
              <dd>{task.dropoff_location}</dd>
            </div>
            <div>
              <dt>Reward</dt>
              <dd>{formatMoney(task.reward_cents)} CNY</dd>
            </div>
            <div>
              <dt>Budget (advance)</dt>
              <dd>{formatMoney(task.est_cost_cents)} CNY</dd>
            </div>
            <div>
              <dt>Deadline</dt>
              <dd>{task.deadline.replace('T', ' ').slice(0, 19)}</dd>
            </div>
            {task.description && (
              <div>
                <dt>Description</dt>
                <dd>{task.description}</dd>
              </div>
            )}
            {task.contact_phone && (
              <div>
                <dt>Contact phone</dt>
                <dd>{task.contact_phone}</dd>
              </div>
            )}
          </dl>
          {printVisible && (
            <p className="note" style={{ background: '#f7faf8', padding: 12, borderRadius: 8, marginTop: 12 }}>
              Print: {task.print_pages} pages · {task.print_copies} copies · {task.print_color === 'color' ? 'Color' : 'B&W'} ·{' '}
              {task.print_duplex ? 'Double-sided' : 'Single-sided'} · {task.print_paper}
            </p>
          )}
        </section>

        <div style={{ display: 'grid', gap: 18, alignContent: 'start' }}>
          <StatusStepper taskId={task.id} nextStatuses={task.next_statuses} onDone={refresh} />

          {mayReview && (
            <section className="page" style={{ margin: 0, padding: 18 }}>
              <Button variant="primary" onClick={() => setReviewOpen(true)}>
                Rate this service
              </Button>
            </section>
          )}

          {mayCancel && (
            <section className="page" style={{ margin: 0, padding: 18 }}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="note" style={{ margin: 0 }}>
                  Cancelling refunds the escrow in full and rejects pending bids.
                </p>
                <Button variant="danger" onClick={() => setCancelOpen(true)}>
                  Cancel order
                </Button>
              </div>
            </section>
          )}

          {mayDispute && (
            <section className="page" style={{ margin: 0, padding: 18 }}>
              {task.status === 'disputed' ? (
                <p className="alert" style={{ margin: 0 }}>
                  This task already has an open dispute
                </p>
              ) : (
                <Button variant="ghost" onClick={() => setDisputeOpen(true)}>
                  Raise dispute
                </Button>
              )}
            </section>
          )}

          {mayBid && (
            <section className="page" style={{ margin: 0, padding: 18 }}>
              <Button variant="primary" onClick={() => setBidOpen(true)}>
                Place a bid
              </Button>
            </section>
          )}
        </div>
      </div>

      <section className="page">
        <h2>Bids ({task.pending_bids})</h2>
        <BidList bids={bids ?? []} reward={task.reward_cents} taskStatus={task.status} requesterId={task.requester_id} onChanged={refresh} />
      </section>

      <section className="page">
        <h2>Status timeline</h2>
        <TaskTimeline timeline={task.timeline} />
      </section>

      {/* 投标弹窗 */}
      <Modal
        open={bidOpen}
        title="Bid"
        onClose={() => setBidOpen(false)}
        footer={
          <>
            <Button onClick={() => setBidOpen(false)}>Cancel</Button>
            <Button variant="primary" loading={busy} onClick={submitBidForm}>
              Submit bid
            </Button>
          </>
        }
      >
        <div className="grid gap-3.5">
          <label className="block space-y-1 text-sm text-slate-700">
            Estimated delivery (minutes, 1–600)
            <input type="number" min={1} max={600} value={eta} onChange={(e) => setEta(Number(e.target.value))} className={FIELD_CLASS} />
          </label>
          <label className="block space-y-1 text-sm text-slate-700">
            Offer (CNY, empty = reward {formatMoney(task.reward_cents)})
            <input
              type="number"
              min={0}
              max={task.reward_cents / 100}
              step="0.01"
              value={quote}
              onChange={(e) => setQuote(e.target.value)}
              className={FIELD_CLASS}
            />
          </label>
          <label className="block space-y-1 text-sm text-slate-700">
            Message (optional, ≤255 characters)
            <textarea rows={2} maxLength={255} value={message} onChange={(e) => setMessage(e.target.value)} className={FIELD_CLASS} />
          </label>
        </div>
      </Modal>

      {/* 申诉弹窗 */}
      <Modal
        open={disputeOpen}
        title="Raise dispute"
        onClose={() => setDisputeOpen(false)}
        footer={
          <>
            <Button onClick={() => setDisputeOpen(false)}>Cancel</Button>
            <Button variant="primary" loading={disputing} onClick={submitDispute}>
              Submit dispute
            </Button>
          </>
        }
      >
        <div className="grid gap-3.5">
          <label className="block space-y-1 text-sm text-slate-700">
            Reason
            <select value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD_CLASS}>
              {DISPUTE_REASONS.map((r) => (
                <option key={r} value={r}>
                  {DISPUTE_REASON_LABEL[r] ?? r}
                </option>
              ))}
            </select>
          </label>
          <label className="block space-y-1 text-sm text-slate-700">
            Description (10–1000 characters)
            <textarea rows={4} maxLength={1000} value={desc} onChange={(e) => setDesc(e.target.value)} className={FIELD_CLASS} />
          </label>
        </div>
      </Modal>

      {/* 取消订单弹窗 */}
      <Modal
        open={cancelOpen}
        title="Cancel order"
        onClose={() => setCancelOpen(false)}
        footer={
          <>
            <Button onClick={() => setCancelOpen(false)}>Cancel</Button>
            <Button variant="danger" loading={cancelling} onClick={doCancel}>
              Confirm cancellation
            </Button>
          </>
        }
      >
        <div className="grid gap-3.5">
          <label className="block space-y-1 text-sm text-slate-700">
            Cancellation reason (required, ≤200 characters)
            <textarea
              rows={3}
              maxLength={200}
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              className={FIELD_CLASS}
              placeholder="e.g. Changed my mind, no longer needed"
            />
          </label>
          <p className="note" style={{ margin: 0 }}>
            Cancelling refunds the reward and budget in full and rejects pending bids; once a runner is assigned, file a dispute instead.
          </p>
        </div>
      </Modal>

      <ReviewModal
        open={reviewOpen}
        taskId={task.id}
        onClose={() => setReviewOpen(false)}
        onDone={() => {
          setReviewOpen(false)
          refresh()
        }}
      />
    </div>
  )
}
