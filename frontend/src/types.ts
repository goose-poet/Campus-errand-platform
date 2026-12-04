/**
 * 与后端序列化器逐字对齐的类型定义（据 part-A 分支 2026-12-02 的代码核出，非照抄开发方案）。
 * 直接放到 frontend/src/types.ts 使用。
 *
 * 三条铁律：
 *   1. 金额一律整数「分」，字段名以 _cents 结尾，前端永不出现浮点金额。
 *   2. 可空字段照抄序列化器，漏写 | null 会让 F 的代码在运行时才炸。
 *   3. 这个文件 F 只能往后追加，不能改已有字段——改了要通知 F。
 */

export type Role = 'member' | 'admin';
export type RunnerStatus = 'unverified' | 'pending' | 'approved' | 'suspended';
export type Category = 'food' | 'medicine' | 'print' | 'document' | 'other';
export type TaskStatus =
  | 'open' | 'matched' | 'purchasing' | 'delivering'
  | 'completed' | 'cancelled' | 'expired' | 'disputed';
export type Urgency = 'normal' | 'urgent';
export type BidStatus = 'pending' | 'accepted' | 'rejected' | 'withdrawn';
export type TxKind =
  | 'topup' | 'escrow_freeze' | 'escrow_release_in' | 'commission' | 'refund' | 'adjust';
export type PrintColor = 'bw' | 'color';
export type PrintPaper = 'A4' | 'A3';

/** GET /api/auth/me/ 与登录/注册响应里的 user —— 只有这 6 个字段。 */
export interface User {
  id: number;
  username: string;
  role: Role;
  runner_status: RunnerStatus;
  balance_cents: number;
  credit_score: number;
}

/** POST /api/auth/login/ 与 /api/auth/register/ 的响应。字段名是 token，不是 key。 */
export interface AuthResult {
  user: User;
  token: string;
}

/** F08 / F12 列表项。注意 my_tasks 不返回 requester_credit，所以它是可选的。 */
export interface TaskSummary {
  id: number;
  title: string;
  category: Category;
  status: TaskStatus;
  reward_cents: number;
  est_cost_cents: number;
  deadline: string;        // ISO 8601（DRF 渲染）
  urgency: Urgency;
  created_at: string;
  requester_id: number;
  requester_name: string;
  requester_credit?: number; // F08 有，F12 没有
  pending_bids: number;
  minutes_left: number;    // 服务端算好，可能为负
}

export interface TaskItem {
  id: number;
  item_name: string;
  quantity: number;
  unit_price_cents: number;
  line_total_cents: number;
  note: string | null;
}

export interface TimelineEntry {
  id: number;
  actor_id: number | null;
  from_status: TaskStatus | null;
  to_status: TaskStatus;
  note: string | null;
  created_at: string;
}

export interface Bid {
  id: number;
  runner_id: number;
  runner_name: string;
  runner_rating: number;
  quoted_fee_cents: number | null; // null = 按悬赏结算
  eta_minutes: number;
  status: BidStatus;
}

/** GET /api/tasks/{id}/ 以及建单/取消/选中后的响应集合。 */
export interface TaskDetail {
  id: number;
  title: string;
  description: string | null;
  category: Category;
  pickup_location: string;
  dropoff_location: string;
  status: TaskStatus;
  urgency: Urgency;
  requester_id: number;
  runner_id: number | null;
  reward_cents: number;
  est_cost_cents: number;
  deadline: string;
  accepted_at: string | null;
  created_at: string;
  completed_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string | null;
  version: number;
  // ★ 只有 pages 与 price 可空；copies/color/duplex/paper 在非文印单上仍是默认值
  //   (1 / 'bw' / true / 'A4')，所以 F 的详情页必须用 category === 'print' 判断，
  //   不能用「字段是否为 null」判断。
  print_pages: number | null;
  print_copies: number;
  print_color: PrintColor;
  print_paper: PrintPaper;
  print_duplex: boolean;
  print_price_cents: number | null;
  pending_bids: number;
  minutes_left: number;
  items: TaskItem[];
  timeline: TimelineEntry[];
  contact_phone: string | null;
  my_bid: Bid | null;
  has_review: boolean;
  next_statuses: TaskStatus[];
}

