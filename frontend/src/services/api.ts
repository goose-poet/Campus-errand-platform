/**
 * 唯一的 API 出入口。放到 frontend/src/services/api.ts。
 *
 * 后端实测口径（part-A 分支，Django 5.1 + DRF 3.16）：
 *   - 鉴权头是 `Authorization: Token <key>`，不是 Bearer。
 *   - 错误体是 {code, message, fields?}，HTTP 状态另给（400/401/403/404/409/422）。
 *   - 金额全是整数分；时间全是 DRF 渲染的 ISO 8601。
 *   - 分页信封是 {count, page, page_size, results}。
 *
 * 约定：本文件按区段追加，E 的封装在前，F 的封装放在 `===== F 区段 =====` 之后，
 * 双方不改动对方的区段，避免合并冲突。
 */
import type {
  AdminStats, ApiErrorBody, AuthResult, Bid, BoardQuery, CancelTaskResult,
  CreateTaskPayload, CreateTaskResult, Page, TaskDetail, TaskStatus,
  TaskSummary, User, WalletSummary, WalletTx,
} from '../types';

const TOKEN_KEY = 'campus_errand.token';
const BASE = '/api'; // 开发期由 Vite 代理到 127.0.0.1:8000

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly fields: Record<string, string | string[]> = {},
    public readonly httpStatus = 0,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

// ---------------------------------------------------------------- token 与会话
export const getToken = (): string | null => localStorage.getItem(TOKEN_KEY);

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

let onUnauthorized: (() => void) | null = null;

/** AuthContext 在挂载时注册，401 时被动跳登录页。 */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

// ---------------------------------------------------------------- 请求基建
type Query = Record<string, string | number | boolean | undefined | null>;

interface RequestInitExtra extends Omit<RequestInit, 'body'> {
  query?: Query;
  body?: unknown;
}

function buildQuery(query?: Query): string {
  if (!query) return '';
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue;
    params.append(key, String(value));
  }
  const qs = params.toString();
  return qs ? `?${qs}` : '';
}

