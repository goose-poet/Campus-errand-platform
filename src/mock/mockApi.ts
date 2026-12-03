// 本地 mock 数据层 —— 仅用于后端 F13/F19/F21/F28/F33 尚未实现时的页面预览。
// 字段与 `backend/errand/serializers/*` 完全对齐；api.ts 里 USE_MOCK=false 即切换到真实后端。

import type {
  AdminStats,
  Bid,
  Dispute,
  Page,
  Review,
  TaskDetail,
  TaskStatus,
  User,
  WalletSummary,
  WalletTx,
} from '../types'

const MIN = 60 * 1000
const iso = (offsetMin: number) => new Date(Date.now() + offsetMin * MIN).toISOString()

export const DEMO_USERS: User[] = [
  { id: 1, username: 'student01', role: 'member', runner_status: 'unverified', balance_cents: 150000, credit_score: 100 },
  { id: 2, username: 'runner01', role: 'member', runner_status: 'approved', balance_cents: 8800, credit_score: 92 },
  { id: 3, username: 'runner02', role: 'member', runner_status: 'approved', balance_cents: 4200, credit_score: 88 },
  { id: 5, username: 'student03', role: 'member', runner_status: 'approved', balance_cents: 30000, credit_score: 95 },
  { id: 9, username: 'admin', role: 'admin', runner_status: 'unverified', balance_cents: 0, credit_score: 100 },
]

let currentUserId = 1
export function setMockUserId(id: number) {
  currentUserId = id
}

function viewer(): User {
  return DEMO_USERS.find((u) => u.id === currentUserId) ?? DEMO_USERS[0]
}

function baseTask(p: Partial<TaskDetail> & Pick<TaskDetail, 'id' | 'title' | 'category' | 'status'>): TaskDetail {
  return {
    requester_id: 1,
    requester_name: 'student01',
    runner_id: null,
    reward_cents: 600,
    est_cost_cents: 0,
    deadline: iso(40),
    urgency: 'normal',
    created_at: iso(-25),
    pending_bids: 0,
    minutes_left: 40,
    description: null,
    pickup_location: '一食堂 2 楼',
    dropoff_location: '梅园宿舍 3 栋',
    accepted_at: null,
    completed_at: null,
    cancelled_at: null,
    cancel_reason: null,
    version: 0,
    print_pages: null,
    print_copies: 1,
    print_color: 'bw',
    print_paper: 'A4',
    print_duplex: true,
    print_price_cents: null,
    items: [],
    timeline: [],
    contact_phone: '138****0001',
    my_bid: null,
    has_review: false,
    next_statuses: [],
    ...p,
  }
}

