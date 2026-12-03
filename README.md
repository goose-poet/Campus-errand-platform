# Campus Errand · 任务 E 交付包（前端基建 + 交易主流程）

这是六人分工中 **任务 E** 的交付物：Vite + React 18 + TypeScript + Tailwind 的完整前端基建，
加上 E 负责的三个页面（登录、任务广场、发布任务）。

它**不是**整站前端 —— 订单详情、我的订单、钱包、后台统计四个页面属于任务 F，
本包已经把这四条路由挂成占位，四个页面文件也建好留空（`export {}`），
F 只需实现它们、把 `src/App.tsx` 里对应的四行 `<Placeholder />` 换掉。

> 2026-12-03 已按最新队友包对齐：同学 D 的 `part-D-2` 两个补丁合入后端后，
> 方案里的 20 个接口**全部可用**，包括原来缺的 F13 履约推进、F19 评价、F21 申诉、
> F24 流水、F25 充值、F28 后台统计、F33 裁决。F 需要的接口清单见
> `docs/任务E交接说明.md` §9；E 自身用到的 10 个封装没有任何变化。

```
3 个页面 / 14 个组件 / 10 个接口封装 / 9 人日
```

## 快速开始

### 1. 先跑后端（part-A 为准）

```bash
cd campus-errand/backend
python3 -m venv ../.venv
../.venv/bin/pip install -r requirements.txt
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py seed_demo          # 造演示数据
../.venv/bin/python manage.py runserver 127.0.0.1:8000
```

### 2. 再跑前端

```bash
cd campus-errand/frontend
npm install
npm run dev            # http://127.0.0.1:5173
```

`vite.config.ts` 已把 `/api` 代理到 `127.0.0.1:8000`，所以 `src/services/api.ts` 里的
`BASE` 是 `/api` 而不是完整域名 —— 换环境不用改代码。

### 3. 演示账号

| 角色 | 账号 | 密码 |
| --- | --- | --- |
| 学生（需求方） | `student01` | `123456` |
| 跑腿员 | `runner01` | `123456` |
| 管理员 | `admin` | `admin123` |

登录页有「点一下自动填」，答辩时不必手打。

## 目录

```
frontend/
├── package.json           react 18 / react-router-dom 6 / tailwind 3
├── vite.config.ts         @/ 别名 + /api 代理
├── tsconfig.json          单文件配置（不做 project references）
├── tailwind.config.js     brand 色板 + shadow-card
└── src/
    ├── main.tsx           BrowserRouter → ToastProvider → AuthProvider → App
    ├── App.tsx            7 条路由，4 个占位
    ├── types.ts           ★ 与后端序列化器逐字对齐（F 只许追加）
    ├── services/api.ts    ★ request<T>() + 10 个封装 + F 区段接口速查注释
    ├── utils/
    │   ├── format.ts      ★ 金额/时间/状态文案的唯一来源
    │   └── printPrice.ts  文印计价（与 rules.py 单价表逐值一致）
    ├── hooks/useApi.ts    ★ data/loading/error/reload，带竞态保护
    ├── contexts/AuthContext.tsx
    ├── components/
    │   ├── layout/        AppLayout · Topbar · AuthGuard   （E 负责）
    │   ├── common/        Button Input Modal Badge Toast
    │   │                  EmptyState Pagination StatCard    （E 负责）
    │   ├── task/          TaskCard · TaskFilterBar · TaskForm（E 负责）
    │   │                  StatusStepper · TaskTimeline
    │   │                  BidList · ReviewModal              （F，空文件）
    │   └── admin/         DailyTrendChart · CategoryPie
    │                      DisputeTable                       （F，空文件）
    └── pages/             LoginPage · TaskBoardPage · TaskCreatePage（E 负责）
                           TaskDetailPage · MyPage · WalletPage · AdminPage（F，空文件）

harness/                    验收脚本（不属于产品代码，但别删）
├── css.cjs                 单跑 Tailwind/PostCSS，验证样式管线
└── run.cjs                 jsdom 挂载真实 App，连真后端跑完整流程
```

★ 标记的 5 个文件是**契约**，F 的代码依赖它们。改字段要通知 F。

