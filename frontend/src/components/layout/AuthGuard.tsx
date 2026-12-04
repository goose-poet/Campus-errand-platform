import { Navigate, Outlet, useLocation } from 'react-router-dom';

import { useAuth } from '../../contexts/AuthContext';

function FullScreenLoading() {
  return (
    <div className="flex min-h-screen items-center justify-center gap-3 text-sm text-slate-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600" />
      Restoring your session…
    </div>
  );
}

/**
 * 受保护路由的守卫。挂在 layout 路由上，子路由全部继承。
 * 记住来源地址，登录后能跳回原来想去的地方。
 */
export default function AuthGuard() {
  const { user, ready } = useAuth();
  const location = useLocation();

  if (!ready) return <FullScreenLoading />;

  if (!user) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    );
  }

  return <Outlet />;
}