const tasks: Record<number, TaskDetail> = {
  101: baseTask({
    id: 101, title: '帮带食堂三楼的麻辣香锅', category: 'food', status: 'open',
    reward_cents: 600, est_cost_cents: 3500, pending_bids: 2, minutes_left: 34,
    description: '微辣，不要香菜，送到梅园宿舍 3 栋 502。',
    items: [
      { id: 1, item_name: '麻辣香锅', quantity: 1, unit_price_cents: 3000, line_total_cents: 3000, note: null },
      { id: 2, item_name: '米饭', quantity: 2, unit_price_cents: 250, line_total_cents: 500, note: null },
    ],
    timeline: [{ id: 1, actor_id: 1, from_status: null, to_status: 'open', note: '订单发布', created_at: iso(-25) }],
  }),
  102: baseTask({
    id: 102, title: '打印 40 页课程讲义（双面）', category: 'print', status: 'open',
    requester_id: 5, requester_name: 'student03', reward_cents: 800, est_cost_cents: 800,
    pending_bids: 1, minutes_left: 52, pickup_location: '图书馆 1 楼文印室', dropoff_location: '信息楼 412',
    print_pages: 40, print_price_cents: 800, print_duplex: true,
    description: '黑白双面，装订成册。',
    items: [{ id: 3, item_name: 'A4 文印', quantity: 1, unit_price_cents: 800, line_total_cents: 800, note: null }],
  }),
  103: baseTask({
    id: 103, title: '校医院帮取感冒药', category: 'medicine', status: 'matched',
    runner_id: 2, reward_cents: 1000, est_cost_cents: 4500, minutes_left: 20, urgency: 'urgent',
    description: '校医院已开好处方，凭学号取药。',
    items: [{ id: 4, item_name: '感冒药', quantity: 1, unit_price_cents: 4500, line_total_cents: 4500, note: null }],
    timeline: [
      { id: 2, actor_id: 1, from_status: null, to_status: 'open', note: '订单发布', created_at: iso(-40) },
      { id: 3, actor_id: 1, from_status: 'open', to_status: 'matched', note: 'runner01 被选中', created_at: iso(-15) },
    ],
  }),
  104: baseTask({
    id: 104, title: '取图书馆预约的 3 本教材', category: 'document', status: 'delivering',
    requester_id: 5, requester_name: 'student03', runner_id: 2, reward_cents: 500, minutes_left: 8,
    timeline: [
      { id: 4, actor_id: 5, from_status: 'open', to_status: 'matched', note: '', created_at: iso(-50) },
      { id: 5, actor_id: 2, from_status: 'matched', to_status: 'purchasing', note: '已取到书', created_at: iso(-20) },
      { id: 6, actor_id: 2, from_status: 'purchasing', to_status: 'delivering', note: '正在配送', created_at: iso(-5) },
    ],
  }),
  105: baseTask({
    id: 105, title: '代买奶茶两杯', category: 'food', status: 'completed',
    runner_id: 2, reward_cents: 400, est_cost_cents: 3000, minutes_left: -120, has_review: false,
    completed_at: iso(-130),
    items: [{ id: 5, item_name: '奶茶', quantity: 2, unit_price_cents: 1500, line_total_cents: 3000, note: null }],
    timeline: [
      { id: 7, actor_id: 1, from_status: 'open', to_status: 'matched', note: '', created_at: iso(-200) },
      { id: 8, actor_id: 1, from_status: 'delivering', to_status: 'completed', note: '确认收货', created_at: iso(-130) },
    ],
  }),
  106: baseTask({
    id: 106, title: '打印实验报告 12 页', category: 'print', status: 'completed',
    runner_id: 3, reward_cents: 500, est_cost_cents: 240, minutes_left: -300, has_review: true,
    completed_at: iso(-310), print_pages: 12, print_price_cents: 240, print_duplex: false,
    timeline: [
      { id: 9, actor_id: 1, from_status: 'open', to_status: 'matched', note: '', created_at: iso(-400) },
      { id: 10, actor_id: 1, from_status: 'delivering', to_status: 'completed', note: '确认收货', created_at: iso(-310) },
    ],
  }),
  107: baseTask({
    id: 107, title: '代买 U 盘 64G', category: 'other', status: 'disputed',
    runner_id: 3, reward_cents: 600, est_cost_cents: 5000, minutes_left: -60,
    description: '东门数码店买一个 U 盘。',
    items: [{ id: 6, item_name: 'U 盘 64G', quantity: 1, unit_price_cents: 5000, line_total_cents: 5000, note: null }],
    timeline: [
      { id: 11, actor_id: 1, from_status: 'open', to_status: 'matched', note: '', created_at: iso(-300) },
      { id: 12, actor_id: 1, from_status: 'delivering', to_status: 'disputed', note: '物品损坏', created_at: iso(-60) },
    ],
  }),
}

const bids: Bid[] = [
  { id: 1, task_id: 101, runner_id: 2, runner_name: 'runner01', runner_rating: 4.8, quoted_fee_cents: 600, eta_minutes: 15, status: 'pending' },
  { id: 2, task_id: 101, runner_id: 3, runner_name: 'runner02', runner_rating: 4.6, quoted_fee_cents: 550, eta_minutes: 20, status: 'pending' },
  { id: 3, task_id: 102, runner_id: 2, runner_name: 'runner01', runner_rating: 4.8, quoted_fee_cents: 800, eta_minutes: 25, status: 'pending' },
]

const txs: WalletTx[] = [
  { id: 1, task_id: null, kind: 'topup', amount_cents: 100000, balance_after_cents: 150000, created_at: iso(-600) },
  { id: 2, task_id: 101, kind: 'escrow_freeze', amount_cents: -4100, balance_after_cents: 145900, created_at: iso(-25) },
  { id: 3, task_id: null, kind: 'refund', amount_cents: 3000, balance_after_cents: 148900, created_at: iso(-22) },
  { id: 4, task_id: 105, kind: 'escrow_release_in', amount_cents: 3400, balance_after_cents: 152300, created_at: iso(-130) },
]

const disputes: Dispute[] = [
  { id: 1, task_id: 107, task_title: '代买 U 盘 64G', reason: 'damaged', description: '收到的 U 盘外壳开裂，无法正常使用。', status: 'open', resolution_note: null, created_at: iso(-60), pending_hours: 1 },
  { id: 2, task_id: 104, task_title: '取图书馆预约的 3 本教材', reason: 'wrong_item', description: '预约的教材少了一本。', status: 'reviewing', resolution_note: null, created_at: iso(-90), pending_hours: 1.5 },
]

function nextStatuses(task: TaskDetail, u: User): TaskStatus[] {
  if (task.status === 'matched' && task.runner_id === u.id) return ['purchasing']
  if (task.status === 'purchasing' && task.runner_id === u.id) return ['delivering']
  if (task.status === 'delivering' && task.requester_id === u.id) return ['completed']
  return []
}

