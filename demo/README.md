# demo/ — 独立演示前端（任务 F）

这是任务 F 交付的前端，从仓库根目录迁入本文件夹。它与 `frontend/`（任务 E，正式前端）是**两套独立实现**，代码互不引用。

## 与正式前端的区别

| 项 | `demo/`（本目录） | `frontend/`（正式） |
| --- | --- | --- |
| 数据来源 | `src/mock/mockApi.ts` 内置假数据（`USE_MOCK = true`） | 真实后端 `/api` |
| 路由 | 手写 hash 路由 | `react-router-dom` |
| 样式 | 手写 `index.css` | Tailwind |
| 依赖 | react / react-dom | 另含 router、tailwind、jsdom |
| 构建 base | `/campus-errand/`（GitHub Pages 子路径） | `/` |

## 启动（mock 模式，不需要后端）

```powershell
cd demo
npm install
npm run dev        # http://127.0.0.1:5173/campus-errand/
```

注意地址要带 `/campus-errand/` 前缀，因为 `vite.config.ts` 里 `base` 指向该子路径。

## 连接真实后端

1. 打开 `src/services/api.ts`，把 `const USE_MOCK = true` 改为 `false`；
2. 确保后端在 `127.0.0.1:8000` 运行（`vite.config.ts` 已把 `/api` 代理过去）；
3. 后端需先执行 `python manage.py migrate` 与 `python manage.py seed_demo`。

真实接口所需的 F13/F18/F19/F21/F28/F33 已由任务 E 在 `backend/` 中实现。

## 构建与预览

```powershell
npm run typecheck  # tsc --noEmit
npm run build      # 产物在 demo/dist/
npm run preview    # 本地预览构建结果
```

## 说明

- 本目录有自己的 `package.json` 与 `package-lock.json`，安装依赖请在本目录内执行，不要在仓库根目录执行。
- 仓库根目录的 README 描述的是正式后端与 `frontend/`，与本目录无关。
