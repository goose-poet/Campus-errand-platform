# 任务 E 交接说明

> 交付人：任务 E（前端 1） · 覆盖 E1–E11 · 25 个源文件 + 5 个契约文件
> 依据：`part-A` 分支的真实后端代码（不是开发方案原文，方案与代码有多处不符，见 §4.6）

---

## 0. 一句话

本包交付**前端基建 + 交易主流程的三个页面**：登录、任务广场、发布任务。
基建（类型、请求、鉴权、布局、8 个通用组件）是为任务 F 准备的，F 的四个页面直接建在上面。

**不含**：订单详情、我的订单、钱包、后台统计（任务 F）。

---

## 1. 文件清单 → 任务编号

| 任务 | 文件 | 说明 |
| --- | --- | --- |
| E1 | `frontend/package.json`、`vite.config.ts`、`tsconfig.json`、`tailwind.config.js`、`postcss.config.js`、`index.html`、`src/main.tsx`、`src/App.tsx`、`src/index.css`、`src/vite-env.d.ts` | 7 条路由，4 个占位 |
| E2 | `src/types.ts`（204 行） | 与序列化器逐字对齐 |
| E3 | `src/services/api.ts` 的 `request<T>()` / `setToken()` / `ApiError` | 401 自动清 token |
| E4 | 同上，10 个封装 | F01 F02 F03 F04 F08 F09 F10 F11 F12 F23 |
| E5 | `src/contexts/AuthContext.tsx`、`src/hooks/useApi.ts` | 刷新保持登录；请求竞态保护 |
| E6 | `src/components/layout/{AppLayout,Topbar,AuthGuard}.tsx` | 三角色菜单不同 |
| E7 | `src/components/common/` 8 个文件 | Button Input Modal Badge Toast EmptyState Pagination StatCard |
| E8 | `src/pages/LoginPage.tsx` | 登录/注册双 Tab + 演示账号一键填 |
| E9 | `src/pages/TaskBoardPage.tsx`、`components/task/{TaskCard,TaskFilterBar}.tsx` | 筛选/排序/分页/空态/超时置灰 |
| E10 | `src/pages/TaskCreatePage.tsx`、`components/task/TaskForm.tsx` | 明细行 + 文印规格 + 实时计价 + 托管预览 |
| E11 | `src/utils/format.ts`、`src/utils/printPrice.ts` | 金额整数分，无浮点 |

F 负责的 7 个组件已建空文件（`export {}`），保证 21 个组件的清单完整：
`components/task/{StatusStepper,TaskTimeline,BidList,ReviewModal}.tsx`、
`components/admin/{DailyTrendChart,CategoryPie,DisputeTable}.tsx`。

另外三个**不属于 E 的十项、但交付必须带**的东西：

| 文件 | 为什么在 |
| --- | --- |
| `frontend/tsconfig.build.json` | 把 `src` 编成 CommonJS，供 node 侧验收脚本 `require` |
| `frontend/harness/css.cjs` | 无打包器时单独验 Tailwind/PostCSS 管线 |
| `frontend/harness/run.cjs` | jsdom 挂载真实 App，连真后端跑完整流程 |

---

## 2. 首次运行

```bash
# 后端（part-A）
cd backend && python3 -m venv ../.venv && ../.venv/bin/pip install -r requirements.txt
../.venv/bin/python manage.py migrate && ../.venv/bin/python manage.py seed_demo
../.venv/bin/python manage.py runserver 127.0.0.1:8000

# 前端
cd frontend && npm install
npm run typecheck        # tsc --noEmit，0 错（已验证）
npm run verify           # 样式管线 + jsdom 挂载整个 App 打真后端，83/83（已验证）
npm run dev              # http://127.0.0.1:5173
```

`npm run verify` 的后两个前提：后端已 `migrate` + `seed_demo` + 跑在 `127.0.0.1:8000`。
脚本会**真的下单花钱**（富余断言，可反复跑），并会新建一个 `e2e<随机串>` 账号。

**这个包要覆盖 `part-A/frontend/` 的对应文件**，不是并列新增。`part-A/frontend` 里 20 个
`.tsx` 是 0 字节的空脚手架，本包把它们全部实现；`package.json` 新增了
`react-router-dom`、`tailwindcss@3`、`@vitejs/plugin-react` 等依赖。

---

## 3. 与后端联调的三条硬口径

### 3.1 鉴权

