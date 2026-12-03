import { Outlet } from 'react-router-dom';

import Topbar from './Topbar';

export default function AppLayout() {
  return (
    <div className="flex min-h-full flex-col">
      <Topbar />

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto w-full max-w-6xl px-4 py-4 text-xs text-slate-400">
          校园跑腿 · 任务 E 前端基建（广场 / 发布 / 登录）。详情、我的、钱包、后台由任务 F 接入。
        </div>
      </footer>
    </div>
  );
}
