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
      toast.push('Published, reward escrowed', 'success');
      // 余额变了，顶栏要跟着变；失败也不该影响「发布成功」这个结论。
      void refreshUser().catch(() => undefined);
    } catch (caught) {
      if (caught instanceof ApiError) {
        toast.push(caught.message, 'error');
        if (caught.code === 'INSUFFICIENT_BALANCE' || caught.httpStatus === 422) {
          setInsufficient(true);
        }
      } else {
        toast.push('Publish failed, check your connection', 'error');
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
          <h1 className="mt-2 text-lg font-semibold text-emerald-900">Task published</h1>
          <p className="mt-1 text-sm text-emerald-800">
            Task #{created.id}: {formatMoney(escrow)} escrowed from your balance.
          </p>

          <dl className="mt-5 grid grid-cols-2 gap-4 text-sm">
            <div>
              <dt className="text-emerald-700/70">Reward</dt>
              <dd className="mt-0.5 font-medium tabular-nums text-emerald-900">
                {formatMoney(created.reward_cents)}
              </dd>
            </div>
            <div>
              <dt className="text-emerald-700/70">Budget / print cost</dt>
              <dd className="mt-0.5 font-medium tabular-nums text-emerald-900">
                {formatMoney(created.est_cost_cents)}
              </dd>
            </div>
            <div>
              <dt className="text-emerald-700/70">Balance after freeze</dt>
              <dd className="mt-0.5 font-medium tabular-nums text-emerald-900">
                {formatMoney(created.wallet_balance_cents)}
              </dd>
            </div>
            <div>
              <dt className="text-emerald-700/70">Status</dt>
              <dd className="mt-0.5 font-medium text-emerald-900">Recruiting</dd>
            </div>
          </dl>

          <div className="mt-6 flex flex-wrap gap-2">
            <Button
              onClick={() => {
                setCreated(null);
                setFormKey((key) => key + 1);
              }}
            >
              Publish another
            </Button>
            <Link to="/">
              <Button variant="secondary">Back to board</Button>
            </Link>
            <Link to={`/tasks/${created.id}`}>
              <Button variant="ghost">View details →</Button>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Publish task</h1>
        <p className="mt-0.5 text-sm text-slate-500">
          The reward and budget are escrowed on publish and fully refunded on cancellation.
        </p>
        {user && (
          <p className="mt-1 text-xs text-slate-400">
            Balance {formatMoney(user.balance_cents)}
          </p>
        )}
      </div>

      {insufficient && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <span>Insufficient balance for this escrow. Please top up first.</span>
          <Link to="/wallet" className="font-medium underline">
            Go to wallet top-up
          </Link>
        </div>
      )}

      <TaskForm key={formKey} onSubmit={handleSubmit} submitting={submitting} />
    </div>
  );
}
