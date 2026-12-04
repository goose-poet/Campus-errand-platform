import { useEffect, useState } from 'react';

import type { Category } from '../../types';
import { categoryMeta } from '../../utils/format';
import Button from '../common/Button';

export type BoardSort = 'latest' | 'reward' | 'deadline' | 'value';

export interface BoardFilters {
  category?: Category;
  sort: BoardSort;
  q: string;
}

export const DEFAULT_FILTERS: BoardFilters = { sort: 'latest', q: '' };

const CATEGORIES: Category[] = ['food', 'medicine', 'print', 'document', 'other'];

const SORTS: { value: BoardSort; label: string }[] = [
  { value: 'latest', label: 'Newest' },
  { value: 'reward', label: 'Highest reward' },
  { value: 'deadline', label: 'Ending soonest' },
  { value: 'value', label: 'Value' },
];

const SELECT_CLASS =
  'rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 outline-none ' +
  'focus:border-brand-500 focus:ring-2 focus:ring-brand-100';

interface TaskFilterBarProps {
  value: BoardFilters;
  onApply: (next: BoardFilters) => void;
}

/**
 * 筛选栏。下拉框改动立即生效；关键词要点「搜索」或回车才提交，
 * 否则每敲一个字都会打一次接口（后端 q 只对 title 做 LIKE）。
 */
export default function TaskFilterBar({ value, onApply }: TaskFilterBarProps) {
  const [keyword, setKeyword] = useState(value.q);

  // 父组件重置筛选（例如点了「清空」）时，输入框要跟着回到空。
  useEffect(() => {
    setKeyword(value.q);
  }, [value.q]);

  return (
    <form
      className="flex flex-wrap items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        onApply({ ...value, q: keyword.trim() });
      }}
    >
      <select
        aria-label="Category"
        className={SELECT_CLASS}
        value={value.category ?? ''}
        onChange={(event) =>
          onApply({
            ...value,
            category: (event.target.value || undefined) as Category | undefined,
          })
        }
      >
        <option value="">All categories</option>
        {CATEGORIES.map((item) => (
          <option key={item} value={item}>
            {categoryMeta[item].label}
          </option>
        ))}
      </select>

      <select
        aria-label="Sort"
        className={SELECT_CLASS}
        value={value.sort}
        onChange={(event) => onApply({ ...value, sort: event.target.value as BoardSort })}
      >
        {SORTS.map((item) => (
          <option key={item.value} value={item.value}>
            {item.label}
          </option>
        ))}
      </select>

      <input
        type="search"
        value={keyword}
        onChange={(event) => setKeyword(event.target.value)}
        placeholder="Search title…"
        aria-label="Search title"
        maxLength={60}
        className="min-w-40 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm
          outline-none placeholder:text-slate-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
      />

      <Button type="submit" variant="secondary">
        Search
      </Button>

      {(value.q || value.category || value.sort !== 'latest') && (
        <Button
          type="button"
          variant="ghost"
          onClick={() => {
            setKeyword('');
            onApply({ ...DEFAULT_FILTERS });
          }}
        >
          Clear
        </Button>
      )}
    </form>
  );
}