/** 列表信封，四个列表接口共用这一个形状。 */
export interface Page<T> {
  count: number;
  page: number;
  page_size: number;
  results: T[];
}

export interface WalletSummary {
  balance_cents: number;
  escrow_cents: number;
  income_cents: number;
  expense_cents: number;
}

export interface WalletTx {
  id: number;
  task_id: number | null; // 充值为 null
  kind: TxKind;
  amount_cents: number;    // 带符号
  balance_after_cents: number;
  created_at: string;
}

export interface TaskItemInput {
  item_name: string;
  quantity: number;        // 1–99
  unit_price_cents: number; // 0–100000
  note?: string | null;
}

/**
 * 建单载荷。文印单额外 5 个字段，且 est_cost_cents 必须与服务端算价一致，否则 400：
 *   {"est_cost_cents": ["与服务器文印报价不一致。"]}
 */
export interface CreateTaskPayload {
  title: string;          // 2–120
  category: Category;
  pickup_location: string; // ≤120
  dropoff_location: string; // ≤120
  description?: string | null;
  contact_phone?: string | null; // 8–20
  reward_cents: number;    // 100–50000
  est_cost_cents?: number; // 0–200000
  deadline: string;        // 必须带 T 或空格 + 时间，纯日期会被 400
  urgency?: Urgency;
  items?: TaskItemInput[];
  // 仅 category === 'print'
  print_pages?: number;    // 1–1000
  print_copies?: number;   // 1–50
  print_color?: PrintColor;
  print_duplex?: boolean;
  print_paper?: PrintPaper;
}

export interface CreateTaskResult extends TaskDetail {
  wallet_balance_cents: number;
}

export interface CancelTaskResult extends TaskDetail {
  refund_cents: number;
}

/** 所有业务错误的响应体，HTTP 状态另给。DRF 原生 400 只有 {字段: [消息]}，没有 code。 */
export interface ApiErrorBody {
  code?: string;
  message?: string;
  fields?: Record<string, string | string[]>;
}

export interface BoardQuery {
  page?: number;
  page_size?: number;   // 1–50，默认 20
  category?: Category;
  urgency?: Urgency;
  status?: string;      // 逗号分隔，默认 open
  q?: string;
  sort?: 'latest' | 'reward' | 'deadline' | 'value';
}

// ---- 纠纷与后台统计 ----
export type DisputeStatus = 'open' | 'reviewing' | 'refunded' | 'released' | 'rejected';
export type DisputeReason = 'not_delivered' | 'wrong_item' | 'damaged' | 'late' | 'other';

export interface Dispute {
  id: number;
  task_id: number;
  task_title: string;
  reason: DisputeReason;
  description: string;
  status: DisputeStatus;
  resolution_note: string | null;
  created_at: string;
  pending_hours: number;
}

export interface DailyMetric {
  date: string;
  total: number;
  completed: number;
  cancelled: number;
  completion_rate: number;
}

export interface CategoryMetric {
  category: Category;
  total: number;
  completed: number;
  completion_rate: number;
  late: number;
  late_rate: number;
  avg_fulfilment_minutes: number;
}

export interface AdminStats {
  /** 全库累计单量 */
  total_tasks: number;
  /** 最新非空日期的单量 */
  today_tasks: number;
  /** 最新非空日期（YYYY-MM-DD） */
  kpi_date: string;
  /** KPI 统计窗口天数 */
  window_days: number;
  /** 窗口内订单数 */
  window_tasks: number;
  completion_rate: number;
  late_rate: number;
  gmv_cents: number;
  commission_cents: number;
  daily: DailyMetric[];
  categories: CategoryMetric[];
  disputes: Dispute[];
}
