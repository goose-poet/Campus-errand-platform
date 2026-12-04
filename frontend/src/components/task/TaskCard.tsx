import { Link } from 'react-router-dom';

import type { TaskSummary } from '../../types';
import {
  categoryMeta,
  formatLeft,
  formatMoney,
  isOpenAndLive,
  statusMeta,
  urgencyMeta,
} from '../../utils/format';
import Badge from '../common/Badge';

/**
 * 广场卡片。字段严格对齐后端的 TaskSummary —— 注意没有取货/送达地点，
 * 也没有 requester_credit 的保证（F12 不返回这个字段）。
 */
export default function TaskCard({ task }: { task: TaskSummary }) {
  const category = categoryMeta[task.category];
  const status = statusMeta[task.status];
  const urgency = urgencyMeta[task.urgency];
  const live = isOpenAndLive(task);
  const total = task.reward_cents + task.est_cost_cents;

  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-2">
          <span className="text-xl leading-none" aria-hidden="true">
            {category.icon}
          </span>
          <h3 className="line-clamp-2 text-[15px] font-semibold leading-snug text-slate-900">
            {task.title}
          </h3>
        </div>
        <Badge tone={status.tone}>{status.label}</Badge>
      </div>

      <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="text-lg font-semibold tabular-nums text-rose-600">
          {formatMoney(task.reward_cents)}
        </span>
        <span className="text-xs text-slate-500">Reward</span>
        {task.est_cost_cents > 0 && (
          <span className="text-xs text-slate-500">
            Budget {formatMoney(task.est_cost_cents)}
          </span>
        )}
        <span className="ml-auto text-xs text-slate-400">
          Escrow {formatMoney(total)}
        </span>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
        <Badge tone="gray">{category.label}</Badge>
        {task.urgency === 'urgent' && <Badge tone={urgency.tone}>{urgency.label}</Badge>}
        <span>{task.pending_bids} bids</span>
        <span className="ml-auto tabular-nums">{formatLeft(task.minutes_left)}</span>
      </div>

      <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5 text-xs text-slate-500">
        <span className="truncate">
          {task.requester_name}
          {typeof task.requester_credit === 'number' && (
            <span className="ml-1 text-slate-400">Credit {task.requester_credit}</span>
          )}
        </span>
        {live ? (
          <span className="font-medium text-brand-600">View details →</span>
        ) : (
          <span className="text-slate-400">Deadline passed</span>
        )}
      </div>
    </>
  );

  const shell =
    'block rounded-2xl border border-slate-200 bg-white p-4 shadow-card transition';

  if (!live) {
    // 超时 / 非开放状态的单子置灰且不可点，避免用户点进一个不能操作的详情页。
    return (
      <div className={`${shell} cursor-not-allowed opacity-60`} aria-disabled="true">
        {body}
      </div>
    );
  }

  return (
    <Link to={`/tasks/${task.id}`} className={`${shell} hover:-translate-y-0.5 hover:border-brand-200`}>
      {body}
    </Link>
  );
}