```
Authorization: Token <key>          ← 不是 Bearer
POST /api/auth/login/  → { user, token }   ← 字段叫 token，不是 key
POST /api/auth/logout/ → 200 { detail }    ← 不是 204
```

token 存 `localStorage['campus_errand.token']`；任何响应 401 → 清 token + 通知 `AuthContext` →
`AuthGuard` 弹回 `/login` 并记住来源地址。

### 3.2 金额与时间

- 金额**全部是整数分**，字段名以 `_cents` 结尾。前端只在输入框里出现「元」，提交前用
  `toCents()` 转分；`toCents` 用字符串切分而不是 `parseFloat(s) * 100`（后者在 1.15 这类值上会差 1 分）。
- `deadline` 必须带时间。`datetime-local` 给出 `YYYY-MM-DDTHH:mm`，提交时补 `:00`；
  纯日期会被后端 400。后端会把 naive 时间按 `Asia/Shanghai` 解释。
- 剩余时间**只用服务端返回的 `minutes_left`**，前端不自己拿 `deadline` 求差（时区与时钟偏差都会出问题）。

### 3.3 错误

```json
{ "code": "INSUFFICIENT_BALANCE", "message": "余额不足…", "fields": { "est_cost_cents": "…" } }
```

| code | HTTP | 前端处理 |
| --- | --- | --- |
| `VALIDATION_ERROR` | 400 | 表单内联提示（登录失败也是这个，**不是 401**） |
| `UNAUTHENTICATED` | 401 | 清 token，弹回登录 |
| `FORBIDDEN` | 403 | toast |
| `NOT_FOUND` | 404 | 空态 |
| `INVALID_STATE` / `DUPLICATE` | 409 | toast + 刷新数据 |
| `INSUFFICIENT_BALANCE` / `RULE_VIOLATION` | 422 | 发布页显示「去充值」引导条 |

---

## 4. 关键实现决策（为什么这么写）

### 4.1 契约先行，5 个文件是「禁改区」

`types.ts` / `services/api.ts` / `utils/format.ts` / `utils/printPrice.ts` / `hooks/useApi.ts`
是 F 的编译依赖。F 只能**追加**，不能改已有字段与方法，否则两边同时挂。
`api.ts` 末尾已留 `// ===== F 区段 =====`，F 的 8 个封装写在那行之后。

### 4.2 占位页写成 `App.tsx` 内部组件

21 个组件是冻结清单，多一个 `Placeholder.tsx` 验收时会被问「这是谁的」。所以占位是
`App.tsx` 里的一个局部函数组件，F 用真实页面替换对应 `<Route>` 的 `element` 即可。

### 4.3 文印单不传 `items`

后端 `create_task` 会用一行 `{item_name: "A4 文印", quantity: copies, unit_price_cents: price // copies}`
**覆盖**请求里的 `items`。前端传了也只是白传，还要承担「算不一致就 400」的风险 —— 所以文印分支
只传 `print_*` 与 `est_cost_cents`，`items` 交给服务端生成。

### 4.4 文印价前端也照算一遍

`estimatePrintPrice` 与后端 `rules.estimate_print_price` 是同一个公式：
`sheets = duplex ? ceil(pages / 2) : pages`，`price = sheets * copies * 单价`。
单价表 `A4 黑白 20 / A4 彩色 80 / A3 黑白 40 / A3 彩色 160`（分/张）与
`_PRICE_PER_SHEET_CENTS` 逐值一致。**前端算价有两个用途**：实时预览、以及把
`est_cost_cents` 填进 payload。提示语里已说明「价格由服务端计算」，避免用户以为可以砍价。

### 4.5 筛选变更一律回第 1 页

后端对 F08 `page` 超过末页时返回**空数组**（不是最后一页，而 F24 钱包流水是返回末页）。
两端语义不一致，前端统一策略：**筛选一变就 `setPage(1)`**，不依赖后端夹取。

### 4.6 不照开发方案写，照代码写

方案与真实代码的差异（已按代码实现）：

| 方案写法 | 实际 |
| --- | --- |
| 15 个索引 | **18 个** |
| `role = user/runner/admin` | **只有 `member` / `admin`**，跑腿员靠 `runner_status` |
| 钱包流水 5 种 | **6 种**（多一个 `adjust`） |
| `print_duplex` 0/1 | **布尔**（`BooleanField`），且非文印单不是 null，是默认值 `true` |

