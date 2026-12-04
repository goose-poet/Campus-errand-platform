import type { DisputeReason, DisputeStatus, TaskStatus, TxKind } from '../types'

/** 元 → 整数分（规避浮点误差） */
export function toCents(yuan: number): number {
  return Math.round(yuan * 100)
}

/** 整数分 → 展示金额字符串（两位小数，负号前置） */
export function formatMoney(cents: number): string {
  return (cents / 100).toFixed(2)
}

/** 剩余分钟 → 友好文案（负数视为已截止） */
export function formatLeft(minutes: number): string {
  if (minutes < 0) return '已截止'
  if (minutes < 1) return '不足 1 分钟'
  if (minutes < 60) return `${Math.ceil(minutes)} 分钟`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时`
  return `${Math.floor(hours / 24)} 天`
}

export interface StatusMeta {
  label: string
  className: string
}

const STATUS_META: Record<TaskStatus, StatusMeta> = {
  open: { label: '招募中', className: 'b-open' },
  matched: { label: '已匹配', className: 'b-matched' },
  purchasing: { label: '采购中', className: 'b-purchasing' },
  delivering: { label: '配送中', className: 'b-delivering' },
  completed: { label: '已完成', className: 'b-completed' },
  cancelled: { label: '已取消', className: 'b-cancelled' },
  expired: { label: '已过期', className: 'b-expired' },
  disputed: { label: '申诉中', className: 'b-disputed' },
}

export function statusMeta(status: TaskStatus): StatusMeta {
  return STATUS_META[status] ?? { label: status, className: 'b-cancelled' }
}

export const BID_STATUS_META: Record<string, StatusMeta> = {
  pending: { label: '待选择', className: 'b-pending' },
  accepted: { label: '已中选', className: 'b-accepted' },
  rejected: { label: '未中选', className: 'b-rejected' },
  withdrawn: { label: '已撤回', className: 'b-withdrawn' },
}

export const CATEGORY_LABEL: Record<string, string> = {
  food: '餐饮代购',
  medicine: '药品代买',
  print: '文印打印',
  document: '文件配送',
  other: '其他',
}

export const TX_KIND_LABEL: Record<TxKind | string, string> = {
  topup: '充值',
  escrow_freeze: '托管冻结',
  escrow_release_in: '收入到账',
  commission: '平台佣金',
  refund: '退款',
  adjust: '人工调整',
}

export const DISPUTE_REASON_LABEL: Record<DisputeReason | string, string> = {
  not_delivered: '未送达',
  wrong_item: '物品不符',
  damaged: '物品损坏',
  late: '超时',
  other: '其他',
}

export const DISPUTE_STATUS_LABEL: Record<DisputeStatus | string, string> = {
  open: '待处理',
  reviewing: '审理中',
  refunded: '已退款',
  released: '已放款',
  rejected: '已驳回',
}
