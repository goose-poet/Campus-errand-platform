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

  if (loading) return <p className="note">正在读取订单…</p>
  if (error || !task) {
    return (
      <section className="page">
        <p className="alert">{error || '订单不存在或加载失败'}</p>
        <Button onClick={reload}>重试</Button>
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
      push('预计送达时间需在 1–600 分钟之间', 'error')
      return
    }
    const quoteCents = quote === '' ? undefined : toCents(quote)
    if (quoteCents !== undefined && quoteCents > task.reward_cents) {
      push('报价不能高于订单悬赏', 'error')
      return
    }
    setBusy(true)
    try {
      await submitBid(task.id, { eta_minutes: etaN, quoted_fee_cents: quoteCents, message: message || undefined })
      push('投标成功')
      setBidOpen(false)
      refresh()
    } catch (e) {
      push(e instanceof Error ? e.message : '投标失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const submitDispute = async () => {
    if (desc.trim().length < 10) {
      push('申诉描述需至少 10 个字', 'error')
      return
    }
    setDisputing(true)
    try {
      await openDispute(task.id, { reason, description: desc.trim() })
      push('申诉已提交，订单进入纠纷状态')
      setDisputeOpen(false)
      refresh()
    } catch (e) {
      push(e instanceof Error ? e.message : '申诉失败', 'error')
    } finally {
      setDisputing(false)
    }
  }

  const doCancel = async () => {
    const reason = cancelReason.trim()
    if (!reason) {
      push('请填写取消原因', 'error')
      return
    }
    setCancelling(true)
    try {
      const result = await cancelTask(task.id, reason)
      push(`订单已取消，退回 ${formatMoney(result.refund_cents)} 元`, 'success')
      setCancelOpen(false)
      setCancelReason('')
      refresh()
      // 余额变了，顶栏数字要跟着更新。
      void refreshUser().catch(() => undefined)
    } catch (e) {
      push(e instanceof Error ? e.message : '取消失败，请重试', 'error')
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
            ← 返回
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

          {mayCancel && (
            <section className="page" style={{ margin: 0, padding: 18 }}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="note" style={{ margin: 0 }}>
                  取消后托管金额全额退回，待处理投标自动拒绝。
                </p>
                <Button variant="danger" onClick={() => setCancelOpen(true)}>
                  取消订单
                </Button>
              </div>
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
        <div className="grid gap-3.5">
          <label className="block space-y-1 text-sm text-slate-700">
            预计送达（分钟，1–600）
            <input type="number" min={1} max={600} value={eta} onChange={(e) => setEta(Number(e.target.value))} className={FIELD_CLASS} />
          </label>
          <label className="block space-y-1 text-sm text-slate-700">
            报价（元，留空按悬赏 {formatMoney(task.reward_cents)}）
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
            留言（选填，≤255 字）
            <textarea rows={2} maxLength={255} value={message} onChange={(e) => setMessage(e.target.value)} className={FIELD_CLASS} />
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
        <div className="grid gap-3.5">
          <label className="block space-y-1 text-sm text-slate-700">
            原因
            <select value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD_CLASS}>
              {DISPUTE_REASONS.map((r) => (
                <option key={r} value={r}>
                  {DISPUTE_REASON_LABEL[r] ?? r}
                </option>
              ))}
            </select>
          </label>
          <label className="block space-y-1 text-sm text-slate-700">
            描述（10–1000 字）
            <textarea rows={4} maxLength={1000} value={desc} onChange={(e) => setDesc(e.target.value)} className={FIELD_CLASS} />
          </label>
        </div>
      </Modal>

      {/* 取消订单弹窗 */}
      <Modal
        open={cancelOpen}
        title="取消订单"
        onClose={() => setCancelOpen(false)}
        footer={
          <>
            <Button onClick={() => setCancelOpen(false)}>再想想</Button>
            <Button variant="danger" loading={cancelling} onClick={doCancel}>
              确认取消
            </Button>
          </>
        }
      >
        <div className="grid gap-3.5">
          <label className="block space-y-1 text-sm text-slate-700">
            取消原因（必填，≤200 字）
            <textarea
              rows={3}
              maxLength={200}
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              className={FIELD_CLASS}
              placeholder="例如：临时有事，不办了"
            />
          </label>
          <p className="note" style={{ margin: 0 }}>
            取消后「悬赏 + 预算」全额退回钱包，该单的待处理投标会被自动拒绝；已有接单人后不能直接取消，请走申诉。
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