最后一条最容易踩：非文印单的 `print_copies / print_color / print_duplex / print_paper`
仍是 `1 / 'bw' / true / 'A4'`。**判断是否文印单只能用 `category === 'print'`**，
不能用「字段是否为 null」，否则每张餐饮单都会显示「双面 A4 黑白」。

---

## 5. 交给 F 的东西

### 5.1 可直接用

```ts
import type { TaskDetail, Bid, WalletSummary } from '../types';
import { formatMoney, statusMeta, formatLeft, isOpenAndLive } from '../utils/format';
import { useApi } from '../hooks/useApi';
import { getTask, listBids /* F 区段自行追加 */ } from '../services/api';
import Button from '../components/common/Button';
import Modal from '../components/common/Modal';
```

`useApi` 的用法（列表页）：

```tsx
const fetcher = useCallback(() => getTask(id), [id]);
const { data, loading, error, reload } = useApi(fetcher, [id]);
```

### 5.2 路由占位（F 只改这 4 行）

`src/App.tsx`：

```tsx
<Route path="tasks/:id" element={<Placeholder name="订单详情页" … />} />
<Route path="my"          element={<Placeholder name="我的订单页" />} />
<Route path="wallet"      element={<Placeholder name="钱包页" />} />
<Route path="admin"       element={<Placeholder name="后台统计页" />} />
```

替换为 `<TaskDetailPage />` 等即可，路由结构不要动（`AuthGuard` 在外、`AppLayout` 在内）。

### 5.3 组件 props 约定

| 组件 | props |
| --- | --- |
| `Button` | `variant: primary\|secondary\|ghost\|danger`、`size: sm\|md`、`loading`、`fullWidth` |
| `Input` | `label`、`error`、`hint`、`value`、`onValueChange(value)`、`type` |
| `Badge` | `tone: green\|blue\|amber\|red\|gray\|violet` |
| `Modal` | `open`、`title`、`onClose`、`children`、`footer` |
| `EmptyState` | `icon`、`title`、`description`、`action` |
| `Pagination` | `page`、`pageSize`、`total`、`onChange(page)` |
| `StatCard` | `label`、`value`、`hint`、`tone`、`action` |

`Toast` 不是组件而是 Provider + hook：`const toast = useToast(); toast.push('已保存', 'success')`。

---

## 6. 已知限制与待对齐（重要）

### 6.1 与前端有关的

1. **`tsc --noEmit` 已实跑通过（0 错），`npm run verify` 83/83。** 依赖已实际装好：
   react 18.3.1 / react-router-dom 6.30.6 / vite 5.4.21 / typescript 5.9.3 / tailwindcss 3.4.19。
   `vite build` 未跑通，原因是本机沙箱禁止 dlopen 下载来的 rollup/esbuild 原生二进制
   （`ERR_DLOPEN_FAILED`），不是代码问题；你本机 `npm run build` 应正常。
   → 详见 §8「验证记录」。
2. **详情页是占位**，广场卡片点进去看不到投标列表 —— 这是 F 的范围，不是缺失。
3. **超时置灰的卡片不可点**（`isOpenAndLive` 为 false 时渲染成 `div` 而非 `Link`）。
   如果产品希望仍可查看详情，把 `TaskCard` 末尾的分支去掉即可。
4. **发布成功后不跳详情页**，改为在页面内显示成功卡片（订单号、托管额、冻结后余额）。
   原因同上：详情页还没有。F 上线后可改成 `navigate('/tasks/' + id)`。

### 6.2 团队级问题（建议在群里提）

1. **管理员永远拿不到管理动作**：`backend/errand/serializers/task.py` 的 `task_detail_data()`
   调用 `detail_viewer_fields(..., viewer=Viewer(viewer.pk) ...)` 时没传 `is_admin`，
   恒为 `False`，`next_statuses` 对 admin 分支全部过滤。修法一行：
   `Viewer(viewer.pk, is_admin=viewer.role == 'admin')`。**F 的 F21/F33 上线后会卡在这。**
2. ~~**T3 分账无调用方**~~ —— **已在 2026-12-03 的 D-2 交付中修复**：`order_service.confirm_receipt()`
   转 `completed` 时会调 `wallet_service.release(task)` 结算（runner 入账 90%、平台佣金 10%、
   差额退发布者）。我实测过：¥20 的单完成后 runner02 的 `income_cents` 增加。**这条可以从群里划掉。**
