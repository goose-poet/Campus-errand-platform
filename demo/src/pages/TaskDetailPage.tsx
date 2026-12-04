import { useCallback, useState } from 'react'
import { getTask, listBids, openDispute, submitBid } from '../services/api'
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
import { CATEGORY_LABEL, DISPUTE_REASON_LABEL, formatLeft, formatMoney, statusMeta, toCents } from '../utils/format'

const DISPUTE_REASONS = ['not_delivered', 'wrong_item', 'damaged', 'late', 'other']
const TERMINAL = ['completed', 'cancelled', 'expired']

export default function TaskDetailPage({ taskId }: { taskId: number }) {
  const { session } = useAuth()
  const { toast } = useToast()
  const token = session?.token ?? ''

  const { data: task, loading, error, reload } = useApi(() => getTask(token, taskId), [taskId, token])
  const { data: bids, reload: reloadBids } = useApi(() => listBids(token, taskId), [taskId, token])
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

  // F-7 申诉
  const [disputeOpen, setDisputeOpen] = useState(false)
  const [reason, setReason] = useState(DISPUTE_REASONS[0])
  const [desc, setDesc] = useState('')
  const [disputing, setDisputing] = useState(false)

  if (loading) return <p className="note">正在读取订单…</p>
  if (error || !task) {
    return (
      <section className="page">
        <p className="alert">{error || '订单不存在或加载失败'}</p>
        <Button onClick={reload}>重试</Button>
      </section>
    )
  }

  const isOwner = session?.user.id === task.requester_id
  const isRunner = session?.user.id === task.runner_id
  const mayBid =
    !isOwner &&
    !task.my_bid &&
    task.status === 'open' &&
    new Date(task.deadline).getTime() > Date.now() &&
    session?.user.runner_status === 'approved' &&
    session.user.credit_score >= 60
  const mayReview = task.status === 'completed' && isOwner && !task.has_review
  const mayDispute = (isOwner || isRunner) && !TERMINAL.includes(task.status)

  const submitBidForm = async () => {
    const etaN = Number(eta)
    if (etaN < 1 || etaN > 600) {
      toast('预计送达时间需在 1–600 分钟之间', 'err')
      return
    }
    const quoteCents = quote === '' ? undefined : toCents(Number(quote))
    if (quoteCents !== undefined && quoteCents > task.reward_cents) {
      toast('报价不能高于订单悬赏', 'err')
      return
    }
    setBusy(true)
    try {
      await submitBid(token, task.id, { eta_minutes: etaN, quoted_fee_cents: quoteCents, message: message || undefined })
      toast('投标成功')
      setBidOpen(false)
      refresh()
    } catch (e) {
      toast(e instanceof Error ? e.message : '投标失败', 'err')
    } finally {
      setBusy(false)
    }
  }

  const submitDispute = async () => {
    if (desc.trim().length < 10) {
      toast('申诉描述需至少 10 个字', 'err')
      return
    }
    setDisputing(true)
    try {
      await openDispute(token, task.id, { reason, description: desc.trim() })
      toast('申诉已提交，订单进入纠纷状态')
      setDisputeOpen(false)
      refresh()
    } catch (e) {
      toast(e instanceof Error ? e.message : '申诉失败', 'err')
    } finally {
      setDisputing(false)
    }
  }

  const printVisible = task.category === 'print' && task.print_pages != null

  return (
    <div>
      <header className="page">
        <div className="page-title">
          <a href="#/" className="note">
            ← 返回
          </a>
          <h1 style={{ margin: 0 }}>{task.title}</h1>
          <Badge className={statusMeta(task.status).className}>{statusMeta(task.status).label}</Badge>
          <Badge className="b-cancelled">{CATEGORY_LABEL[task.category] ?? task.category}</Badge>
          <span className="note" style={{ marginLeft: 'auto' }}>
            ⏱ {formatLeft(task.minutes_left)}
          </span>
        </div>
      </header>

      <div className="grid-2">
        <section className="page" style={{ margin: 0 }}>
          <h2>任务信息</h2>
          <dl className="dl">
            <div>
              <dt>取件地点</dt>
              <dd>{task.pickup_location}</dd>
            </div>
            <div>
              <dt>送达地点</dt>
              <dd>{task.dropoff_location}</dd>
            </div>
            <div>
              <dt>悬赏</dt>
              <dd>{formatMoney(task.reward_cents)} 元</dd>
            </div>
            <div>
              <dt>预算（垫付）</dt>
              <dd>{formatMoney(task.est_cost_cents)} 元</dd>
            </div>
            <div>
              <dt>截止时间</dt>
              <dd>{task.deadline.replace('T', ' ').slice(0, 19)}</dd>
            </div>
            {task.description && (
              <div>
                <dt>描述</dt>
                <dd>{task.description}</dd>
              </div>
            )}
            {task.contact_phone && (
              <div>
                <dt>联系电话</dt>
                <dd>{task.contact_phone}</dd>
              </div>
            )}
          </dl>
          {printVisible && (
            <p className="note" style={{ background: '#f7faf8', padding: 12, borderRadius: 8, marginTop: 12 }}>
              文印：{task.print_pages} 页 · {task.print_copies} 份 · {task.print_color === 'color' ? '彩色' : '黑白'} ·{' '}
              {task.print_duplex ? '双面' : '单面'} · {task.print_paper}
            </p>
          )}
        </section>

        <div style={{ display: 'grid', gap: 18, alignContent: 'start' }}>
          <StatusStepper taskId={task.id} nextStatuses={task.next_statuses} onDone={refresh} />

          {mayReview && (
            <section className="page" style={{ margin: 0, padding: 18 }}>
              <Button variant="primary" onClick={() => setReviewOpen(true)}>
                评价本次服务
              </Button>
            </section>
          )}

          {mayDispute && (
            <section className="page" style={{ margin: 0, padding: 18 }}>
              {task.status === 'disputed' ? (
                <p className="alert" style={{ margin: 0 }}>
                  该订单已有纠纷在处理中
                </p>
              ) : (
                <Button variant="ghost" onClick={() => setDisputeOpen(true)}>
                  发起申诉
                </Button>
              )}
            </section>
          )}

          {mayBid && (
            <section className="page" style={{ margin: 0, padding: 18 }}>
              <Button variant="primary" onClick={() => setBidOpen(true)}>
                我要投标
              </Button>
            </section>
          )}
        </div>
      </div>

      <section className="page">
        <h2>投标（{task.pending_bids}）</h2>
        <BidList bids={bids ?? []} reward={task.reward_cents} taskStatus={task.status} requesterId={task.requester_id} onChanged={refresh} />
      </section>

      <section className="page">
        <h2>状态时间线</h2>
        <TaskTimeline timeline={task.timeline} />
      </section>

      {/* 投标弹窗 */}
      <Modal
        open={bidOpen}
        title="投标"
        onClose={() => setBidOpen(false)}
        footer={
          <>
            <Button onClick={() => setBidOpen(false)}>取消</Button>
            <Button variant="primary" loading={busy} onClick={submitBidForm}>
              提交投标
            </Button>
          </>
        }
      >
        <div style={{ display: 'grid', gap: 14 }}>
          <label>
            预计送达（分钟，1–600）
            <input type="number" min={1} max={600} value={eta} onChange={(e) => setEta(Number(e.target.value))} />
          </label>
          <label>
            报价（元，留空按悬赏 {formatMoney(task.reward_cents)}）
            <input
              type="number"
              min={0}
              max={task.reward_cents / 100}
              step="0.01"
              value={quote}
              onChange={(e) => setQuote(e.target.value)}
            />
          </label>
          <label>
            留言（选填，≤255 字）
            <textarea rows={2} maxLength={255} value={message} onChange={(e) => setMessage(e.target.value)} />
          </label>
        </div>
      </Modal>

      {/* 申诉弹窗 */}
      <Modal
        open={disputeOpen}
        title="发起申诉"
        onClose={() => setDisputeOpen(false)}
        footer={
          <>
            <Button onClick={() => setDisputeOpen(false)}>取消</Button>
            <Button variant="primary" loading={disputing} onClick={submitDispute}>
              提交申诉
            </Button>
          </>
        }
      >
        <div style={{ display: 'grid', gap: 14 }}>
          <label>
            原因
            <select value={reason} onChange={(e) => setReason(e.target.value)}>
              {DISPUTE_REASONS.map((r) => (
                <option key={r} value={r}>
                  {DISPUTE_REASON_LABEL[r] ?? r}
                </option>
              ))}
            </select>
          </label>
          <label>
            描述（10–1000 字）
            <textarea rows={4} maxLength={1000} value={desc} onChange={(e) => setDesc(e.target.value)} />
          </label>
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
