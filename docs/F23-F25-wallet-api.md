# F23–F25 钱包接口交接

本包在已有钱包服务上接入汇总、流水和模拟充值接口。接口使用 DRF Token，前端统一发送 `Authorization: Token <token>`，金额以整数分传输。

## 接口与前端约定

| 接口 | 请求 | 成功响应 |
| --- | --- | --- |
| F23 `GET /api/wallet/` | 无业务参数 | 200，钱包汇总 |
| F24 `GET /api/wallet/transactions/` | 可选 `kind`、`page` | 200，`{count, page, page_size, results}` |
| F25 `POST /api/wallet/topup/` | JSON `{"amount_cents": 100}` | 200，充值后的钱包汇总 |

**钱包汇总**包含 `balance_cents`、`escrow_cents`、`income_cents`、`expense_cents`。读取汇总、读取流水和充值均以登录账户为准。

**流水每页 20 条**，按 `created_at`、`id` 倒序排列。`kind` 按原值精确匹配。页码默认 1，正整数页码超出范围时取末页，非法页码返回 400。空列表返回 `{"count":0,"page":1,"page_size":20,"results":[]}`。流水条目包含 `id`、`task_id`、`kind`、`amount_cents`、`balance_after_cents`、`created_at`。充值的 `task_id` 为 `null`，`created_at` 使用 ISO 8601 时间格式。

**模拟充值**沿用钱包服务的限额。单笔 100–500000 分，北京时间自然日累计不超过 500000 分。请使用 JSON 整数，数字字符串、小数和布尔值会被拒绝。

| HTTP | `code` | 触发场景 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 页码非法、充值请求体非法、金额类型或区间错误 |
| 401 | `UNAUTHENTICATED` | 缺少 Token 或 Token 无效 |
| 422 | `RULE_VIOLATION` | 超出充值日限额 |

这些业务错误使用 `{code, message, fields?}`。充值返回汇总后，钱包页可更新余额，并重新获取流水第一页。

## 在 C 分支复测

C 分支已接入 D 的 F23–F25。视图和钱包服务共用 `errand.utils.BusinessError`，沿用 A 的模型、迁移、文件型 SQLite 和 DRF Token。钱包流水分页沿用 D 的约定，超过最大页返回最后一页。

从 `backend/` 运行：

```sh
../.venv/bin/python manage.py test errand.tests.test_wallet_api errand.tests.test_order_flow -v 2
```

第一组验证鉴权、用户间隔离、流水分页及充值边界。第二组通过真实 HTTP 充值、建单、冻结、投标、选人并核对流水。当 D 的 F13 状态路由可用时，同一命令会继续验证采购、配送、确认收货及结算。