`node_modules/`（约 370 MB）与 `build/` 是本机验证时生成的，**不属于交付内容**，
都已在 `.gitignore` 里；打包给别人前删掉即可，对方 `npm install` 就能重建。

## 验证

本包**不是「写完没跑过」**。交付前在真实后端上跑过三件事：

```bash
npm run typecheck      # tsc --noEmit，0 错
npm run verify         # 编译成 CommonJS → jsdom 里把整个应用挂起来 → 打真后端跑完整流程
npm run build          # 生产构建（本机沙箱跑不了，见「已知限制」第 3 条）
```

`npm run verify` 会启动一份 `jsdom`，挂载真实的 `<App />`，连 `127.0.0.1:8000`
上的 Django，模拟点击完成：登录 → 广场筛选/搜索/清空 → 发布普通单 → 校验拦截 →
发布文印单（前后端算价对账）→ 取消退款 → 退出 → 登录后回跳。**83 条断言全通过**（样式管线 8 条 + 功能流程 75 条）。

| 验证项 | 结果 |
| --- | --- |
| `tsc --noEmit` | 0 错（TS 5.9.3，strict） |
| `harness/css.cjs`（Tailwind/PostCSS 单跑） | 8 / 8 |
| `harness/run.cjs`（jsdom + 真后端） | **75 / 75** |
| 后端自带 Django 测试（合入 D-2 的 0001/0002 补丁后） | **87 个用例通过** |
| `vite build` | 沙箱内无法验证（原生二进制被禁），需你本机确认 |

E 的逐项人工验收见 `docs/验收自检清单.md`，交接细节见 `docs/任务E交接说明.md`。

## 已知限制

1. **订单详情等 4 个页面是占位**，由 F 实现；本包内点「查看详情」会看到占位卡片。
2. **后端已经补齐了**（2026-12-03 的 D-2 交付，补丁 0001+0002 已合入并实测）：
   履约推进 F13、评价 F19、申诉 F21、裁决 F33、钱包流水 F24、充值 F25、后台统计 F28 全部可用，
   发布 → 投标 → 选人 → 推进 → 确认收货结算 → 评价 这条链路我用 curl 跑通过。
   E 用不到这些接口，所以本包代码不受影响；F 可以直接开工，见 `docs/任务E交接说明.md` §9。
3. 依赖已实际安装、`tsc --noEmit` 0 错、`npm run verify` 83/83，版本见 `package.json`；
   但 `vite build` 未在本机跑通 —— 沙箱不让 dlopen 下载回来的 rollup/esbuild 原生二进制
   （`ERR_DLOPEN_FAILED`，Team ID 不匹配），属于执行环境限制，与代码无关。
   你本机正常 `npm install` 后 `npm run build` 应该能过；真过不了请先怀疑环境而不是源码。
4. `jsdom` 是 **devDependency**，只服务 `npm run verify` 这套验收脚本，不会进产物。
   `harness/run.cjs` 需要后端已 `seed_demo` 且在 8000 上跑着，否则会连不上。

## 更新记录

**2026-12-03（对齐最新队友包）**

- 后端：把 `part-D-2/patches/0001、0002` 合到 part-A 的 `backend/`（零冲突），
  `manage.py test errand` **78 → 87 个用例全过**；用 curl 跑通「发布 → 投标 → 选人 → 推进 →
  确认收货结算 → 评价」，证据在 `verification/settlement-chain.txt`。
- 前端：补上 F 的 4 个页面空文件（`TaskDetailPage/MyPage/WalletPage/AdminPage.tsx`），
  7 页清单齐了；`services/api.ts` 的 F 区段改成 10 个接口的速查注释（路径、请求体、边界）。
- 文档：`docs/任务E交接说明.md` 新增 §9「D-2 合入后的后端现状」，把「D 欠 5 个接口」
  这类过期结论全部改掉；`docs/验收自检清单.md` 的已知不通过项同步更新。
- 新增 `verification/`（放验证证据与复现方式），与队友包的目录形态对齐。
- E 自己的代码与 10 个封装**没有变**，`npm run verify` 仍是 83/83。
