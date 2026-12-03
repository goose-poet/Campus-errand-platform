import { useState } from 'react';
import { Link } from 'react-router-dom';

import Button from '../components/common/Button';
import { useToast } from '../components/common/Toast';
import TaskForm from '../components/task/TaskForm';
import { useAuth } from '../contexts/AuthContext';
import { ApiError, createTask } from '../services/api';
import type { CreateTaskPayload, CreateTaskResult } from '../types';
import { formatMoney } from '../utils/format';

export default function TaskCreatePage() {
  const { user, refreshUser } = useAuth();
  const toast = useToast();

  const [submitting, setSubmitting] = useState(false);
  const [created, setCreated] = useState<CreateTaskResult | null>(null);
  const [formKey, setFormKey] = useState(0);
  const [insufficient, setInsufficient] = useState(false);

  const handleSubmit = async (payload: CreateTaskPayload) => {
    setSubmitting(true);
    setInsufficient(false);

    try {
      const result = await createTask(payload);
      setCreated(result);
      toast.push('发布成功，悬赏已冻结', 'success');
      // 余额变了，顶栏要跟着变；失败也不该影响「发布成功」这个结论。
      void refreshUser().catch(() => undefined);
    } catch (caught) {
      if (caught instanceof ApiError) {
        toast.push(caught.message, 'error');
        if (caught.code === 'INSUFFICIENT_BALANCE' || caught.httpStatus === 422) {
          setInsufficient(true);
        }
      } else {
        toast.push('发布失败，请检查网络', 'error');
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (created) {
    const escrow = created.reward_cents + created.est_cost_cents;

    return (
      <div className="mx-auto max-w-2xl">
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-6">
          <div className="text-3xl" aria-hidden="true">
            ✅
          </div>
          <h1 className="mt-2 text-lg font-semibold text-emerald-900">订单已发布</h1>
          <p className="mt-1 text-sm text-emerald-800">
            订单号 #{created.id}，托管 {formatMoney(escrow)} 已从余额冻结。
          </p>

          <dl className="mt-5 grid grid-cols-2 gap-4 text-sm">
            <div>
              <dt className="text-emerald-700/70">悬赏</dt>
              <dd className="mt-0.5 font-medium tabular-nums text-emerald-900">
                {formatMoney(created.reward_cents)}
              </dd>
            </div>
            <div>
              <dt className="text-emerald-700/70">预算 / 文印费</dt>
              <dd className="mt-0.5 font-medium tabular-nums text-emerald-900">
                {formatMoney(created.est_cost_cents)}
              </dd>
            </div>
            <div>
              <dt className="text-emerald-700/70">冻结后余额</dt>
              <dd className="mt-0.5 font-medium tabular-nums text-emerald-900">
                {formatMoney(created.wallet_balance_cents)}
              </dd>
            </div>
            <div>
              <dt className="text-emerald-700/70">状态</dt>
              <dd className="mt-0.5 font-medium text-emerald-900">招募中</dd>
            </div>
          </dl>

          <div className="mt-6 flex flex-wrap gap-2">
            <Button
              onClick={() => {
                setCreated(null);
                setFormKey((key) => key + 1);
              }}
            >
              再发一单
            </Button>
            <Link to="/">
              <Button variant="secondary">回广场</Button>
            </Link>
            <Link to={`/tasks/${created.id}`}>
              <Button variant="ghost">查看详情（待 F 接入）</Button>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">发布任务</h1>
        <p className="mt-0.5 text-sm text-slate-500">
          发布时会把「悬赏 + 预算」一并冻结，取消可全额退回。
        </p>
        {user && (
          <p className="mt-1 text-xs text-slate-400">
            当前余额 {formatMoney(user.balance_cents)}
          </p>
        )}
      </div>

      {insufficient && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <span>余额不足以支付本次托管，请先充值。</span>
          <Link to="/wallet" className="font-medium underline">
            去钱包充值
          </Link>
        </div>
      )}

      <TaskForm key={formKey} onSubmit={handleSubmit} submitting={submitting} />
    </div>
  );
}
