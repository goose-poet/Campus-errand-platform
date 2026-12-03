// 契约类型 —— 对齐后端 `backend/errand/models.py`（TextChoices）与序列化器字段。
// 任务 E2 名义交付；本文件夹给出后端一致版本，供 F 落地，E 承接人接手后以此为准合并。

// ---- 枚举（= 后端 TextChoices.values） ----
export type Role = 'member' | 'admin'
export type RunnerStatus = 'unverified' | 'pending' | 'approved' | 'suspended'
export type Category = 'food' | 'medicine' | 'print' | 'document' | 'other'
export type TaskStatus =
  | 'open' | 'matched' | 'purchasing' | 'delivering'
  | 'completed' | 'cancelled' | 'expired' | 'disputed'
export type Urgency = 'normal' | 'urgent'
export type BidStatus = 'pending' | 'accepted' | 'rejected' | 'withdrawn'
export type TxKind = 'topup' | 'escrow_freeze' | 'escrow_release_in' | 'commission' | 'refund' | 'adjust'
export type DisputeStatus = 'open' | 'reviewing' | 'refunded' | 'released' | 'rejected'
export type DisputeReason = 'not_delivered' | 'wrong_item' | 'damaged' | 'late' | 'other'
export type PrintColor = 'bw' | 'color'
export type PrintPaper = 'A4' | 'A3'

// ---- 账号 ----
export interface User {
  id: number
  username: string
  role: Role
  runner_status: RunnerStatus
  balance_cents: number
  credit_score: number
}
export interface Session {
  user: User
  token: string
}

// ---- 投标（BidSerializer） ----
export interface Bid {
  id: number
  runner_id: number
  runner_name: string
  runner_rating: number
  quoted_fee_cents: number | null
  eta_minutes: number
  status: BidStatus
  task_id?: number
}

// ---- 订单 ----
export interface TaskItem {
  id: number
  item_name: string
  quantity: number
  unit_price_cents: number
  line_total_cents: number
  note: string | null
}

export interface TaskLog {
  id: number
  actor_id: number | null
  from_status: TaskStatus | null
  to_status: TaskStatus
  note: string | null
  created_at: string
}

// 广场 / 我的列表行（Q1/Q3 投影）
export interface TaskSummary {
  id: number
  title: string
  category: Category
  status: TaskStatus
  reward_cents: number
  est_cost_cents: number
  deadline: string
  urgency: Urgency
  created_at: string
  requester_id: number
  requester_name: string
  requester_credit?: number
  pending_bids: number
  minutes_left: number
}

// 详情（task_detail_data + detail_viewer_fields）
export interface TaskDetail extends TaskSummary {
  description: string | null
  pickup_location: string
  dropoff_location: string
  runner_id: number | null
  accepted_at: string | null
  completed_at: string | null
  cancelled_at: string | null
  cancel_reason: string | null
  version: number
  print_pages: number | null
  print_copies: number
  print_color: PrintColor
  print_paper: PrintPaper
  print_duplex: boolean
  print_price_cents: number | null
  items: TaskItem[]
  timeline: TaskLog[]
  contact_phone: string | null
  my_bid: Bid | null
  has_review: boolean
  next_statuses: TaskStatus[]
}

// ---- 钱包（F23–F25） ----
export interface WalletSummary {
  balance_cents: number
  escrow_cents: number
  income_cents: number
  expense_cents: number
}
export interface WalletTx {
  id: number
  task_id: number | null
  kind: TxKind
  amount_cents: number
  balance_after_cents: number
  created_at: string
}

// ---- 评价 / 纠纷 ----
export interface Review {
  id: number
  task_id: number
  rating: number
  tags: string[]
  comment: string | null
  created_at: string
}
export interface Dispute {
  id: number
  task_id: number
  task_title: string
  reason: DisputeReason
  description: string
  status: DisputeStatus
  resolution_note: string | null
  created_at: string
  pending_hours: number
}

// ---- 后台（D11 admin_stats，含纠纷队列，与 D10/D11 对齐） ----
export interface DailyMetric {
  date: string
  total: number
  completed: number
  cancelled: number
  completion_rate: number
}
export interface CategoryMetric {
  category: Category
  total: number
  completed: number
  completion_rate: number
  late: number
  late_rate: number
  avg_fulfilment_minutes: number
}
export interface AdminStats {
  total_tasks: number
  completion_rate: number
  late_rate: number
  gmv_cents: number
  commission_cents: number
  daily: DailyMetric[]
  categories: CategoryMetric[]
  disputes: Dispute[]
}

// ---- 通用 ----
export interface Page<T> {
  count: number
  page: number
  page_size: number
  results: T[]
}
