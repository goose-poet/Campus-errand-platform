interface Props {
  page: number
  pageSize: number
  count: number
  onChange: (page: number) => void
}

export default function Pagination({ page, pageSize, count, onChange }: Props) {
  const total = Math.max(1, Math.ceil(count / pageSize))
  return (
    <div className="row" style={{ justifyContent: 'space-between', marginTop: 14, fontSize: 14, color: '#6b7a74' }}>
      <span>
        共 {count} 条 · 第 {page}/{total} 页
      </span>
      <div className="row">
        <button className="btn btn-sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>
          上一页
        </button>
        <button className="btn btn-sm" disabled={page >= total} onClick={() => onChange(page + 1)}>
          下一页
        </button>
      </div>
    </div>
  )
}
