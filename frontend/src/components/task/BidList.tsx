import type { Bid } from '../../types'

export const money = (cents: number) => (cents / 100).toFixed(2)
const labels: Record<string, string> = {pending:'待选择', accepted:'已中选', rejected:'未中选', withdrawn:'已撤回'}

export default function BidList({ bids, reward, canSelect, busy, onSelect }: {
  bids: Bid[]; reward: number; canSelect: boolean; busy: boolean; onSelect: (bid: Bid) => void
}) {
  if (!bids.length) return <p>暂无投标</p>
  return <ol className="bids">{bids.map(bid => <li key={bid.id}>
    <div><strong>{bid.runner_name}</strong> · {bid.runner_rating || '暂无评分'}</div>
    <div>{bid.eta_minutes} 分钟 · {money(bid.quoted_fee_cents ?? reward)} 元
      {bid.quoted_fee_cents === null && '（按悬赏）'} · {labels[bid.status] || bid.status}</div>
    {canSelect && bid.status === 'pending' &&
      <button disabled={busy} onClick={() => onSelect(bid)}>选中 {bid.runner_name}</button>}
  </li>)}</ol>
}
