import { Link, Route, Routes } from 'react-router-dom';

import EmptyState from './components/common/EmptyState';
import AppLayout from './components/layout/AppLayout';
import AuthGuard from './components/layout/AuthGuard';
import LoginPage from './pages/LoginPage';
import TaskBoardPage from './pages/TaskBoardPage';
import TaskCreatePage from './pages/TaskCreatePage';
import TaskDetailPage from './pages/TaskDetailPage';
import MyPage from './pages/MyPage';
import WalletPage from './pages/WalletPage';
import AdminPage from './pages/AdminPage';

function NotFound() {
  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <EmptyState
        icon="🧭"
        title="Page not found"
        description="Check the address, or head back to the board."
        action={
          <Link to="/" className="text-sm font-medium text-brand-600 underline">
            Back to board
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

          <Route path="tasks/:id" element={<TaskDetailPage />} />
          <Route path="my" element={<MyPage />} />
          <Route path="wallet" element={<WalletPage />} />
          <Route path="admin" element={<AdminPage />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