3. **分页语义不一致**：F08/F12 超末页返空数组，F24 返末页。前端已统一「变更即回第 1 页」。
4. **文印 `est_cost_cents` 是隐形契约**：差 1 分就 400 并挂在字段上。前端已不让用户填这个字段。

### 6.3 数据

`seed_demo` 造的账号邮箱是 `@campus.example`，但**注册接口只接受 `@my.cityu.edu.hk`**。
演示「注册」流程时不要拿种子账号的邮箱试；登录不受影响。
`student01` 余额固定 `150000` 分（¥1500），发布大额任务前注意托管是否够。

---

## 7. 核过的后端事实（证据链）

| 结论 | 出处 |
| --- | --- |
| 单价表 4 档 | `backend/errand/services/rules.py::_PRICE_PER_SHEET_CENTS` |
| 双面按 `(pages+1)//2` | 同文件 `estimate_print_price` |
| 8 态状态机与 `next_statuses` 只放 `advance` | `rules.py::_TRANSITIONS` / `next_statuses` |
| 建单返回 `+ wallet_balance_cents` | `services/order_service.py::create_task` |
| 错误信封与状态码映射 | `errand/utils.py::BusinessError` / `DEFAULT_STATUS` |
| 分页 20/页、上限 50 | `errand/utils.py::StandardPagination` |
| `my_tasks` 无 `requester_credit` | `selectors/task.py` 的单行投影 |
| 文印单覆盖 `items` | `serializers/task.py` 的建单校验 |
| `print_duplex` 是 `BooleanField` | `errand/models.py:245` |
| `escrow_cents = reward + est_cost` | `errand/models.py:323` |
| 种子账号与密码 | `scripts/generate_seed_data.py::_accounts` |

---

## 8. 验证记录（交付前实测）

沙箱里没有浏览器，所以用 `jsdom` 把真实 `<App />` 挂起来，连真后端做端到端模拟。
脚本在 `frontend/harness/run.cjs`，一条命令复现：`npm run verify`。

| 关卡 | 手段 | 结果 |
| --- | --- | --- |
| 类型 | `tsc --noEmit`（strict） | 0 错 |
| 纯函数 | 14 条断言：`formatMoney` / `toCents` / `estimatePrintPrice` / `formatLeft` | 全过 |
| UI 流程 | jsdom 点击：登录 → 广场 → 发布 → 文印单 → 退出 → 登录回跳 | 全过 |
| 金额对账 | 前端预览的文印费与服务端 `est_cost_cents` 必须同值 | 100 分 = ¥1.00 ✓ |
| 接口口径 | 10 个封装逐个点名：注册/登录/退出/me/广场/建单/详情/取消/我的/钱包 | 全过，含 3 个错误码 |
| 后端基线 | `manage.py test errand`（合入 D-2 补丁后） | **87 过 0 失败** |

**测试逼出来的两个真 bug（已修，记在这里防回归）：**

1. `<form>` 少了 `noValidate` → 悬赏填 `0.5` 时，浏览器原生 `min=1` 约束会先拦下提交，
   用户看到的是**英文 tooltip**（`Value must be greater than or equal to 1`）而不是我们自己的
   「悬赏需在 ¥1.00 – ¥500.00 之间」。`TaskForm` 与 `LoginPage` 的表单都补了 `noValidate`，
   现在所有校验文案都走我们自己的红色提示。**别顺手删掉这个属性。**
2. `harness` 里 Node 24 的 `navigator`/`location` 是只读 getter，必须 `Object.defineProperty`。
   （只影响验收脚本，不影响应用代码。）

**没能在这里验证的**：`vite build` 的产物（沙箱禁止 dlopen 原生二进制）、真实浏览器里的
CSS 视觉效果。这两项请在本机 `npm run build && npm run preview` 扫一眼。

---

## 9. 更新：D-2 合入后的后端现状（2026-12-03 对齐最新队友包）

上一版交接里「后端还缺 5 个接口」的说法**作废**。同学 D 的新包 `Campus-errand-platform-part-D-2`
用两个 git 补丁（`patches/0001`、`patches/0002`）补齐了履约推进、结算、纠纷、评价、后台统计。
我把两个补丁依次 `patch -p1` 到 part-A 的 `backend/` 上，**零冲突**，`manage.py test errand` 从 78 变成
**87 个用例全过**，并且用 curl 跑通了整条链：

