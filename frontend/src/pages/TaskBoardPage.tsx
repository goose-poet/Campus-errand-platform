import { useCallback, useState } from 'react';
import { Link } from 'react-router-dom';

import Button from '../components/common/Button';
import EmptyState from '../components/common/EmptyState';
import Pagination from '../components/common/Pagination';
import TaskCard from '../components/task/TaskCard';
import TaskFilterBar, {
  DEFAULT_FILTERS,
  type BoardFilters,
} from '../components/task/TaskFilterBar';
import { useApi } from '../hooks/useApi';
import { listTasks } from '../services/api';

const PAGE_SIZE = 12;

function CardSkeleton() {
  return (
    <div className="animate-pulse rounded-2xl border border-slate-200 bg-white p-4">
      <div className="h-4 w-3/4 rounded bg-slate-100" />
      <div className="mt-3 h-5 w-1/3 rounded bg-slate-100" />
      <div className="mt-3 h-3 w-1/2 rounded bg-slate-100" />
      <div className="mt-4 h-3 w-full rounded bg-slate-100" />
    </div>
  );
}

export default function TaskBoardPage() {
  const [filters, setFilters] = useState<BoardFilters>(DEFAULT_FILTERS);
  const [page, setPage] = useState(1);

  const fetcher = useCallback(
    () =>
      listTasks({
        page,
        page_size: PAGE_SIZE,
        sort: filters.sort,
        ...(filters.category ? { category: filters.category } : {}),
        ...(filters.q ? { q: filters.q } : {}),
      }),
    [page, filters],
  );

  const { data, loading, error, reload } = useApi(fetcher, [page, filters]);

  const apply = (next: BoardFilters) => {
    setFilters(next);
    // 筛选一变必须回第一页：后端对超过末页的请求返回空数组，不是最后一页。
    setPage(1);
  };

  const changePage = (next: number) => {
    setPage(next);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const hasFilter = Boolean(filters.q || filters.category || filters.sort !== 'latest');

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Task board</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Open tasks. Rewards are escrowed; fulfilment starts once a runner is selected.
          </p>
        </div>
        <Link to="/tasks/new">
          <Button>Publish task</Button>
        </Link>
      </div>

      <TaskFilterBar value={filters} onApply={apply} />

      {error && !loading ? (
        <EmptyState
          icon="⚠️"
          title="Failed to load"
          description={error}
          action={
            <Button variant="secondary" onClick={() => void reload()}>
              Retry
            </Button>
          }
        />
      ) : loading && !data ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }, (_, index) => (
            <CardSkeleton key={index} />
          ))}
        </div>
      ) : data && data.count === 0 ? (
        <EmptyState
          icon={hasFilter ? '🔍' : '📭'}
          title={hasFilter ? 'No tasks match your filters' : 'No tasks on the board yet'}
          description={
            hasFilter
              ? 'Try another category or keyword, or publish your own task.'
              : 'Be the first to publish a task.'
          }
          action={
            hasFilter ? (
              <Button variant="secondary" onClick={() => apply({ ...DEFAULT_FILTERS })}>
                Clear filters
              </Button>
            ) : (
              <Link to="/tasks/new">
                <Button>Publish task</Button>
              </Link>
            )
          }
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {data?.results.map((task) => (
              <TaskCard key={task.id} task={task} />
            ))}
          </div>

          {data && (
            <Pagination
              page={data.page}
              pageSize={data.page_size}
              total={data.count}
              onChange={changePage}
            />
          )}
        </>
      )}
    </div>
  );
}
