# F23–F25 钱包接口交接

本包在已有钱包服务上接入汇总、流水和模拟充值接口。接口使用 DRF Token，前端统一发送 `Authorization: Token <token>`，金额以整数分传输。

## 接口与前端约定


| 接口                               | 请求                        | 成功响应                                 |
| ---------------------------------- | --------------------------- | ---------------------------------------- |
| F23`GET /api/wallet/`              | 无业务参数                  | 200，钱包汇总                            |
| F24`GET /api/wallet/transactions/` | 可选`kind`、`page`          | 200，`{count, page, page_size, results}` |
| F25`POST /api/wallet/topup/`       | JSON`{"amount_cents": 100}` | 200，充值后的钱包汇总                    |

**钱包汇总**包含 `balance_cents`、`escrow_cents`、`income_cents`、`expense_cents`。读取汇总、读取流水和充值均以登录账户为准。

**流水每页 20 条**，按 `created_at`、`id` 倒序排列。`kind` 按原值精确匹配。页码默认 1，正整数页码超出范围时取末页，非法页码返回 400。空列表返回 `{"count":0,"page":1,"page_size":20,"results":[]}`。流水条目包含 `id`、`task_id`、`kind`、`amount_cents`、`balance_after_cents`、`created_at`。充值的 `task_id` 为 `null`，`created_at` 使用 ISO 8601 时间格式。

**模拟充值**沿用钱包服务的限额。单笔 100–500000 分，北京时间自然日累计不超过 500000 分。请使用 JSON 整数，数字字符串、小数和布尔值会被拒绝。


| HTTP | `code`             | 触发场景                                     |
| ---- | ------------------ | -------------------------------------------- |
| 400  | `VALIDATION_ERROR` | 页码非法、充值请求体非法、金额类型或区间错误 |
| 401  | `UNAUTHENTICATED`  | 缺少 Token 或 Token 无效                     |
| 422  | `RULE_VIOLATION`   | 超出充值日限额                               |

这些业务错误使用 `{code, message, fields?}`。充值返回汇总后，钱包页可更新余额，并重新获取流水第一页。

## 在 C 分支复测

C 分支已接入 D 的 F23–F25。视图和钱包服务共用 `errand.utils.BusinessError`，沿用 A 的模型、迁移、文件型 SQLite 和 DRF Token。钱包流水分页沿用 D 的约定，超过最大页返回最后一页。

从 `backend/` 运行：

```sh
../.venv/bin/python manage.py test errand.tests.test_wallet_api errand.tests.test_order_flow -v 2
```

第一组验证鉴权、用户间隔离、流水分页及充值边界。第二组通过真实 HTTP 充值、建单、冻结、投标、选人并核对流水。当 D 的 F13 状态路由可用时，同一命令会继续验证采购、配送、确认收货及结算。

## 合入主仓库(已验证)

1. 按包内路径放入 `errand/views/ops_views.py`、`errand/wallet_urls.py`、`errand/tests/test_wallet_api.py`。如果团队已开始编辑 `ops_views.py`，把钱包视图合入现有文件。确保此前的钱包服务和 `errand.exceptions.BusinessError` 已合入。若 C 最终把业务异常放在其他文件，视图和钱包服务需要使用同一个异常类。
2. 让 C 在当前由 `/api/` 挂载的 `errand/urls.py` 中引入钱包路由。把下面这行路径加到既有 `urlpatterns` 的兜底匹配之前。

   ```python
   from django.urls import include, path

   # Add to urlpatterns in errand/urls.py.
   path('', include('errand.wallet_urls')),
   ```

   如果项目在根 URL 配置直接挂载 API，则使用 `path('api/', include('errand.wallet_urls'))`。最终路径应与上表一致。
3. 和 A / C 核对 Token 鉴权配置、`AUTH_USER_MODEL`、`WalletTx` 字段和迁移。充值并发沿用钱包服务所需的 SQLite `IMMEDIATE` 事务配置。和 F 核对分页、流水字段、时间格式以及 422 的充值提示。
4. 在主仓库执行下面的回归测试。并发冻结用例需要配置文件型测试库。

   ```bash
   cd backend
   python manage.py test errand.tests.test_wallet_api errand.tests.test_wallet_ledger -v 2
   ```

## 本次验证

临时 Django 5.1.15 / DRF 3.15.2 项目共通过 40 个测试，其中 6 个为新增 API 测试。API 测试使用真实 DRF Token 和 SQLite，覆盖鉴权、用户隔离、流水筛选与分页、非法参数、成功充值和日限额。A / C 的真实模型、迁移和项目路由仍需合入后执行上述测试。
