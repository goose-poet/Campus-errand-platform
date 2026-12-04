interface PaginationProps {
  page: number;
  pageSize: number;
  total: number;
  onChange: (page: number) => void;
}

/** 最多显示 5 个页码，当前页尽量居中。 */
function pageWindow(page: number, totalPages: number): number[] {
  const size = Math.min(5, totalPages);
  let start = Math.max(1, page - Math.floor(size / 2));
  start = Math.min(start, Math.max(1, totalPages - size + 1));
  return Array.from({ length: size }, (_, index) => start + index);
}

export default function Pagination({ page, pageSize, total, onChange }: PaginationProps) {
  if (total <= pageSize) return null;

  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const current = Math.min(Math.max(1, page), totalPages);

  const go = (next: number) => {
    if (next < 1 || next > totalPages || next === current) return;
    onChange(next);
  };

  return (
    <nav className="flex items-center justify-center gap-1.5 pt-6" aria-label="Pagination">
      <button
        type="button"
        onClick={() => go(current - 1)}
        disabled={current <= 1}
        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-600 disabled:cursor-not-allowed disabled:opacity-40"
      >
        Previous
      </button>

      {pageWindow(current, totalPages).map((number) => (
        <button
          key={number}
          type="button"
          onClick={() => go(number)}
          aria-current={number === current ? 'page' : undefined}
          className={`min-w-9 rounded-lg border px-2 py-1.5 text-sm ${
            number === current
              ? 'border-brand-600 bg-brand-600 text-white'
              : 'border-slate-300 bg-white text-slate-600 hover:bg-slate-50'
          }`}
        >
          {number}
        </button>
      ))}

      <button
        type="button"
        onClick={() => go(current + 1)}
        disabled={current >= totalPages}
        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-600 disabled:cursor-not-allowed disabled:opacity-40"
      >
        Next
      </button>

      <span className="ml-2 text-xs text-slate-400">
        {total} items / {totalPages} pages
      </span>
    </nav>
  );
}