export async function request<T>(path: string, init: RequestInitExtra = {}): Promise<T> {
  const { query, body, headers, ...rest } = init;
  const token = getToken();
  const response = await fetch(`${BASE}${path}${buildQuery(query)}`, {
    ...rest,
    headers: {
      Accept: 'application/json',
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Token ${token}` } : {}),
      ...headers,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  const payload: unknown = response.status === 204
    ? null
    : await response.json().catch(() => null);

  if (!response.ok) {
    const err = (payload ?? {}) as ApiErrorBody;
    // 401 必须清 token 并通知上层，否则页面会卡在白屏。
    if (response.status === 401) {
      setToken(null);
      onUnauthorized?.();
    }
    throw new ApiError(
      err.code ?? 'UNKNOWN',
      err.message ?? 'Request failed, please try again later.',
      err.fields ?? {},
      response.status,
    );
  }
  return payload as T;
}

// ---------------------------------------------------------------- E 区段（10 个封装）
/** F01 注册。邮箱必须是 @my.cityu.edu.hk，密码 ≥8 位且不能是常见密码。 */
export const register = (body: {
  username: string; email: string; password: string; phone?: string;
}) => request<AuthResult>('/auth/register/', { method: 'POST', body });

/** F02 登录。失败统一返回 VALIDATION_ERROR「用户名或密码错误。」，不区分账号是否存在。 */
export const login = (username: string, password: string) =>
  request<AuthResult>('/auth/login/', { method: 'POST', body: { username, password } });

/** F03 退出。成功是 200 + {detail}，不是 204。 */
export const logout = () => request<{ detail: string }>('/auth/logout/', { method: 'POST' });

/** F04 当前用户。直接返回 User，没有外层包装。 */
export const me = () => request<User>('/auth/me/');

/** F08 广场。默认只返回未截止的 open 单；sort ∈ latest|reward|deadline|value。 */
export const listTasks = (query: BoardQuery = {}) =>
  request<Page<TaskSummary>>('/tasks/', { query: query as Query });

/** F09 建单。成功 201，返回订单详情 + 冻结后的余额。余额不足是 422 INSUFFICIENT_BALANCE。 */
export const createTask = (body: CreateTaskPayload) =>
  request<CreateTaskResult>('/tasks/', { method: 'POST', body });

/** F10 详情。my_bid / contact_phone / has_review / next_statuses 由服务端按视角裁剪。 */
export const getTask = (id: number) => request<TaskDetail>(`/tasks/${id}/`);

/** F11 取消。仅发布者、仅 open；重复取消或已匹配是 409 INVALID_STATE。 */
export const cancelTask = (id: number, reason: string) =>
  request<CancelTaskResult>(`/tasks/${id}/cancel/`, { method: 'POST', body: { reason } });

/** F12 我的订单。role 必填 requester|runner；status 可逗号分隔。 */
export const myTasks = (query: { role: 'requester' | 'runner'; status?: string } & {
  page?: number; page_size?: number;
}) => request<Page<TaskSummary>>('/tasks/mine/', { query: query as Query });

/** F23 钱包汇总。 */
export const getWallet = () => request<WalletSummary>('/wallet/');

// ===== F 区段（任务 F 追加，勿与上方混写）=====
// 后端在 2026-12-03 的 D-2 交付里补齐了下表全部 10 个接口（已实测），F 可直接封装：
//
//   F13 advanceStatus(id, toStatus, note?)  POST /tasks/:id/status/
//       body: { to_status: 'purchasing'|'delivering'|'completed', note?: string(≤255) }
//       → TaskDetail（转 completed 时同时结算，runner 钱包入账、发布者退差额）
//       谁能转看详情里的 next_statuses，别自己猜
//   F15 submitBid(id, { eta_minutes, quoted_fee_cents, message? })  POST /tasks/:id/bids/
//   F16 listBids(id)                        GET  /tasks/:id/bids/
//   F17 acceptBid(bidId)                    POST /bids/:bid_id/accept/  → TaskDetail
//   F19 review(id, { rating:1-5, tags?:string[≤3], comment?:≤255 })  POST /tasks/:id/review/
//   F21 openDispute(id, { reason, description:10-1000 })  POST /tasks/:id/disputes/
//       reason ∈ not_delivered|wrong_item|damaged|late|other
//   F24 walletTx({ page?, kind? })          GET  /wallet/transactions/ → Page<WalletTx>
//       kind ∈ topup|escrow_freeze|escrow_release_in|commission|refund|adjust
//   F25 topup(amount_cents)                 POST /wallet/topup/  → WalletSummary
//       单笔 100–500000 分、每日累计上限 500000 分（超出 RULE_VIOLATION）
//   F28 adminStats(days=30)                 GET  /admin/stats/?days=1-366
//   F33 resolveDispute(id, { action:'refund'|'release'|'reject', note })
//                                           POST /admin/disputes/:dispute_id/resolve/
//
// 用上面的 request<T>()，别另起一套 fetch。
// frontend/src/services/api.ts 末尾追加（沿用 E 的 request，不传 token）
export const listBids = (id: number) => request<Bid[]>(`/tasks/${id}/bids/`);
export const submitBid = (id: number, body: { eta_minutes: number; quoted_fee_cents?: number; message?: string }) =>
  request<Bid>(`/tasks/${id}/bids/`, { method: 'POST', body });
export const acceptBid = (bidId: number) =>
  request<TaskDetail>(`/bids/${bidId}/accept/`, { method: 'POST' });
export const advanceStatus = (id: number, to_status: TaskStatus, note?: string) =>
  request<TaskDetail>(`/tasks/${id}/status/`, { method: 'POST', body: { to_status, note } });
export const submitReview = (id: number, body: { rating: number; tags?: string[]; comment?: string }) =>
  request<TaskDetail>(`/tasks/${id}/review/`, { method: 'POST', body });
export const openDispute = (id: number, body: { reason: string; description: string }) =>
  request<{ id: number }>(`/tasks/${id}/disputes/`, { method: 'POST', body });
export const adminResolveDispute = (id: number, body: { action: 'refund' | 'release' | 'reject'; note: string }) =>
  request<unknown>(`/admin/disputes/${id}/resolve/`, { method: 'POST', body });
export const listWalletTx = (query: { kind?: string; page?: number } = {}) =>
  request<Page<WalletTx>>('/wallet/transactions/', { query });
export const topup = (amount_cents: number) =>
  request<WalletSummary>('/wallet/topup/', { method: 'POST', body: { amount_cents } });
export const adminStats = (query: { days?: number } = {}) =>
  request<AdminStats>('/admin/stats/', { query });