function withViewer(task: TaskDetail, u: User): TaskDetail {
  const isParty = u.id === task.requester_id || u.id === task.runner_id
  const myBid = bids.find((b) => b.task_id === task.id && b.runner_id === u.id) ?? null
  return {
    ...task,
    contact_phone: isParty ? task.contact_phone : null,
    my_bid: myBid,
    next_statuses: nextStatuses(task, u),
  }
}

function summary(task: TaskDetail): TaskDetail {
  return task
}

function pageOf<T>(rows: T[], page = 1, pageSize = 20): Page<T> {
  const start = (page - 1) * pageSize
  return { count: rows.length, page, page_size: pageSize, results: rows.slice(start, start + pageSize) }
}

const delay = (ms = 120) => new Promise((r) => setTimeout(r, ms))

export async function mockRequest<T>(method: string, path: string, _token: string, body?: unknown): Promise<T> {
  await delay()
  const u = viewer()
  const [pathname, queryStr] = path.split('?')
  const query = new URLSearchParams(queryStr ?? '')

  const detail = pathname.match(/^tasks\/(\d+)\/$/)
  const bidsOf = pathname.match(/^tasks\/(\d+)\/bids\/$/)
  const statusOf = pathname.match(/^tasks\/(\d+)\/status\/$/)
  const reviewOf = pathname.match(/^tasks\/(\d+)\/review\/$/)
  const disputeOf = pathname.match(/^tasks\/(\d+)\/disputes\/$/)
  const acceptOf = pathname.match(/^bids\/(\d+)\/accept\/$/)
  const resolveOf = pathname.match(/^admin\/disputes\/(\d+)\/resolve\/$/)

  const taskOf = (id: number): TaskDetail | undefined => tasks[id]

  if (pathname === 'auth/login/' && method === 'POST') {
    const p = body as { username?: string }
    const user = DEMO_USERS.find((x) => x.username === p?.username) ?? DEMO_USERS[0]
    currentUserId = user.id
    return { user, token: 'demo-token' } as T
  }
  if (pathname === 'auth/me/') {
    return u as T
  }
  if (pathname === 'auth/logout/') {
    return { detail: '已退出登录。' } as T
  }
  if (pathname === 'auth/register/' && method === 'POST') {
    const p = body as { username?: string }
    const user: User = { ...DEMO_USERS[0], username: p?.username ?? 'newuser', id: Date.now() % 100000 }
    currentUserId = user.id
    return { user, token: 'demo-token' } as T
  }

  if (detail) {
    const t = taskOf(Number(detail[1]))
    if (!t) throw { code: 'NOT_FOUND', message: '订单不存在' }
    return withViewer(t, u) as T
  }
  if (bidsOf && method === 'GET') {
    return bids.filter((b) => b.task_id === Number(bidsOf[1])) as T
  }
  if (bidsOf && method === 'POST') {
    const id = Number(bidsOf[1])
    const p = body as { eta_minutes: number; quoted_fee_cents?: number; message?: string }
    const bid: Bid = {
      id: Date.now(), task_id: id, runner_id: u.id, runner_name: u.username,
      runner_rating: 4.7, quoted_fee_cents: p.quoted_fee_cents ?? null,
      eta_minutes: p.eta_minutes, status: 'pending',
    }
    bids.push(bid)
    if (tasks[id]) tasks[id].pending_bids += 1
    return bid as T
  }
  if (acceptOf && method === 'POST') {
    const bid = bids.find((b) => b.id === Number(acceptOf[1]))
    if (!bid) throw { code: 'NOT_FOUND', message: '投标不存在' }
    const t = tasks[bid.task_id ?? 0]
    if (!t) throw { code: 'NOT_FOUND', message: '订单不存在' }
    if (t.status !== 'open') throw { code: 'INVALID_STATE', message: '订单已被接单' }
    bid.status = 'accepted'
    bids.forEach((b) => {
      if (b.task_id === bid.task_id && b.id !== bid.id && b.status === 'pending') b.status = 'rejected'
    })
    t.status = 'matched'
    t.runner_id = bid.runner_id
    t.timeline.push({ id: Date.now(), actor_id: u.id, from_status: 'open', to_status: 'matched', note: `${bid.runner_name} 被选中`, created_at: iso(0) })
    return withViewer(t, u) as T
  }
  if (statusOf && method === 'POST') {
    const t = taskOf(Number(statusOf[1]))
    if (!t) throw { code: 'NOT_FOUND', message: '订单不存在' }
    const to = (body as { to_status: TaskStatus }).to_status
    const from = t.status
    t.status = to
    if (to === 'completed') { t.completed_at = iso(0); t.has_review = false }
    t.timeline.push({ id: Date.now(), actor_id: u.id, from_status: from, to_status: to, note: (body as { note?: string }).note ?? null, created_at: iso(0) })
    return withViewer(t, u) as T
  }
  if (reviewOf && method === 'POST') {
    const t = taskOf(Number(reviewOf[1]))
    if (!t) throw { code: 'NOT_FOUND', message: '订单不存在' }
    if (t.has_review) throw { code: 'DUPLICATE', message: '该订单已评价' }
    t.has_review = true
    const p = body as { rating: number; tags?: string[]; comment?: string }
    const review: Review = { id: Date.now(), task_id: t.id, rating: p.rating, tags: p.tags ?? [], comment: p.comment ?? null, created_at: iso(0) }
    return review as T
  }
  if (disputeOf && method === 'POST') {
    const t = taskOf(Number(disputeOf[1]))
    if (!t) throw { code: 'NOT_FOUND', message: '订单不存在' }
    t.status = 'disputed'
    const p = body as { reason: string; description: string }
    t.timeline.push({ id: Date.now(), actor_id: u.id, from_status: 'delivering', to_status: 'disputed', note: p.reason, created_at: iso(0) })
    const d: Dispute = { id: Date.now(), task_id: t.id, task_title: t.title, reason: p.reason as Dispute['reason'], description: p.description, status: 'open', resolution_note: null, created_at: iso(0), pending_hours: 0 }
    return d as T
  }
  if (pathname === 'tasks/mine/') {
    const role = query.get('role') ?? 'requester'
    const rows = Object.values(tasks)
      .filter((t) => (role === 'runner' ? t.runner_id === u.id : t.requester_id === u.id))
      .map((t) => summary(withViewer(t, u)))
    return pageOf(rows, Number(query.get('page') ?? 1)) as T
  }
  if (pathname === 'tasks/') {
    const rows = Object.values(tasks).filter((t) => t.status === 'open').map((t) => summary(withViewer(t, u)))
    return pageOf(rows, Number(query.get('page') ?? 1)) as T
  }
  if (pathname === 'wallet/') {
    const w: WalletSummary = { balance_cents: u.balance_cents, escrow_cents: 4100, income_cents: 3400, expense_cents: 0 }
    return w as T
  }
  if (pathname === 'wallet/transactions/') {
    const kind = query.get('kind')
    const rows = kind ? txs.filter((t) => t.kind === kind) : txs
    return pageOf(rows, Number(query.get('page') ?? 1)) as T
  }
  if (pathname === 'wallet/topup/' && method === 'POST') {
    const amt = (body as { amount_cents: number }).amount_cents
    u.balance_cents += amt
    const w: WalletSummary = { balance_cents: u.balance_cents, escrow_cents: 4100, income_cents: 3400, expense_cents: 0 }
    return w as T
  }
  if (pathname === 'admin/stats/') {
    const stats: AdminStats = {
      total_tasks: 500,
      completion_rate: 72.5,
      late_rate: 8.3,
      gmv_cents: 1265000,
      commission_cents: 126500,
      daily: Array.from({ length: 30 }, (_, i) => {
        const d = new Date(Date.now() - (29 - i) * 86400000)
        return { date: `${d.getMonth() + 1}/${d.getDate()}`, total: 10 + ((i * 7) % 25), completed: 6 + ((i * 5) % 18), cancelled: 1 + (i % 3), completion_rate: 60 + ((i * 3) % 30) }
      }),
      categories: [
        { category: 'food', total: 180, completed: 130, completion_rate: 72.2, late: 12, late_rate: 9.2, avg_fulfilment_minutes: 32.5 },
        { category: 'print', total: 120, completed: 95, completion_rate: 79.2, late: 6, late_rate: 6.3, avg_fulfilment_minutes: 28.1 },
        { category: 'medicine', total: 70, completed: 55, completion_rate: 78.6, late: 4, late_rate: 7.3, avg_fulfilment_minutes: 41.2 },
        { category: 'document', total: 90, completed: 62, completion_rate: 68.9, late: 9, late_rate: 14.5, avg_fulfilment_minutes: 35.0 },
        { category: 'other', total: 40, completed: 20, completion_rate: 50.0, late: 5, late_rate: 25.0, avg_fulfilment_minutes: 48.3 },
      ],
      disputes,
    }
    return stats as T
  }
  if (resolveOf && method === 'POST') {
    const d = disputes.find((x) => x.id === Number(resolveOf[1]))
    if (!d) throw { code: 'NOT_FOUND', message: '纠纷不存在' }
    const p = body as { action: string; note: string }
    d.status = p.action === 'refund' ? 'refunded' : p.action === 'release' ? 'released' : 'rejected'
    d.resolution_note = p.note
    return d as T
  }

  throw { code: 'NOT_FOUND', message: '未知接口：' + pathname }
}