```
student01 发 ¥20 单 → runner02 投标 → student01 选人 → purchasing → delivering
→ student01 确认收货（{"to_status":"completed"}）→ runner02 入账 1800 分、平台佣金 200 分 → 评价 201
```

（实测任务 504、508：`escrow_freeze -2000` → `escrow_release_in 1800`，余额链对得上。）

### 9.1 F 要封装的 10 个接口（全部已可用）

| 编号 | 请求 | 关键约束 / 响应 |
| --- | --- | --- |
| F13 `advanceStatus` | `POST /tasks/:id/status/`，`{to_status, note?}` | `to_status ∈ purchasing/delivering/completed`；只有详情里 `next_statuses` 列出的目标才允许，否则 409 `INVALID_STATE`；返回 `TaskDetail`；转 completed 时同步结算 |
| F15 `submitBid` | `POST /tasks/:id/bids/`，`{eta_minutes, quoted_fee_cents, message?}` | 返回投标行；重复投标 409 `DUPLICATE`（同一个人对同一张单只能投一次） |
| F16 `listBids` | `GET /tasks/:id/bids/` | 返回 `Bid[]` |
| F17 `acceptBid` | `POST /bids/:bid_id/accept/` | 返回 `TaskDetail`（状态转 matched）；并发被抢走是 409 `INVALID_STATE` |
| F19 `review` | `POST /tasks/:id/review/`，`{rating, tags?, comment?}` | `rating` 1–5；`tags` ≤3 个、每个 ≤120 字；`comment` ≤255；重复评价 409 `DUPLICATE` |
| F21 `openDispute` | `POST /tasks/:id/disputes/`，`{reason, description}` | `reason ∈ not_delivered/wrong_item/damaged/late/other`；`description` 10–1000 字；已有一张待处理申诉时再提是 409 `DUPLICATE`；返回 `Dispute` |
| F24 `walletTx` | `GET /wallet/transactions/?page=&kind=` | 返回 `{count,page,page_size,results}`；单行 `{id,task_id,kind,amount_cents,balance_after_cents,created_at}`；**每页固定 20，page 非正整数报 VALIDATION_ERROR（不是 404）** |
| F25 `topup` | `POST /wallet/topup/`，`{amount_cents}` | 单笔 100–500000 分；当日累计上限 500000 分；超限 422 `RULE_VIOLATION`；返回 `WalletSummary` |
| F28 `adminStats` | `GET /admin/stats/?days=` | `days` 1–366 默认 30；返回 `{kpi_date,total_tasks,completion_rate,late_rate,gmv_cents,commission_cents,daily[],categories[],runner_rank[],disputes[]}`，`completion_rate` 是百分数（如 `1.82` 表示 1.82%） |
| F33 `resolveDispute` | `POST /admin/disputes/:id/resolve/`，`{action, note}` | `action ∈ refund/release/reject`；返回 `Dispute` + `funds`（退款/放款金额）；仅管理员 |

### 9.2 F 需要自己补的东西

- `types.ts` 里**还没有** `Dispute`、`Review`、`AdminStats`、`WalletTxPage` 这几个类型（`WalletTx`、
  `TimelineEntry`、`Bid`、`TaskDetail` 已经有了，直接用）。
- `api.ts` 末尾的 `// ===== F 区段 =====` 注释里已写好每个函数的签名与路径，照抄即可。
- 7 个组件 + 4 个页面已经是空文件（`export {}`），清单齐了；`App.tsx` 里这 4 条路由还挂着
  `Placeholder`，F 完成后把 `<Placeholder />` 换成真页面即可，**不用改路由表**。
- 详情页顶部要用的 `next_statuses` 是服务端算的，别在前端复刻状态机。

### 9.3 仍然是坑的两件事（与 F 有关）

1. **管理员拿不到管理动作**：`backend/errand/serializers/task.py:142` 的 `Viewer(viewer.pk)`
   没传 `is_admin`，管理员在详情页看到的 `next_statuses` 恒为空。F 的申诉裁决按钮若要按
   `next_statuses` 显示，会点不出来 —— 这是 C 的代码，修法一行：
   `Viewer(viewer.pk, is_admin=viewer.role == 'admin')`。
2. **分页语义不一致**：F08/F12 超末页返回空数组，F24 返回末页。前端统一「翻页/改筛选就回第 1 页」
   即可规避，别依赖「超页自动回退」。
