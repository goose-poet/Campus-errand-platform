// API 封装层 —— 沿用仓库 `api<T>(path, token, method, body)` 约定（token 显式传入），
// 与 `backend/errand/urls.py` / `wallet_urls.py` 一一对应。
// 错误统一为后端信封 `{ code, message, fields? }`，抛 `ApiError`。

import type {
  AdminStats,
  Bid,
  Dispute,
  Page,
  Review,
  Session,
  TaskDetail,
  TaskStatus,
  TaskSummary,
  User,
  WalletSummary,
  WalletTx,
} from '../types'
import { mockRequest } from '../mock/mockApi'

// 预览开关：true 走本地 mock（后端 F13/F19/F21/F28/F33 尚未实现）；联调置 false。
const USE_MOCK = true

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly fields?: Record<string, string>,
  ) {
    super(message)
  }
}

async function api<T>(path: string, token = '', method = 'GET', body?: unknown): Promise<T> {
  if (USE_MOCK) return mockRequest<T>(method, path, token, body)

  const headers: Record<string, string> = { Accept: 'application/json' }
  if (token) headers.Authorization = 'Token ' + token
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch('/api/' + path, {
    headers,
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = (await response.json().catch(() => ({}))) as Record<string, unknown>
  if (!response.ok) {
    if (response.status === 401 && token) window.dispatchEvent(new Event('session-expired'))
    throw new ApiError(
      String(data.code ?? 'SERVER_ERROR'),
      String(data.message ?? '请求失败，请重试。'),
      data.fields as Record<string, string> | undefined,
    )
  }
  return data as T
}

function qs(params: Record<string, unknown>): string {
  const pairs = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null && v !== '')
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
  return pairs.length ? '?' + pairs.join('&') : ''
}

// ===== 账号（E4 / part-A 已有部分）=====
export const register = (body: { username: string; email: string; password: string; phone?: string }) =>
  api<Session>('auth/register/', '', 'POST', body)
export const login = (username: string, password: string) =>
  api<Session>('auth/login/', '', 'POST', { username, password })
export const logout = (token: string) => api<{ detail: string }>('auth/logout/', token, 'POST')
export const me = (token: string) => api<User>('auth/me/', token)

// ===== 订单（E4）=====
export const listTasks = (token: string, query: { category?: string; status?: string; sort?: string; urgency?: string; q?: string; page?: number; page_size?: number } = {}) =>
  api<Page<TaskSummary>>(`tasks/${qs(query as Record<string, unknown>)}`, token)
export const createTask = (token: string, body: Record<string, unknown>) =>
  api<TaskDetail & { wallet_balance_cents: number }>('tasks/', token, 'POST', body)
export const getTask = (token: string, id: number) => api<TaskDetail>(`tasks/${id}/`, token)
export const cancelTask = (token: string, id: number, reason: string) =>
  api<TaskDetail>(`tasks/${id}/cancel/`, token, 'POST', { reason })
export const myTasks = (token: string, opts: { role: 'requester' | 'runner'; status?: string; page?: number }) =>
  api<Page<TaskSummary>>(`tasks/mine/${qs(opts as Record<string, unknown>)}`, token)

// ===== 钱包（F23–F25）=====
export const getWallet = (token: string) => api<WalletSummary>('wallet/', token)

/* ===================== F 区段 ===================== */
// 仅追加，不修改上方区段（避免与 E 的 merge 冲突）。
export const advanceStatus = (token: string, id: number, to_status: TaskStatus, note?: string) =>
  api<TaskDetail>(`tasks/${id}/status/`, token, 'POST', { to_status, note })

export const submitBid = (token: string, id: number, body: { eta_minutes: number; quoted_fee_cents?: number; message?: string }) =>
  api<Bid>(`tasks/${id}/bids/`, token, 'POST', body)

export const listBids = (token: string, id: number) => api<Bid[]>(`tasks/${id}/bids/`, token)

export const acceptBid = (token: string, bidId: number) =>
  api<TaskDetail>(`bids/${bidId}/accept/`, token, 'POST')

export const submitReview = (token: string, taskId: number, body: { rating: number; tags?: string[]; comment?: string }) =>
  api<Review>(`tasks/${taskId}/review/`, token, 'POST', body)

export const openDispute = (token: string, taskId: number, body: { reason: string; description: string }) =>
  api<Dispute>(`tasks/${taskId}/disputes/`, token, 'POST', body)

export const listWalletTx = (token: string, opts: { kind?: string; page?: number } = {}) =>
  api<Page<WalletTx>>(`wallet/transactions/${qs(opts as Record<string, unknown>)}`, token)

export const topup = (token: string, amount_cents: number) =>
  api<WalletSummary>('wallet/topup/', token, 'POST', { amount_cents })

export const adminStats = (token: string, opts: { days?: number } = {}) =>
  api<AdminStats>(`admin/stats/${qs(opts as Record<string, unknown>)}`, token)

export const adminResolveDispute = (token: string, id: number, body: { action: 'refund' | 'release' | 'reject'; note: string }) =>
  api<Dispute>(`admin/disputes/${id}/resolve/`, token, 'POST', body)
