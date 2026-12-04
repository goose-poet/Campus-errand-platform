import { useState } from 'react'

import type { DailyMetric } from '../../types'

/**
 * 近 N 天单量柱状图（CSS 柱 + 悬浮提示）。
 *
 * 这里刻意不用 SVG `<polyline>`：只要 points 字符串里混进一个 NaN，React 就会拒绝
 * 设置该属性、整条折线消失，而浏览器只丢一行警告，很难定位。改用纯 DOM + CSS 高度，
 * 任何异常数值最多让柱子高度变成 0，不会中断渲染。
 *
 * 中文：用 CSS 柱状图替代 SVG 折线，避免 NaN 让 React 拒绝设置属性、整张图消失。
 * 悬浮提示固定在"当前柱子顶端上方 8px"，水平方向跟随光标，靠近两端时内收；
 * 柱子很高时提示框自动下移到图表内，避免被裁掉。
 */
type ChartRow = DailyMetric & { d?: string }

const dayOf = (row: ChartRow) => String(row.date ?? row.d ?? '')
const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : 0)

/** 图表区高度（对应 h-48 = 12rem = 192px），用于把柱子顶端换算成像素 */
const CHART_H = 192
/** 提示框高度估计值（四行文本 + 内边距），用于夹取位置 */
const TIP_H = 90
const TIP_W = 176

interface HoverState {
  index: number
  /** 光标相对图表容器的水平坐标（px） */
  x: number
  width: number
}

export default function DailyTrendChart({ data }: { data: DailyMetric[] }) {
  const [hover, setHover] = useState<HoverState | null>(null)

  if (!data || data.length === 0) return null

  const rows = data as ChartRow[]
  const maxY = Math.max(1, ...rows.map((d) => num(d.total)))
  const pct = (v: number) => Math.min(100, Math.max(0, (v / maxY) * 100))

  const first = dayOf(rows[0])
  const last = dayOf(rows[rows.length - 1])
  const totalSum = rows.reduce((sum, d) => sum + num(d.total), 0)
  const completedSum = rows.reduce((sum, d) => sum + num(d.completed), 0)

  const track = (event: React.MouseEvent<HTMLDivElement>) => {
    const rect = event.currentTarget.getBoundingClientRect()
    const x = event.clientX - rect.left
    const index = Math.min(
      rows.length - 1,
      Math.max(0, Math.floor((x / Math.max(1, rect.width)) * rows.length)),
    )
    setHover({ index, x, width: rect.width })
  }

  const active = hover == null ? null : rows[hover.index]
  const activeTotal = active ? num(active.total) : 0
  const activeCompleted = active ? num(active.completed) : 0
  const activeRate = activeTotal > 0 ? Math.round((activeCompleted / activeTotal) * 100) : 0

  // 水平：以光标为中心，靠近左右两端时内收
  const tipLeft = hover
    ? Math.min(Math.max(hover.x, TIP_W / 2), Math.max(TIP_W / 2, hover.width - TIP_W / 2))
    : 0
  // 垂直：提示框底边贴在柱顶上方 8px；柱子很高时下移，保证提示框完整可见
  const barTopPx = CHART_H * (1 - pct(activeTotal) / 100)
  const rawBottom = CHART_H - barTopPx + 8
  const tipBottom = Math.min(Math.max(rawBottom, 10), CHART_H - TIP_H - 2)

  return (
    <div>
      <div className="relative h-48">
        {active && hover && (
          <div
            className="pointer-events-none absolute z-10 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-card"
            style={{ left: tipLeft - TIP_W / 2, bottom: tipBottom, width: TIP_W }}
          >
            <div className="font-medium text-slate-800">{dayOf(active)}</div>
            <div className="mt-0.5 flex items-center justify-between text-slate-600">
              <span>Orders</span>
              <span className="font-medium">{activeTotal}</span>
            </div>
            <div className="flex items-center justify-between text-slate-600">
              <span>Completed</span>
              <span className="font-medium">{activeCompleted}</span>
            </div>
            <div className="flex items-center justify-between text-slate-500">
              <span>Completion rate</span>
              <span>{activeRate}%</span>
            </div>
          </div>
        )}

        <div
          className="flex h-full items-end gap-1"
          role="img"
          aria-label="30-day order trend"
          onMouseMove={track}
          onMouseLeave={() => setHover(null)}
        >
          {rows.map((d, i) => {
            const total = num(d.total)
            const completed = num(d.completed)
            const completedShare = total > 0 ? Math.min(100, (completed / total) * 100) : 0
            return (
              <div key={dayOf(d) + i} className="flex h-full flex-1 flex-col justify-end">
                <div
                  className={`relative w-full rounded-t bg-brand-200 transition-opacity ${
                    hover == null || hover.index === i ? 'opacity-100' : 'opacity-50'
                  }`}
                  style={{ height: `${pct(total)}%` }}
                >
                  <div
                    className="absolute bottom-0 w-full rounded-t bg-brand-500"
                    style={{ height: `${completedShare}%` }}
                  />
                </div>
              </div>
            )
          })}
        </div>
      </div>

      <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
        <span>{first}</span>
        <span className="flex items-center gap-4">
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-sm bg-brand-200" />
            Orders {totalSum}
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-sm bg-brand-500" />
            Completed {completedSum}
          </span>
        </span>
        <span>{last}</span>
      </div>
    </div>
  )
}
