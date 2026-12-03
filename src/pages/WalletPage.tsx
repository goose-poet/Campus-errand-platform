import { useState } from 'react'
import { getWallet, listWalletTx, topup } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../contexts/AuthContext'
import StatCard from '../components/common/StatCard'
import Button from '../components/common/Button'
import Modal from '../components/common/Modal'
import EmptyState from '../components/common/EmptyState'
import Pagination from '../components/common/Pagination'
import { useToast } from '../components/common/Toast'
import { formatMoney, toCents, TX_KIND_LABEL } from '../utils/format'

const KINDS = ['topup', 'escrow_freeze', 'escrow_release_in', 'commission', 'refund', 'adjust']

export default function WalletPage() {
  const { session } = useAuth()
  const { toast } = useToast()
  const token = session?.token ?? ''

  const { data: wallet, reload: reloadWallet } = useApi(() => getWallet(token), [token])
  const [filter, setFilter] = useState('')
  const [page, setPage] = useState(1)
  const { data: txs, reload: reloadTxs } = useApi(() => listWalletTx(token, { kind: filter || undefined, page }), [filter, page, token])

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
      toast('充值金额需在 1–5000 元之间', 'err')
      return
    }
    setBusy(true)
    try {
      await topup(token, toCents(yuan))
      toast('充值成功')
      setTopupOpen(false)
      setAmount('')
      refresh()
    } catch (e) {
      toast(e instanceof Error ? e.message : '充值失败', 'err')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <div className="stats" style={{ marginBottom: 18 }}>
        <StatCard label="可用余额" value={wallet ? `${formatMoney(wallet.balance_cents)} 元` : '—'} />
        <StatCard label="冻结中" value={wallet ? `${formatMoney(wallet.escrow_cents)} 元` : '—'} sub="进行中订单的托管金额" />
        <StatCard label="累计收入" value={wallet ? `${formatMoney(wallet.income_cents)} 元` : '—'} />
      </div>

      <div className="row" style={{ justifyContent: 'space-between', marginBottom: 14 }}>
        <div className="row" style={{ gap: 8 }}>
          <button className={`chip${filter === '' ? ' on' : ''}`} onClick={() => setFilter('')}>
            全部
          </button>
          {KINDS.map((k) => (
            <button key={k} className={`chip${filter === k ? ' on' : ''}`} onClick={() => setFilter(k)}>
              {TX_KIND_LABEL[k] ?? k}
            </button>
          ))}
        </div>
        <Button variant="primary" onClick={() => setTopupOpen(true)}>
          充值
        </Button>
      </div>

      {!txs || txs.results.length === 0 ? (
        <EmptyState title="暂无流水" />
      ) : (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>类型</th>
                  <th>金额</th>
                  <th>变动后余额</th>
                  <th>时间</th>
                </tr>
              </thead>
              <tbody>
                {txs.results.map((t) => (
                  <tr key={t.id}>
                    <td>{TX_KIND_LABEL[t.kind] ?? t.kind}</td>
                    <td className={t.amount_cents > 0 ? 'pos' : 'neg'}>
                      {t.amount_cents > 0 ? '+' : ''}
                      {formatMoney(t.amount_cents)} 元
                    </td>
                    <td>{formatMoney(t.balance_after_cents)} 元</td>
                    <td>{t.created_at.replace('T', ' ').slice(0, 19)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={txs.page} pageSize={txs.page_size} count={txs.count} onChange={setPage} />
        </>
      )}

      <Modal
        open={topupOpen}
        title="充值"
        onClose={() => setTopupOpen(false)}
        footer={
          <>
            <Button onClick={() => setTopupOpen(false)}>取消</Button>
            <Button variant="primary" loading={busy} onClick={doTopup}>
              确认充值
            </Button>
          </>
        }
      >
        <label>
          充值金额（元，1–5000）
          <input type="number" min={1} max={5000} value={amount} onChange={(e) => setAmount(e.target.value)} />
        </label>
      </Modal>
    </div>
  )
}
