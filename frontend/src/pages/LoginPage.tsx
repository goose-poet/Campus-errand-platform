import { useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';

import Button from '../components/common/Button';
import Input from '../components/common/Input';
import { useToast } from '../components/common/Toast';
import { useAuth } from '../contexts/AuthContext';
import { ApiError } from '../services/api';

type Tab = 'login' | 'register';

const DEMO_ACCOUNTS = [
  { role: '学生', username: 'student01', password: '123456' },
  { role: '跑腿员', username: 'runner01', password: '123456' },
  { role: '管理员', username: 'admin', password: 'admin123' },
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
      setError('请填写用户名和密码');
      return;
    }

    if (tab === 'register') {
      if (!email.trim().toLowerCase().endsWith(CAMPUS_EMAIL_SUFFIX)) {
        setFieldErrors({ email: `必须使用学校邮箱（${CAMPUS_EMAIL_SUFFIX}）` });
        return;
      }
      if (password.length < 8) {
        setFieldErrors({ password: '密码至少 8 位' });
        return;
      }
    }

    setSubmitting(true);
    try {
      if (tab === 'login') {
        await login(username.trim(), password);
        toast.push('登录成功', 'success');
      } else {
        await register({
          username: username.trim(),
          email: email.trim(),
          password,
          ...(phone.trim() ? { phone: phone.trim() } : {}),
        });
        toast.push('注册成功，已自动登录', 'success');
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
        setError('网络异常，请确认后端已启动');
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
            跑
          </span>
          校园跑腿
        </div>

        <div>
          <h1 className="text-3xl font-semibold leading-tight">
            把「帮个忙」
            <br />
            变成一次有保障的交易
          </h1>
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-slate-300">
            悬赏发布即冻结托管，成交后平台自动分账；投标、选中、履约、评价全程留痕，
            再也不用在微信群里对账。
          </p>

          <dl className="mt-8 grid grid-cols-3 gap-4 text-sm">
            <div>
              <dt className="text-slate-400">资金</dt>
              <dd className="mt-1 font-medium">全程托管</dd>
            </div>
            <div>
              <dt className="text-slate-400">佣金</dt>
              <dd className="mt-1 font-medium">成交价 10%</dd>
            </div>
            <div>
              <dt className="text-slate-400">纠纷</dt>
              <dd className="mt-1 font-medium">管理员裁决</dd>
            </div>
          </dl>
        </div>

        <p className="text-xs text-slate-500">计算机学院 · 数据库课程设计 · 任务 E</p>
      </aside>

      <main className="flex items-center justify-center px-4 py-10">
        <div className="w-full max-w-sm">
          <div className="mb-6 lg:hidden">
            <div className="flex items-center gap-2 text-lg font-semibold text-slate-900">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm text-white">
                跑
              </span>
              校园跑腿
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
                {item === 'login' ? '登录' : '注册'}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
            <Input
              label="用户名"
              required
              value={username}
              onValueChange={setUsername}
              placeholder="student01"
              error={fieldErrors.username}
            />

            {tab === 'register' && (
              <>
                <Input
                  label="学校邮箱"
                  required
                  type="email"
                  value={email}
                  onValueChange={setEmail}
                  placeholder={`yourname${CAMPUS_EMAIL_SUFFIX}`}
                  error={fieldErrors.email}
                  hint="仅限 @my.cityu.edu.hk 邮箱"
                />
                <Input
                  label="手机号"
                  type="tel"
                  value={phone}
                  onValueChange={setPhone}
                  placeholder="选填"
                  error={fieldErrors.phone}
                />
              </>
            )}

            <Input
              label="密码"
              required
              type="password"
              value={password}
              onValueChange={setPassword}
              placeholder={tab === 'register' ? '至少 8 位' : '••••••'}
              error={fieldErrors.password}
            />

            {error && (
              <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
                {error}
              </p>
            )}

            <Button type="submit" fullWidth loading={submitting}>
              {tab === 'login' ? '登录' : '注册并登录'}
            </Button>
          </form>

          <div className="mt-6">
            <p className="mb-2 text-xs text-slate-500">演示账号（点一下自动填）</p>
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
