import type { CategoryMetric } from '../../types'
import { CATEGORY_LABEL } from '../../utils/format'

const COLORS: Record<string, string> = {
  food: '#17594c',
  print: '#1e7a34',
  medicine: '#d9a200',
  document: '#4a6fa5',
  other: '#a1332e',
}

const R = 70
const C = 2 * Math.PI * R

/** 分类单量占比（纯 SVG 环形图） */
export default function CategoryPie({ data }: { data: CategoryMetric[] }) {
  if (!data || data.length === 0) return null
  const total = data.reduce((s, d) => s + d.total, 0)
  if (total === 0) return null

  let acc = 0
  const segments = data.map((d) => {
    const dash = (d.total / total) * C
    const seg = { label: CATEGORY_LABEL[d.category] ?? d.category, count: d.total, color: COLORS[d.category] ?? '#9caea4', dash, offset: acc }
    acc += dash
    return seg
  })

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
      <svg viewBox="0 0 200 200" style={{ width: 170, height: 170, flexShrink: 0 }} role="img" aria-label="Category share">
        {segments.map((s, i) => (
          <circle
            key={i}
            cx={100}
            cy={100}
            r={R}
            fill="none"
            stroke={s.color}
            strokeWidth={38}
            strokeDasharray={`${s.dash} ${C - s.dash}`}
            strokeDashoffset={-s.offset}
            transform="rotate(-90 100 100)"
          />
        ))}
        <text x={100} y={96} textAnchor="middle" fontSize={22} fontWeight={700} fill="#20332f">
          {total}
        </text>
        <text x={100} y={116} textAnchor="middle" fontSize={12} fill="#6b7a74">
          Total orders
        </text>
      </svg>
      <ul style={{ listStyle: 'none', margin: 0, padding: 0, fontSize: 13, minWidth: 120 }}>
        {segments.map((s) => (
          <li key={s.label} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 0' }}>
            <span style={{ width: 10, height: 10, borderRadius: 3, background: s.color, display: 'inline-block' }} />
            <span style={{ flex: 1 }}>{s.label}</span>
            <span style={{ color: '#6b7a74' }}>{s.count}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
