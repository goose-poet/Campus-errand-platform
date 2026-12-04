import { Link, NavLink, useNavigate } from 'react-router-dom';

import { useAuth } from '../../contexts/AuthContext';
import { formatMoney } from '../../utils/format';
import Badge from '../common/Badge';
import { useToast } from '../common/Toast';

interface NavItem {
  to: string;
  label: string;
  end?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Board', end: true },
  { to: '/tasks/new', label: 'Publish' },
  { to: '/my', label: 'My orders' },
  { to: '/wallet', label: 'Wallet' },
];

export default function Topbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const handleLogout = async () => {
    try {
      await logout();
      toast.push('Signed out', 'success');
    } catch {
      toast.push('Sign-out failed, please retry', 'error');
    } finally {
      navigate('/login', { replace: true });
    }
  };

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-14 w-full max-w-6xl items-center gap-6 px-4">
        <Link to="/" className="flex items-center gap-2 font-semibold text-slate-900">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-brand-600 text-sm text-white">
            CE
          </span>
          Campus Errand
        </Link>

        <nav className="hidden items-center gap-1 sm:flex">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `rounded-lg px-3 py-1.5 text-sm transition ${
                  isActive
                    ? 'bg-brand-50 font-medium text-brand-700'
                    : 'text-slate-600 hover:bg-slate-100'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}

          {/* 后台只对 admin 出现；D 的 F28 接口未上线前，这一项进去是占位页。 */}
          {user?.role === 'admin' && (
            <NavLink
              to="/admin"
              className={({ isActive }) =>
                `rounded-lg px-3 py-1.5 text-sm transition ${
                  isActive
                    ? 'bg-brand-50 font-medium text-brand-700'
                    : 'text-slate-600 hover:bg-slate-100'
                }`
              }
            >
              Admin
            </NavLink>
          )}
        </nav>

        <div className="ml-auto flex items-center gap-3">
          {user && (
            <>
              <span className="hidden text-sm text-slate-500 sm:inline">Balance</span>
              <span className="tabular-nums text-sm font-semibold text-slate-900">
                {formatMoney(user.balance_cents)}
              </span>

              {user.runner_status === 'approved' && (
                <Badge tone="green">Runner</Badge>
              )}
              {user.role === 'admin' && <Badge tone="violet">Admin</Badge>}

              <span className="text-sm text-slate-700">{user.username}</span>

              <button
                type="button"
                onClick={handleLogout}
                className="rounded-lg px-2.5 py-1.5 text-sm text-slate-500 transition hover:bg-slate-100 hover:text-slate-700"
              >
                Sign out
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
