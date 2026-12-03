import type { ReactNode } from 'react';

import type { Tone } from '../../utils/format';

const TONE_CLASS: Record<Tone, string> = {
  green: 'text-emerald-600',
  blue: 'text-sky-600',
  amber: 'text-amber-600',
  red: 'text-rose-600',
  gray: 'text-slate-600',
  violet: 'text-violet-600',
};

interface StatCardProps {
  label: string;
  value: string;
  hint?: string;
  tone?: Tone;
  action?: ReactNode;
}

export default function StatCard({ label, value, hint, tone = 'gray', action }: StatCardProps) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-slate-500">{label}</span>
        {action}
      </div>
      <div className={`mt-1.5 text-2xl font-semibold tabular-nums ${TONE_CLASS[tone]}`}>
        {value}
      </div>
      {hint && <div className="mt-0.5 text-xs text-slate-400">{hint}</div>}
    </div>
  );
}
