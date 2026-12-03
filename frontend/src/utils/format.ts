/**
 * 全站展示口径的唯一来源。放到 frontend/src/utils/format.ts。
 * F 的 Badge / StatusStepper / TaskTimeline 全部从这里取文案与颜色，保证语气一致。
 */
import type { BidStatus, Category, TaskStatus, TxKind, Urgency } from '../types';

export type Tone = 'green' | 'blue' | 'amber' | 'red' | 'gray' | 'violet';

/** 分 → ¥ 显示。加千分位是为了后台统计页的万级金额。 */
export function formatMoney(cents: number | null | undefined): string {
  if (cents === null || cents === undefined || Number.isNaN(cents)) return '—';
  const sign = cents < 0 ? '-' : '';
  const abs = Math.abs(cents);
  const yuan = Math.floor(abs / 100);
  const fen = String(abs % 100).padStart(2, '0');
  return `${sign}¥${yuan.toLocaleString('zh-CN')}.${fen}`;
}

/** 分 → 纯数字（用于 input value），不带动符号。 */
export function centsToInput(cents: number | null | undefined): string {
  if (cents === null || cents === undefined) return '';
  return (cents / 100).toFixed(2);
}

/**
 * 「元」字符串 → 整数分。不要写 Math.round(parseFloat(s) * 100)：
 * 0.29 * 100 === 28.999999999999996，四舍五入能救，但 1.15 之类会在对账时差 1 分。
 */
export function toCents(input: string): number {
  const cleaned = input.trim().replace(/[^\d.]/g, '');
  if (!cleaned) return Number.NaN;
  const [whole, frac = ''] = cleaned.split('.');
  const yuan = Number(whole || 0);
  const fen = Number((frac + '00').slice(0, 2));
  if (Number.isNaN(yuan) || Number.isNaN(fen)) return Number.NaN;
  return yuan * 100 + fen;
}

/** 剩余时间。minutes_left 由服务端算好，前端只负责措辞，绝不自己拿 deadline 求差。 */
export function formatLeft(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return '—';
  if (minutes <= 0) return '已结束';
  if (minutes < 60) return `还剩 ${minutes} 分钟`;
  if (minutes < 1440) {
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return m ? `还剩 ${h} 小时 ${m} 分` : `还剩 ${h} 小时`;
  }
  return `还剩 ${Math.floor(minutes / 1440)} 天`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} `
    + `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** datetime-local 输入框需要的格式：YYYY-MM-DDTHH:mm */
export function toDatetimeLocal(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
    + `T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export const statusMeta: Record<TaskStatus, { label: string; tone: Tone; desc: string }> = {
  open: { label: '招募中', tone: 'green', desc: '等待跑腿员投标' },
  matched: { label: '已匹配', tone: 'blue', desc: '已选定跑腿员' },
  purchasing: { label: '采购中', tone: 'blue', desc: '跑腿员正在购买' },
  delivering: { label: '配送中', tone: 'violet', desc: '跑腿员正在送达' },
  completed: { label: '已完成', tone: 'green', desc: '已确认收货并结算' },
  cancelled: { label: '已取消', tone: 'gray', desc: '订单已取消并退款' },
  expired: { label: '已过期', tone: 'gray', desc: '超过截止时间无人接单' },
  disputed: { label: '申诉中', tone: 'red', desc: '等待管理员裁决' },
};

export const categoryMeta: Record<Category, { label: string; icon: string }> = {
  food: { label: '餐饮', icon: '🍜' },
  medicine: { label: '药品', icon: '💊' },
  print: { label: '文印', icon: '🖨️' },
  document: { label: '文件', icon: '📄' },
  other: { label: '其他', icon: '📦' },
};

export const urgencyMeta: Record<Urgency, { label: string; tone: Tone }> = {
  normal: { label: '普通', tone: 'gray' },
  urgent: { label: '加急', tone: 'amber' },
};

export const bidStatusMeta: Record<BidStatus, { label: string; tone: Tone }> = {
  pending: { label: '待选择', tone: 'amber' },
  accepted: { label: '已中选', tone: 'green' },
  rejected: { label: '未中选', tone: 'gray' },
  withdrawn: { label: '已撤回', tone: 'gray' },
};

export const txKindMeta: Record<TxKind, { label: string; tone: Tone }> = {
  topup: { label: '充值', tone: 'blue' },
  escrow_freeze: { label: '冻结托管', tone: 'amber' },
  escrow_release_in: { label: '跑腿收入', tone: 'green' },
  commission: { label: '平台佣金', tone: 'violet' },
  refund: { label: '退款', tone: 'green' },
  adjust: { label: '调整', tone: 'gray' },
};

/** 订单卡片上可点的条件：只有未截止的 open 单能进详情下单。 */
export const isOpenAndLive = (t: { status: TaskStatus; minutes_left: number }) =>
  t.status === 'open' && t.minutes_left > 0;
