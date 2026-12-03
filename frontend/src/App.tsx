import { Link, Route, Routes } from 'react-router-dom';

import EmptyState from './components/common/EmptyState';
import AppLayout from './components/layout/AppLayout';
import AuthGuard from './components/layout/AuthGuard';
import LoginPage from './pages/LoginPage';
import TaskBoardPage from './pages/TaskBoardPage';
import TaskCreatePage from './pages/TaskCreatePage';

/**
 * 4 个占位页面。故意写成 App.tsx 内部的小组件，不新建文件：
 * 21 个组件的清单是冻结的，多一个 .tsx 验收时会被问「这是谁的」。
 */
function Placeholder({ name, note }: { name: string; note?: string }) {
  return (
    <EmptyState
      icon="🚧"
      title={`${name}由任务 F 实现`}
      description={note ?? '路由已经挂好，F 把 App.tsx 里这一行换成真实页面即可。'}
    />
  );
}

function NotFound() {
  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <EmptyState
        icon="🧭"
        title="页面不存在"
        description="检查一下地址，或者回广场看看。"
        action={
          <Link to="/" className="text-sm font-medium text-brand-600 underline">
            回到广场
          </Link>
        }
      />
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      {/* AuthGuard 在外、AppLayout 在内：未登录时连顶栏都不渲染 */}
      <Route element={<AuthGuard />}>
        <Route element={<AppLayout />}>
          <Route index element={<TaskBoardPage />} />
          <Route path="tasks/new" element={<TaskCreatePage />} />

          {/* ↓↓↓ 以下 4 条由任务 F 替换成真实页面 ↓↓↓ */}
          <Route
            path="tasks/:id"
            element={
              <Placeholder
                name="订单详情页"
                note="F 的 TaskDetailPage：状态步进、时间线、投标列表、评价。路由参数 id 已可用。"
              />
            }
          />
          <Route path="my" element={<Placeholder name="我的订单页" />} />
          <Route path="wallet" element={<Placeholder name="钱包页" />} />
          <Route path="admin" element={<Placeholder name="后台统计页" />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
