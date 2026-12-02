import { useCallback, useEffect, useState } from 'react'
import { acceptBid, ApiError, getTask, listBids, submitBid } from '../services/api'
import BidList, { money } from '../components/task/BidList'
import type { Bid, Session, TaskDetail } from '../types'

const states: Record<string, string> = {open:'招募中', matched:'已匹配', purchasing:'采购中',
  delivering:'配送中', completed:'已完成', cancelled:'已取消', expired:'已过期', disputed:'申诉中'}

export default function TaskDetailPage({ taskId, session }: {taskId: number; session: Session}) {
  const [page, setPage] = useState<{task: TaskDetail; bids: Bid[]}>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState<Bid | null>(null)
  const load = useCallback(async () => {
    const [task, bids] = await Promise.all([getTask(session.token, taskId), listBids(session.token, taskId)])
    setPage({task, bids})
  }, [taskId, session.token])
  useEffect(() => { load().catch(e => setError(e.message)) }, [load])

  async function act(write: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try {
      await write()
      setConfirm(null)
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : '请求失败，请刷新。')
      if (e instanceof ApiError && ['DUPLICATE', 'INVALID_STATE'].includes(e.code)) {
        setConfirm(null)
        try { await load() } catch { setError('请重新加载订单。') }
      }
    } finally { setBusy(false) }
  }
  if (!page) return <p role="status">{error || '正在读取订单…'}</p>
  const {task, bids} = page
  const owner = session.user.id === task.requester_id
  const mayBid = !owner && !task.my_bid && task.status === 'open' &&
    new Date(task.deadline).getTime() > Date.now() && session.user.runner_status === 'approved' &&
    session.user.credit_score >= 60
  return <>
    <header><p>订单 #{task.id} · {states[task.status] || task.status}</p><h1>{task.title}</h1>
      <p>{task.pickup_location} → {task.dropoff_location}</p><p>悬赏 <strong>{money(task.reward_cents)} 元</strong></p></header>
    {error && <p role="alert">{error}</p>}
    <section><h2>{owner ? '收到的投标' : '我的投标'}</h2>
      <BidList bids={bids} reward={task.reward_cents} canSelect={owner && task.status === 'open'}
        busy={busy} onSelect={setConfirm}/>
      {confirm && <div role="group" aria-label="确认选人"><p>选中 {confirm.runner_name}？其余投标将被拒绝，托管资金保留至完成。</p>
        <button disabled={busy} onClick={() => act(() => acceptBid(session.token, confirm.id))}>确认选中</button>
        <button disabled={busy} onClick={() => setConfirm(null)}>返回</button></div>}
    </section>
    {mayBid && <section><h2>提交投标</h2><form onSubmit={event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      const quote = String(data.get('quote') || '').trim()
      act(() => submitBid(session.token, taskId, {
        eta_minutes: Number(data.get('eta')), message: String(data.get('message') || ''),
        ...(quote ? {quoted_fee_cents: Math.round(Number(quote) * 100)} : {}),
      }))
    }}>
      <label>预计用时（分钟）<input type="number" name="eta" min="1" max="600" required /></label>
      <label>报价（元，留空按悬赏）<input type="number" name="quote" min="0.01"
        onInvalid={event => {
          const input = event.currentTarget
          if (input.validity.rangeOverflow) input.setCustomValidity('报价超过订单悬赏。')
        }}
        onInput={event => event.currentTarget.setCustomValidity('')}
        max={money(task.reward_cents)} step="0.01" defaultValue={money(task.reward_cents)}/></label>
      <label>留言（选填）<input name="message" maxLength={255}/></label>
      <button disabled={busy}>提交投标</button>
    </form></section>}
  </>
}
