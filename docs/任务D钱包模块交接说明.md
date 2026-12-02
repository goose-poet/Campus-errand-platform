# 校园代办平台 任务 D 钱包模块交接说明

本包包含 S08–S12 钱包服务、业务异常定义和 D13 的钱包资金测试。接入时优先锁定 A 的数据库契约、B 的对账公式、C 的订单事务边界，以及 F 的接口返回结构。

## 合入前需要和队友确认的事项

以下事项均待主仓库或相应负责人确认。表中的「当前」表示本包的实现口径。

| 对齐对象 | 要确认的内容 | 确认方式 |
|---|---|---|
| **A · 模型、流水类型与 SQLite** | 核对 `User`、`Task`、`Bid`、`WalletTx` 字段和必填值。充值流水的 `task` 需要可空，`created_at` 需要写入时自动生成，`quoted_fee_cents` 需要支持缺省。代码用到 5 种流水，开发方案 §3.2 记有 6 种，需明确第 6 种的名称、符号、是否关联订单以及是否计入托管和 Q5b。平台账户的合法角色待确认，测试新建账户时暂用 `system`。 | 用 A 的真实迁移和数据库配置跑测。核对 A6 的 `kind`、非零金额、非负余额快照约束，以及 A13 的 WAL、`IMMEDIATE`、20 秒超时和文件型测试库。 |
| **A / B · 平台账户** | 约定由数据迁移或 B2 种子脚本创建唯一的 `username='platform'`，收佣金且不可登录。用迁移创建时，钱包测试会复用已有账户。 | 在新库按约定初始化，完成一张有佣金的订单，核对平台余额、佣金流水和账户权限。 |
| **B · 种子数据与对账** | 统一 B5、B8、B11 的 Q5b，采用「全部流水净额 − 充值总额 + 进行中订单应托管额」。原方案直接求和会受充值和未结算托管影响。Q5 建议覆盖全部账户，包括平台，B7 的种子余额由各账户流水净额重算。 | 种子数据导入后，逐账户、逐订单检查均为 0 行，Q5b 差额为 0。 |
| **C · C8 下单和 C9 取消** | C8 建单、明细、`freeze()` 和初始状态日志同事务，冻结金额统一用 `reward_cents + est_cost_cents`。确认文印单的服务端 `print_price_cents` 如何计入预算，当前建议一次计入 `est_cost_cents`。C9 调 `refund_escrow()`，取消、退款和状态日志同事务。方案 §4.1 只列 `open` 可取消，C9 表还列 `matched`，需统一。 | 对普通单、文印单和可取消状态分别联调。余额不足时没有残留订单、明细、流水或日志。 |
| **C · C11/C12 报价与错误处理** | 当前按已接受报价结算，无报价用悬赏，低于悬赏的差额在结算时退回。统一报价下限、是否允许 0 分及不高于悬赏的校验。确认全项目从同一模块导入 `BusinessError`，由视图或 DRF 异常处理器统一返回状态码和 JSON。 | 使用真实投标和选中服务验证空报价、低报价及约定的最小报价。检查余额不足为 422，非法状态为 409。 |
| **C / D · 确认、裁决与过期** | S04 先用带原状态的条件更新完成订单，再分账、更新完单数与信用、写日志，放在同一外层事务。D10 的 `reject` 当前约定资金不变，订单应恢复到哪个状态待定。D12 仅处理条件更新成功的 `open` 过期单，并在同一事务退款。 | 用真实入口测试重复确认、三种裁决和过期与选中的竞争。确认重复操作只有一次资金变动。 |
| **F · 钱包接口与前端展示** | F23/F25 返回四项钱包汇总。F24 仅查询当前用户流水，明确分页、`kind`、稳定排序和返回字段。确认前端金额以分传输、以元展示，以及退款、佣金、日限额的提示。 | 联调钱包页的余额、冻结额、累计收入、流水变化及 400/422 错误提示。 |

## 文件和交付状态

| 文件 | 归属和内容 |
|---|---|
| `backend/errand/services/wallet_service.py` | D2 冻结、D3 放款原语、D4 退款原语、D5 充值服务、D6 钱包汇总和对账函数 |
| `backend/errand/exceptions.py` | 统一异常及 HTTP 状态码映射，合入时和 C 核对异常的统一导入位置 |
| `backend/errand/tests/test_wallet_ledger.py` | 钱包服务单测、文件型 SQLite 并发回滚和 D13 对账测试 |

完整任务 D 待接入 D1/S04、F23–F25、评价、纠纷、后台统计、过期管理命令及真实入口的 D13 集成测试。现有测试通过 `place_order()` 和 `match()` 构造订单场景，真实入口验收需使用 C8、C9、C12 和 D 的履约服务。

## 服务调用契约

