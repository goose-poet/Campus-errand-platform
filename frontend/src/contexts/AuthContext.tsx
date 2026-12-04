import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import * as api from '../services/api';
import { ApiError } from '../services/api';
import type { User } from '../types';

export interface RegisterPayload {
  username: string;
  email: string;
  password: string;
  phone?: string;
}

interface AuthState {
  /** 当前登录用户；未登录为 null */
  user: User | null;
  /** 首次用本地 token 换用户的过程是否结束（决定要不要先显示骨架） */
  ready: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: () => Promise<void>;
  /** 余额变动后（下单、充值、结算）刷新顶栏数字 */
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  // 刷新页面时：本地有 token 就拿它换用户，换不到说明 token 已失效。
  useEffect(() => {
    let alive = true;

    async function bootstrap() {
      if (!api.getToken()) {
        if (alive) setReady(true);
        return;
      }
      try {
        const current = await api.me();
        if (alive) setUser(current);
      } catch {
        // token 失效（401）时 request() 已清掉它并通知上层，这里只需保证 ready 不被卡住。
        api.setToken(null);
      } finally {
        if (alive) setReady(true);
      }
    }

    void bootstrap();
    return () => {
      alive = false;
    };
  }, []);

  // 任何一个请求拿到 401，都视为会话结束：清掉用户，AuthGuard 会把页面弹回登录。
  useEffect(() => {
    api.setUnauthorizedHandler(() => setUser(null));
    return () => api.setUnauthorizedHandler(null);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const result = await api.login(username, password);
    api.setToken(result.token);
    setUser(result.user);
  }, []);

  const register = useCallback(async (payload: RegisterPayload) => {
    const result = await api.register(payload);
    api.setToken(result.token);
    setUser(result.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch (error) {
      // token 已失效时后端会回 401，不该让「退出」按钮报错。
      if (!(error instanceof ApiError)) throw error;
    }
    api.setToken(null);
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const current = await api.me();
    setUser(current);
  }, []);

  const value = useMemo<AuthState>(
    () => ({ user, ready, login, register, logout, refreshUser }),
    [user, ready, login, register, logout, refreshUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
