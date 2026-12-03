import type { DailyMetric } from '../../types'

const W = 640
const H = 240
const PAD = { l: 44, r: 16, t: 16, b: 30 }

/** 近 N 天单量折线（纯 SVG，无图表依赖） */
export default function DailyTrendChart({ data }: { data: DailyMetric[] }) {
  if (!data || data.length < 2) return null

  const maxY = Math.max(1, ...data.flatMap((d) => [d.total, d.completed]))
  const n = data.length
  const x = (i: number) => PAD.l + (i * (W - PAD.l - PAD.r)) / (n - 1)
  const y = (v: number) => PAD.t + (1 - v / maxY) * (H - PAD.t - PAD.b)

  const line = (key: 'total' | 'completed') =>
    data.map((d, i) => `${i === 0 ? 'M' : 'L'} ${x(i).toFixed(1)} ${y(d[key]).toFixed(1)}`).join(' ')

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(maxY * f))
  const xStep = Math.max(1, Math.ceil(n / 6))

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img" aria-label="单量趋势">
      {yTicks.map((t, i) => {
        const f = i / 4
        const yy = PAD.t + f * (H - PAD.t - PAD.b)
        return (
          <g key={t}>
            <line x1={PAD.l} y1={yy} x2={W - PAD.r} y2={yy} stroke="#e4ece7" strokeWidth={1} />
            <text x={PAD.l - 8} y={yy + 4} textAnchor="end" fontSize={11} fill="#6b7a74">
              {t}
            </text>
          </g>
        )
      })}
      {data.map((d, i) =>
        i % xStep === 0 ? (
          <text key={d.date + i} x={x(i)} y={H - 8} textAnchor="middle" fontSize={11} fill="#6b7a74">
            {d.date}
          </text>
        ) : null,
      )}
      <polyline points={line('total')} fill="none" stroke="#17594c" strokeWidth={2} />
      <polyline points={line('completed')} fill="none" stroke="#1e7a34" strokeWidth={2} />
      <g transform={`translate(${W - 110}, 6)`}>
        <rect width={104} height={34} rx={6} fill="#f7faf8" stroke="#e4ece7" />
        <line x1={10} y1={10} x2={26} y2={10} stroke="#17594c" strokeWidth={2} />
        <text x={32} y={14} fontSize={11} fill="#20332f">
          单量
        </text>
        <line x1={10} y1={26} x2={26} y2={26} stroke="#1e7a34" strokeWidth={2} />
        <text x={32} y={30} fontSize={11} fill="#20332f">
          完成
        </text>
      </g>
    </svg>
  )
}
