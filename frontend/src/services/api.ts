import type { Bid, Session, TaskDetail } from '../types'

export class ApiError extends Error {
  constructor(public readonly code: string, message: string) { super(message) }
}

async function api<T>(path: string, token = '', method = 'GET', body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (token) headers.Authorization = 'Token ' + token
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch('/api/' + path, {
    headers, method, body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await response.json()
  if (!response.ok) {
    if (response.status === 401 && token) window.dispatchEvent(new Event('session-expired'))
    throw new ApiError(data.code, data.message || '请求失败，请重试。')
  }
  return data as T
}
export const login = (username: string, password: string) =>
  api<Session>('auth/login/', '', 'POST', { username, password })
export const logout = (token: string) => api('auth/logout/', token, 'POST')
export const getTask = (token: string, id: number) => api<TaskDetail>(`tasks/${id}/`, token)
export const listBids = (token: string, id: number) => api<Bid[]>(`tasks/${id}/bids/`, token)
export const submitBid = (token: string, id: number, body: {
  eta_minutes: number; quoted_fee_cents?: number; message?: string
}) => api<Bid>(`tasks/${id}/bids/`, token, 'POST', body)
export const acceptBid = (token: string, bidId: number) =>
  api<TaskDetail>(`bids/${bidId}/accept/`, token, 'POST')
