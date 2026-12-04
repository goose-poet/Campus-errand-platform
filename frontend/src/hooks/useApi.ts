/**
 * 列表/详情页的取数hook。放到 frontend/src/hooks/useApi.ts。
 *
 * 设计取舍（写在最前面，F 的人先看这段）：
 *   - 只负责「拉一次 + 手动重载」，不做缓存、不做轮询。竞态用 requestId 挡掉：
 *     筛选条件快速切换时，后发的请求先返回会覆盖新数据，这是最容易漏的 bug。
 *   - 错误统一是 ApiError，页面上直接显示 e.message —— 后端 message 本来就是中文。
 *   - 卸载后不再 setState，避免 React 警告。
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../services/api';

export interface UseApiState<T> {
  data: T | null;
  loading: boolean;
  error: string;
  /** 重新请求；返回 Promise 便于「保存后刷新」串起来写 */
  reload: () => Promise<void>;
}

/**
 * @param fetcher 每次依赖变化时调用；必须用 useCallback 包，否则会无限循环
 * @param deps    与 fetcher 一起变的条件（筛选值、页码、路径参数）
 * @param options.enabled=false 时先不发请求（例如未登录、参数尚未就绪）
 */
export function useApi<T>(
  fetcher: () => Promise<T>,
  deps: unknown[] = [],
  options: { enabled?: boolean } = {},
): UseApiState<T> {
  const { enabled = true } = options;
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState('');

  const latest = useRef(0);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const run = useCallback(async () => {
    if (!enabled) { setLoading(false); return; }
    const ticket = ++latest.current;
    setLoading(true);
    setError('');
    try {
      const next = await fetcher();
      // 只有最后一次发出的请求可以写状态
      if (mounted.current && ticket === latest.current) setData(next);
    } catch (e) {
      if (mounted.current && ticket === latest.current) {
        setError(e instanceof ApiError ? e.message : 'Failed to load, please retry.');
      }
    } finally {
      if (mounted.current && ticket === latest.current) setLoading(false);
    }
  }, [fetcher, enabled]);

  // 依赖数组展开会让 React 的 deps 长度变化；用序列化后的 key 代替。
  const depsKey = JSON.stringify(deps);
  useEffect(() => { void run(); }, [run, depsKey]);

  return { data, loading, error, reload: run };
}