金额使用整数分。所有写操作均有 `transaction.atomic`，调用方负责把相关订单状态、明细和日志放进同一外层事务。

| 函数 | 返回 | 使用方式 |
|---|---|---|
| `freeze(user, task, amount_cents)` | 扣款后余额 | 订单创建后调用，余额不足抛 `INSUFFICIENT_BALANCE`，此前写入的订单由外层事务回滚 |
| `refund_escrow(task)` | 实际退款额 | 取消、过期和裁决退款用，剩余托管为 0 时抛 `INVALID_STATE` |
| `refund(user, task, amount_cents)` | 退款后余额 | 指定金额退款原语，金额不得超过剩余托管。当前完整资金流程使用全额退款接口 |
| `release(task)` | `runner_in`、`commission`、`refund_back` | 确认收货或裁决放款用。无接单者、已释放或托管已被退款时拒绝 |
| `topup(user, amount_cents)` | 最新钱包汇总 | 模拟充值，单笔 1–5000 元，按北京时间自然日累计不超过 5000 元 |
| `summary(user)` | `balance_cents`、`escrow_cents`、`income_cents`、`expense_cents` | 钱包页汇总，已结算支出等于冻结总额减退款额、再减剩余托管额 |
| `escrow_outstanding(task)` | 当前订单剩余托管额 | 只读，取订单关联流水净额的相反数 |

业务违规抛 `BusinessError`，HTTP 层用 `http_status` 和 `to_dict()` 输出 `{code, message, fields?}`。常见错误包括金额校验 400、状态冲突 409、余额不足与充值超限 422。平台账户缺失会抛 `RuntimeError` 并回滚分账事务。

### 分账和流水

订单当前实际跑腿费取已接受报价，缺省时取悬赏。平台佣金为实际跑腿费的 10%，按整数分向下取整。跑腿员到账为预算加实际跑腿费，再减佣金。订单托管剩余部分退回需求方。三方金额之和等于结算前托管额，任何 0 分分账项均跳过流水写入。

例如悬赏 1000 分、预算 2000 分、已接受报价 800 分，冻结 3000 分，结算结果是跑腿员 2720 分、平台 80 分、需求方退款 200 分。

| `kind` | 方向 | 账户 | 关联订单 |
|---|---|---|---|
| `topup` | 正 | 充值用户 | 空 |
| `escrow_freeze` | 负 | 需求方 | 有 |
| `escrow_release_in` | 正 | 跑腿员 | 有 |
| `commission` | 正 | 平台 | 有 |
| `refund` | 正 | 需求方 | 有 |

`_post()` 是模块内部记账入口，在同一事务中条件更新余额并写入带 `balance_after_cents` 的流水。应用层调用公开服务。若外层事务回滚并继续使用内存中的用户对象，先用 `refresh_from_db()` 读取实际余额。

## 对账和验证

建议在测试完成或业务写入暂停时运行这些检查，使多次数据库读取看到一致的数据。

| 检查 | 预期 | 规则 |
|---|---|---|
| `reconcile_mismatches()` | 空列表 | 每个用户的余额等于该用户全部流水净额 |
| `escrow_mismatches()` | 空列表 | `open/matched/purchasing/delivering/disputed` 应托管悬赏加预算，终态应为 0 |
| `ledger_conservation_gap()` | 0 | 全部流水减充值，再加订单表独立计算的应托管额 |

B 可将下面的 Q5b 接入报表和完整性检查。逐单检查仍需单独运行，避免正负差额相互抵消。

```sql
SELECT
    (SELECT COALESCE(SUM(amount_cents), 0) FROM errand_wallettx)
    - (SELECT COALESCE(SUM(amount_cents), 0)
       FROM errand_wallettx WHERE kind = 'topup')
    + (SELECT COALESCE(SUM(reward_cents + COALESCE(est_cost_cents, 0)), 0)
       FROM errand_task
       WHERE status IN ('open', 'matched', 'purchasing', 'delivering', 'disputed'))
    AS gap_cents;
```

在主仓库按路径合入三个文件后执行以下命令。并发验收要求设置文件型 `DATABASES['default']['TEST']['NAME']`，例如 `BASE_DIR / 'test_concurrency.sqlite3'`。如果 SQLite 使用内存测试库，并发用例会被跳过。

```bash
cd backend
python manage.py test errand.tests.test_wallet_ledger -v 2
```

已在 Django 5.1.15、临时模型和文件型 SQLite 上通过 **34 个用例**。并发场景验证 10 次尝试中只有 1 张成功订单和 1 条冻结流水，其余 9 次因余额不足回滚。新增用例验证零额分账跳过流水，以及平台账户查询失败会回滚跑腿员入账和外层订单状态。主仓库的模型、迁移、路由与真实订单入口仍待联调。
