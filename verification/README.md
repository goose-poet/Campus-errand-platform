# 任务 E 的验证证据

队友的包里 `verification/` 放的是「不依赖 Django 也能单跑的纯逻辑测试」。任务 E 是前端，
对应物是 `frontend/harness/` 下面那两个脚本 —— 它们能在**没有浏览器、没有打包器**的环境里
把真实 `<App />` 挂起来打真后端。这个目录只放证据快照。

## 怎么复现

```bash
# 1) 后端（part-A + D-2 补丁）
cd backend && python manage.py migrate && python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000

# 2) 前端
cd frontend && npm install
npm run verify        # = tsc -p tsconfig.build.json && node harness/css.cjs && node harness/run.cjs
```

## 最近一次结果（2026-12-03，合入 D-2 补丁后）

| 关卡 | 命令 | 结果 |
| --- | --- | --- |
| 类型 | `npm run typecheck` | 0 错 |
| 样式管线 | `node harness/css.cjs` | 8 / 8 |
| 功能 + 接口 | `node harness/run.cjs` | **75 / 75** |
| 后端基线 | `python manage.py test errand` | **87 过 0 失败** |

## 这个目录里有什么

- `settlement-chain.txt` —— 用 curl 手工跑的「发布 → 投标 → 选人 → 推进 → 确认收货结算 → 评价」
  全链路原始输出。E 自己不需要这些接口，但它是「后端已经齐了、F 可以开工」的证据。
