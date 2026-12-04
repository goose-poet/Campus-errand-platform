import { useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';

import Button from '../components/common/Button';
import Input from '../components/common/Input';
import { useToast } from '../components/common/Toast';
import { useAuth } from '../contexts/AuthContext';
import { ApiError } from '../services/api';

type Tab = 'login' | 'register';

const DEMO_ACCOUNTS = [
  { role: 'Student', username: 'student01', password: '123456' },
  { role: 'Runner', username: 'runner01', password: '123456' },
  { role: 'Admin', username: 'admin', password: 'admin123' },
];

const CAMPUS_EMAIL_SUFFIX = '@my.cityu.edu.hk';

function firstMessage(value: string | string[] | undefined): string {
  if (!value) return '';
  return Array.isArray(value) ? (value[0] ?? '') : value;
}

export default function LoginPage() {
  const { user, login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();

  const [tab, setTab] = useState<Tab>('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const redirectTo = (location.state as { from?: string } | null)?.from ?? '/';

  if (user) return <Navigate to={redirectTo} replace />;

  const switchTab = (next: Tab) => {
    setTab(next);
    setError('');
    setFieldErrors({});
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');
    setFieldErrors({});

    if (!username.trim() || !password) {
      setError('Enter your username and password');
      return;
    }

    if (tab === 'register') {
      if (!email.trim().toLowerCase().endsWith(CAMPUS_EMAIL_SUFFIX)) {
        setFieldErrors({ email: `Must use a campus email (${CAMPUS_EMAIL_SUFFIX})` });
        return;
      }
      if (password.length < 8) {
        setFieldErrors({ password: 'Password must be at least 8 characters' });
        return;
      }
    }

    setSubmitting(true);
    try {
      if (tab === 'login') {
        await login(username.trim(), password);
        toast.push('Signed in', 'success');
      } else {
        await register({
          username: username.trim(),
          email: email.trim(),
          password,
          ...(phone.trim() ? { phone: phone.trim() } : {}),
        });
        toast.push('Account created and signed in', 'success');
      }
      navigate(redirectTo, { replace: true });
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
        if (caught.fields) {
          const flat: Record<string, string> = {};
          for (const [key, value] of Object.entries(caught.fields)) {
            const message = firstMessage(value);
            if (message) flat[key] = message;
          }
          setFieldErrors(flat);
        }
      } else {
        setError('Network error; make sure the backend is running');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* 左侧品牌区：只在宽屏出现，小屏把空间全留给表单 */}
      <aside className="hidden flex-col justify-between bg-slate-900 p-10 text-white lg:flex">
        <div className="flex items-center gap-2 text-lg font-semibold">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm">
            CE
          </span>
          Campus Errand
        </div>

        <div>
          <h1 className="text-3xl font-semibold leading-tight">
            Turn “running an errand”
            <br />
            into a protected transaction
          </h1>
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-slate-300">
            Rewards are escrowed on publish and settled automatically; bidding, selection, fulfilment and reviews all leave a record,
            so nobody has to reconcile payments in a chat group.
          </p>

          <dl className="mt-8 grid grid-cols-3 gap-4 text-sm">
            <div>
              <dt className="text-slate-400">Funds</dt>
              <dd className="mt-1 font-medium">Fully escrowed</dd>
            </div>
            <div>
              <dt className="text-slate-400">Commission</dt>
              <dd className="mt-1 font-medium">10% of the settled price</dd>
            </div>
            <div>
              <dt className="text-slate-400">Dispute</dt>
              <dd className="mt-1 font-medium">Admin ruling</dd>
            </div>
          </dl>
        </div>
      </aside>

      <main className="flex items-center justify-center px-4 py-10">
        <div className="w-full max-w-sm">
          <div className="mb-6 lg:hidden">
            <div className="flex items-center gap-2 text-lg font-semibold text-slate-900">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm text-white">
                CE
              </span>
              Campus Errand
            </div>
          </div>

          <div className="mb-5 flex rounded-xl bg-slate-100 p-1">
            {(['login', 'register'] as Tab[]).map((item) => (
              <button
                key={item}
                type="button"
                onClick={() => switchTab(item)}
                className={`flex-1 rounded-lg py-2 text-sm font-medium transition ${
                  tab === item ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'
                }`}
              >
                {item === 'login' ? 'Sign in' : 'Sign up'}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
            <Input
              label="Username"
              required
              value={username}
              onValueChange={setUsername}
              placeholder="student01"
              error={fieldErrors.username}
            />

            {tab === 'register' && (
              <>
                <Input
                  label="Campus email"
                  required
                  type="email"
                  value={email}
                  onValueChange={setEmail}
                  placeholder={`yourname${CAMPUS_EMAIL_SUFFIX}`}
                  error={fieldErrors.email}
                  hint="Only @my.cityu.edu.hk addresses"
                />
                <Input
                  label="Phone"
                  type="tel"
                  value={phone}
                  onValueChange={setPhone}
                  placeholder="Optional"
                  error={fieldErrors.phone}
                />
              </>
            )}

            <Input
              label="Password"
              required
              type="password"
              value={password}
              onValueChange={setPassword}
              placeholder={tab === 'register' ? 'At least 8 characters' : '••••••'}
              error={fieldErrors.password}
            />

            {error && (
              <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
                {error}
              </p>
            )}

            <Button type="submit" fullWidth loading={submitting}>
              {tab === 'login' ? 'Sign in' : 'Create account and sign in'}
            </Button>
          </form>

          <div className="mt-6">
            <p className="mb-2 text-xs text-slate-500">Demo accounts (click to fill)</p>
            <div className="flex flex-wrap gap-2">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.username}
                  type="button"
                  onClick={() => {
                    switchTab('login');
                    setUsername(account.username);
                    setPassword(account.password);
                  }}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-600 transition hover:border-brand-200 hover:text-brand-700"
                >
                  {account.role} · {account.username}
                </button>
              ))}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
