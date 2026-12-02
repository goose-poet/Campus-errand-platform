# C 模块本地联调 · 2026-12-02

当前可用 F01–F04 注册与身份、F08 广场、F09 下单、F10 详情、F11 取消、F12 我的订单、F15–F17 投标与选人。数据库来自 A，演示数据来自 B，订单资金调用 D 的钱包服务。12 个接口已在本地用真实 HTTP 验证。

## 运行和复测

从仓库根目录创建 Python 3.11 或 3.12 虚拟环境并安装依赖。下面的 seed_demo 用于首次初始化的空演示库。

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
cd backend
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py seed_demo
../.venv/bin/python manage.py test
../.venv/bin/python manage.py runserver 127.0.0.1:8000
```

另开终端，从 frontend 运行 `npm ci`、`npm run dev`，打开终端显示的本地地址。登录后输入订单号，或直接打开 `/tasks/<订单号>`。为验证投标，用独立浏览器会话分别登录同一张开放且未截止订单的发布者、两名合资格跑腿员。每位跑腿员提交一次，发布者进入订单详情，选择一位并确认。成功后页面自动重读详情与投标列表。

## 已采用的口径

| 接口 | 行为 |
|---|---|
| F01 | 学生邮箱域名严格匹配 my.cityu.edu.hk、忽略大小写。新密码至少 8 位且通过 Django 常见密码检查；旧演示账户可直接登录。 |
| F08 | GET /api/tasks/，支持 category、urgency、status、q、sort 和分页。排序取 latest、reward、deadline、value。默认仅未截止的 open 单。 |
| F12 | GET /api/tasks/mine/，role 必填 requester 或 runner，按登录用户筛选。可传 status、page、page_size，按创建时间倒序。 |
| F09 | 文印每张 A4 黑白 20 分、彩色 80 分，A3 黑白 40 分、彩色 160 分。双面按每份向上取整，再乘份数。服务器生成一行文印明细，文印费用计入预算一次。普通单使用显式预算，缺省为 0。建单成功返回 wallet_balance_cents。 |
| F11 | 仅发布者可直接取消 open 单；成功返回订单详情和 refund_cents。其他人 403；重复取消或 matched 409。 |
| F15 | ETA 为 1–600 分钟。省略报价存空并按悬赏结算；手填金额为 1 分至悬赏。零报价 400，超额 422，自投 403，到达截止时刻即停止投标。 |
| F10 / F16 / F17 | 发布者见本单全部投标，跑腿员只见自己；空数组返回 200。按提交时间、ID 升序。发布者按投标 ID 确认，返回 TaskDetail，前端刷新详情及列表。 |

F08 和 F12 都支持逗号分隔的多状态，返回 count、page、page_size、results。默认每页 20 条，每页范围 1–50，超末页返回空数组，缺少或非法角色返回 400。

## 验收材料

[12 个接口验收主清单](任务C-12接口验收清单草案.md)逐项列出 HTTP 结果、数据库断言及并发实测。[阶段 1 联调单](任务C阶段1-投标与选人接口联调.md)保留请求与响应样例。

从仓库根目录运行以下命令可复测独立规则测试。该目录保留阶段开发时的规则和用例，现行 HTTP 契约以主清单和 Django 接口测试为准。

```sh
(cd verification/standalone && ../../.venv/bin/python -B -m unittest discover)
```

## 验证入口

- [广场和我的订单 HTTP 测试](../backend/errand/tests/test_task_lists_http.py)

- [账号与 Token 测试](../backend/errand/tests/test_account_http.py)
- [下单、文印、退款、回滚与并发测试](../backend/errand/tests/test_order_http.py)
- [投标、结算、角色可见性及并发选人测试](../backend/errand/tests/test_bid_http.py)
- [投标页面](../frontend/src/pages/TaskDetailPage.tsx)

当前联验范围到选人、取消及钱包服务。配送与确认收货的完整 HTTP 演示需接入履约模块后再录制。
