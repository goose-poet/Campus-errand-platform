import { useCallback, useState } from 'react'
import { getWallet, listWalletTx, topup } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../contexts/AuthContext'
import Input from '../components/common/Input'
import StatCard from '../components/common/StatCard'
import Button from '../components/common/Button'
import Modal from '../components/common/Modal'
import EmptyState from '../components/common/EmptyState'
import Pagination from '../components/common/Pagination'
import { useToast } from '../components/common/Toast'
import { chipClass, formatMoney, toCents, TX_KIND_LABEL } from '../utils/format'

const KINDS = ['topup', 'escrow_freeze', 'escrow_release_in', 'commission', 'refund', 'adjust']

export default function WalletPage() {
  const { user } = useAuth()
  const { push } = useToast()

  const { data: wallet, reload: reloadWallet } = useApi(useCallback(() => getWallet(), []), [])
  const [filter, setFilter] = useState('')
  const [page, setPage] = useState(1)
  const { data: txs, reload: reloadTxs } = useApi(useCallback(() => listWalletTx({ kind: filter || undefined, page }), [filter, page]), [filter, page])

  const [topupOpen, setTopupOpen] = useState(false)
  const [amount, setAmount] = useState('')
  const [busy, setBusy] = useState(false)

  const refresh = () => {
    reloadWallet()
    reloadTxs()
  }

  const doTopup = async () => {
    const yuan = Number(amount)
    if (!yuan || yuan < 1 || yuan > 5000) {
      push('Top-up amount must be between 1 and 5000 CNY', 'error')
      return
    }
    setBusy(true)
    try {
      await topup(toCents(String(yuan)))
      push('Top-up successful')
      setTopupOpen(false)
      setAmount('')
      refresh()
    } catch (e) {
      push(e instanceof Error ? e.message : 'Top-up failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <div className="mb-[18px] grid gap-3 sm:grid-cols-3">
        <StatCard label="Available balance" value={wallet ? `${formatMoney(wallet.balance_cents)} CNY` : '—'} />
        <StatCard label="In escrow" value={wallet ? `${formatMoney(wallet.escrow_cents)} CNY` : '—'} hint="Escrow held for active tasks" />
        <StatCard label="Total income" value={wallet ? `${formatMoney(wallet.income_cents)} CNY` : '—'} />
      </div>

      <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          <button className={chipClass(filter === '')} onClick={() => setFilter('')}>
            All
          </button>
          {KINDS.map((k) => (
            <button key={k} className={chipClass(filter === k)} onClick={() => setFilter(k)}>
              {TX_KIND_LABEL[k] ?? k}
            </button>
          ))}
        </div>
        <Button variant="primary" onClick={() => setTopupOpen(true)}>
          Top up
        </Button>
      </div>

      {!txs || txs.results.length === 0 ? (
        <EmptyState title="No transactions yet" />
      ) : (
        <>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Type</th>
                  <th className="px-4 py-2 font-medium">Amount</th>
                  <th className="px-4 py-2 font-medium">Balance after</th>
                  <th className="px-4 py-2 font-medium">Time</th>
                </tr>
              </thead>
              <tbody>
                {txs.results.map((t) => (
                  <tr key={t.id} className="border-t border-slate-100">
                    <td className="px-4 py-2">{TX_KIND_LABEL[t.kind] ?? t.kind}</td>
                    <td className={`px-4 py-2 font-medium ${t.amount_cents > 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                      {t.amount_cents > 0 ? '+' : ''}
                      {formatMoney(t.amount_cents)} CNY
                    </td>
                    <td className="px-4 py-2">{formatMoney(t.balance_after_cents)} CNY</td>
                    <td className="px-4 py-2">{t.created_at.replace('T', ' ').slice(0, 19)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={txs.page} pageSize={txs.page_size} total={txs.count} onChange={setPage} />
        </>
      )}

      <Modal
        open={topupOpen}
        title="Top up"
        onClose={() => setTopupOpen(false)}
        footer={
          <>
            <Button onClick={() => setTopupOpen(false)}>Cancel</Button>
            <Button variant="primary" loading={busy} onClick={doTopup}>
              Confirm top-up
            </Button>
          </>
        }
      >
        <div className="space-y-2">
          <Input
            label="Amount (CNY, 1–5000)"
            type="number"
            min={1}
            max={5000}
            step="0.01"
            value={amount}
            onValueChange={setAmount}
            placeholder="100"
          />
          <p className="text-xs text-slate-500">1–5000 CNY per top-up, 5000 CNY per day.</p>
        </div>
      </Modal>
    </div>
  )
}
