# 校园代办平台 Campus Errand Platform — 开发方案

# 1. Project Overview

### 1.1 问题陈述

校园代办需求短距离、时间敏感、碎片化，现有渠道承接不了：

| 场景 | 痛点 |
|---|---|
| 餐饮代购 | 食堂高峰排队 20–40 分钟，课间来不及往返 |
| 药品代买 | 校医院/药房限时开放，宿舍生病学生无法外出 |
| 文印与文件配送 | 图书馆打印机排队、有额度限制，跨楼宇递交耗时易丢 |

微信群撮合**无资金托管、无信用记录、无纠纷仲裁**，付款与交付顺序全凭信任；外卖平台不接校内任意点对点；二手平台只做商品转让。一句话：**缺少一个有托管、有信用、有仲裁的轻量代办撮合系统。**

### 1.2 应用目标

| 目标 | 指标 |
|---|---|
| 撮合 | 发布到首次投标中位时长 < 5 分钟 |
| 可追踪 | 每单 100% 有状态流水（`tasklog`），可回放 |
| 资金安全 | 悬赏+垫付一律托管；取消退款；资金守恒差额为 0 |
| 质量 | 评价 + 信用分，信用分 < 60 禁止投标 |
| 数据能力 | 8 条核心查询 + 12 条报表，全部可 `EXPLAIN QUERY PLAN` 验证 |

### 1.3 目标用户

| 用户 | 诉求 |
|---|---|
| 需求方学生 | 花几元买"别人帮我跑一趟"，钱不能白付 |
| 跑腿员学生 | 顺路接单，报酬透明，干完即到账 |
| 运营（Admin，1–2 人） | 审纠纷、看单量与资金 |

### 1.4 范围

**做**：登录/注册、广场、发布（含文印计价）、详情、投标、选中、状态流转、确认收货、钱包托管与退款、评价、纠纷申诉与裁决、运营统计、种子数据与基准脚本。

规模：**20 接口 / 8 表 / 15 索引 / 2 SQL 视图 / 7 页 / 21 组件 / 20 条 SQL**。

---

## 2. Technical Design

### 2.1 软件架构

前后端分离 + 后端分层。**接口视图（Controller）**只做参数解析与序列化，业务在 Service，只读聚合在 Selector：

| 层 | 文件 | 职责 |
|---|---|---|
| 路由 | `errand/urls.py` | 20 条 URL 映射 |
| 接口视图（Controller） | `errand/views/*.py` | 参数校验、调 Service、序列化（4 个文件） |
| Service | `errand/services/*.py` | 业务规则 + 事务边界 |
| Selector | `errand/selectors/*.py` | Q1–Q8 只读聚合 |
| 模型 | `errand/models.py` | 8 张表、CHECK、索引 |
| 前端 | `frontend/src/` | 7 页、21 组件、`api.ts` 20 封装 |

> **术语区分**：本表的「接口视图」是 Django view（相当于 MVC 的 **Controller**），即处理 HTTP 请求、返回 JSON 的 Python 函数；**不是**前端页面，也**不是** §3.6 里的数据库 SQL VIEW。用户「看得见的视图」在 `frontend/src/pages/*.tsx`。`urls.py` 负责把 URL 指到这些函数，业务逻辑一律下沉到 Service。
>
> ```text
> urls.py        →  views/*.py        →  services/*.py     →  models.py / selectors/*.py
> （匹配路径）      （取参、鉴权、序列化）   （业务规则、事务）      （SQL 与聚合）
> ```

### 2.2 系统图

```mermaid
flowchart TB
    subgraph FE["Frontend · React SPA :5173"]
        A1["7 个页面<br/>登录 / 广场 / 下单 / 详情 / 我的 / 钱包 / 后台"]
        A2["api.ts 20 封装<br/>Token 注入 · 错误信封"]
        A3["AuthContext + useApi"]
    end

    subgraph BE["Backend · Django REST :8000"]
        B1["urls.py 20 路由"]
        B2["views/ 4 文件<br/>auth · task · bid · ops"]
        B3["services/<br/>order · bid · wallet · review · dispute · rules"]
        B4["selectors/<br/>task.py · metrics.py"]
        B5["models.py 8 表"]
    end

    subgraph DB["SQLite · db.sqlite3 · WAL"]
        C1[("8 张表")]
        C2["2 个数据库视图<br/>v_task_board · v_daily_metrics"]
        C3["生成列 line_total_cents<br/>2 个部分索引"]
    end

    A1 --> A2 --> A3
    A2 -->|HTTP JSON| B1 --> B2 --> B3
    B2 --> B4 --> C2
    B3 -->|atomic + CAS| B5 --> C1
    C1 --- C3
```

### 2.3 技术栈

| 层 | 选型 | 理由 |
|---|---|---|
| 后端 | Python 3.11 + Django 5.1 + DRF 3.15 | 课程栈；5.1 支持 SQLite `transaction_mode='IMMEDIATE'` |
| 数据库 | SQLite 3.45（WAL） | 零安装、单文件随仓库交付；支持 CHECK/FK/部分索引/生成列/窗口函数 |
| 认证 | DRF Token | 免 Cookie/CSRF，便于脚本压测 |
| 前端 | React 18 + TS 5 + Vite 5 + Tailwind 3 + react-router-dom 6 (UI库建议用 Element React‌) | 纯 JSON 交互 |
| 图表 | Recharts | 仪表盘折线 + 饼图 |
| 测试 | Django TestCase + APIClient + threading | 单元 / 接口 / 并发 |
| 数据 | Faker（种子 42） | 可复现 500 单演示数据 |

### 2.4 一次下单的数据流（录屏讲解主线）

```mermaid
sequenceDiagram
    participant FE as 前端 下单页
    participant V as view task_create
    participant S as S01 create_task
    participant DB as SQLite

    FE->>V: POST /api/tasks {reward_cents, items[], print_*}
    V->>V: Token 鉴权 + 字段校验 + S19 算价
    V->>S: create_task(requester, payload)
    S->>DB: UPDATE user SET balance=balance-? WHERE balance>=?  (CAS 冻结)
    alt 余额不足
        DB-->>S: affected = 0
        S-->>V: INSUFFICIENT_BALANCE
        V-->>FE: 422 {code, message}
    else 冻结成功
        S->>DB: INSERT task / taskitem / wallettx(-escrow) / tasklog(open)
        DB-->>S: commit
        S-->>V: task + 新余额
        V-->>FE: 201 {id, status, wallet_balance_cents}
        FE->>FE: 刷新余额 → 跳详情
    end
```

### 2.5 SQLite 运行与并发策略

| 项 | 配置 | 作用 |
|---|---|---|
| 日志 | `PRAGMA journal_mode=WAL` | 读写不互斥 |
| 同步 | `PRAGMA synchronous=NORMAL` | 演示环境性能优先 |
| 外键 | `PRAGMA foreign_keys=ON` | Django 默认开启；原生脚本自带 |
| 超时 | `OPTIONS.timeout=20` | 写锁排队而非立即报错 |
| 事务 | `transaction_mode='IMMEDIATE'` | 事务开始即取写锁，避免升级死锁 |
| 并发正确性 | **CAS 条件更新 + 部分唯一索引** | SQLite 无行锁，`select_for_update` 被忽略 |

### 2.6 代码目录

```
campus_errand_platform/
├── backend/
│   ├── manage.py · requirements.txt · db.sqlite3(忽略)
│   ├── campus_errand/settings.py · urls.py · wsgi.py
│   ├── errand/
│   │   ├── models.py            # 8 表
│   │   ├── urls.py              # 20 路由
│   │   ├── views/               # auth · task · bid · ops
│   │   ├── serializers/         # user · task · bid · ops
│   │   ├── services/            # order · bid · wallet · review · dispute · rules
│   │   ├── selectors/           # task.py(Q1–Q3,Q6) · metrics.py(Q4,Q5,Q7,Q8)
│   │   ├── permissions.py · utils.py
│   │   ├── migrations/          # 0001_initial · 0002_views_indexes
│   │   ├── management/commands/close_expired_tasks.py
│   │   └── tests/               # order_flow · bid_concurrency · wallet_ledger
│   └── scripts/
│       ├── schema.sql
│       ├── generate_seed_data.py
│       ├── benchmark_queries.py
│       ├── report_queries.sql
│       └── check_integrity.py
├── frontend/src/
│   ├── types.ts · services/api.ts
│   ├── contexts/AuthContext.tsx · hooks/useApi.ts
│   ├── utils/format.ts
│   ├── components/              # 21 个：layout 3 / common 8 / task 7 / admin 3
│   └── pages/                   # 7 个
└── docs/
    ├── 开发方案.md · 函数设计.md
    ├── ER图.png · 数据字典.md
    ├── 测试报告.md · 演示脚本.md
```

---

## 3. Database Design

### 3.1 ER 图

```mermaid
erDiagram
    USER ||--o{ TASK : "发布/承接"
    USER ||--o{ BID : "投标"
    USER ||--o{ WALLETTX : "资金流水"
    USER ||--o{ REVIEW : "被评价"
    TASK ||--o{ TASKITEM : "明细"
    TASK ||--o{ BID : "收到投标"
    TASK ||--o{ TASKLOG : "状态事件"
    TASK ||--o{ WALLETTX : "托管资金"
    TASK ||--o| REVIEW : "一条评价"
    TASK ||--o| DISPUTE : "可能纠纷"

    USER {
        integer id PK
        text username UK
        text role
        text runner_status
        integer balance_cents
        integer rating_sum
        integer rating_count
        integer credit_score
        integer completed_orders
    }
    TASK {
        integer id PK
        integer requester_id FK
        integer runner_id FK
        text category
        text status
        integer reward_cents
        integer est_cost_cents
        text deadline
        integer print_pages
        integer print_price_cents
    }
    BID {
        integer id PK
        integer task_id FK
        integer runner_id FK
        text status
        integer eta_minutes
    }
    TASKITEM {
        integer id PK
        integer task_id FK
        integer quantity
        integer unit_price_cents
        integer line_total_cents
    }
    TASKLOG {
        integer id PK
        integer task_id FK
        text from_status
        text to_status
    }
    WALLETTX {
        integer id PK
        integer user_id FK
        text kind
        integer amount_cents
        integer balance_after_cents
    }
    REVIEW {
        integer id PK
        integer task_id FK
        integer rating
    }
    DISPUTE {
        integer id PK
        integer task_id FK
        text status
        text reason
    }
```

### 3.2 表清单（8 张）

| # | 表 | 作用 | 关键字段 | 约束 |
|---|---|---|---|---|
| 1 | `errand_user` | 成员 + 跑腿认证 + 钱包 | `role`、`runner_status`、`credit_score`、`balance_cents`、`rating_sum`、`rating_count`、`completed_orders` | `username`/`email`/`phone` 唯一；`balance ≥ 0` |
| 2 | `errand_task` | 订单主表（含文印 6 列） | `category`、`status`、`reward_cents`、`est_cost_cents`、`deadline`、`print_pages`、`print_copies`、`print_color`、`print_duplex`、`print_paper`、`print_price_cents` | FK→user×2；`runner_id` 与 `accepted_at` 同空同非 |
| 3 | `errand_taskitem` | 明细行 | `quantity`、`unit_price_cents`、`line_total_cents`（生成列） | FK→task CASCADE |
| 4 | `errand_bid` | 投标 | `eta_minutes`、`quoted_fee_cents`、`status` | `UNIQUE(task_id, runner_id)`；部分唯一 `uq_bid_accepted` |
| 5 | `errand_tasklog` | 状态流水 | `from_status`、`to_status`、`note` | FK→task |
| 6 | `errand_wallettx` | 资金流水（有符号） | `kind`（6 类）、`amount_cents`、`balance_after_cents` | `amount ≠ 0`；`balance_after ≥ 0` |
| 7 | `errand_review` | 评价 | `rating`（1–5）、`tags`、`comment` | `task_id` UNIQUE |
| 8 | `errand_dispute` | 纠纷与裁决 | `reason`、`description`、`status`、`resolution_note` | 部分唯一 `uq_dispute_open` |

### 3.3 Schema 要点

- **金额**：全库 `INTEGER` 存分（`*_cents`）。SQLite 的 NUMERIC 亲和性会把 `12.30` 变浮点，多次加减后对账必出差。
- **时间**：`TEXT`，格式 `YYYY-MM-DD HH:MM:SS.ffffff`（UTC），与 Django SQLite 适配器一致，字符串比较与 `julianday()` 都可用。
- **文印**：6 列并入 `task` 并允许 NULL，用 `CHECK` 保证只在 `category='print'` 时有值——省掉一张 1:1 表，代价是主表多 6 个可空列。
- **枚举**：`TEXT + CHECK (x IN (...))`，SQLite 无原生 ENUM。

```sql
CREATE TABLE errand_task (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  requester_id      INTEGER NOT NULL REFERENCES errand_user(id) ON DELETE RESTRICT,
  runner_id         INTEGER          REFERENCES errand_user(id) ON DELETE SET NULL,
  title             TEXT    NOT NULL CHECK (length(trim(title)) BETWEEN 2 AND 120),
  category          TEXT    NOT NULL
                    CHECK (category IN ('food','medicine','print','document','other')),
  pickup_location   TEXT    NOT NULL,
  dropoff_location  TEXT    NOT NULL,
  contact_phone     TEXT,
  reward_cents      INTEGER NOT NULL CHECK (reward_cents BETWEEN 100 AND 50000),
  est_cost_cents    INTEGER NOT NULL DEFAULT 0 CHECK (est_cost_cents BETWEEN 0 AND 200000),
  deadline          TEXT    NOT NULL,
  urgency           TEXT    NOT NULL DEFAULT 'normal' CHECK (urgency IN ('normal','urgent')),
  status            TEXT    NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open','matched','purchasing','delivering',
                                      'completed','cancelled','expired','disputed')),
  -- 文印专属（仅 category='print' 时非空）
  print_pages       INTEGER CHECK (print_pages IS NULL OR print_pages BETWEEN 1 AND 1000),
  print_copies      INTEGER CHECK (print_copies IS NULL OR print_copies BETWEEN 1 AND 50),
  print_color       TEXT    CHECK (print_color IS NULL OR print_color IN ('bw','color')),
  print_duplex      INTEGER CHECK (print_duplex IS NULL OR print_duplex IN (0,1)),
  print_paper       TEXT    CHECK (print_paper IS NULL OR print_paper IN ('A4','A3')),
  print_price_cents INTEGER CHECK (print_price_cents IS NULL OR print_price_cents >= 0),
  version           INTEGER NOT NULL DEFAULT 0,
  created_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f','now')),
  accepted_at       TEXT, completed_at TEXT, cancelled_at TEXT,
  CHECK (runner_id IS NOT NULL OR accepted_at IS NULL),
  CHECK (category = 'print' OR print_pages IS NULL)
);
CREATE INDEX idx_task_feed      ON errand_task(status, created_at);
CREATE INDEX idx_task_open_board ON errand_task(category, deadline) WHERE status='open';
CREATE INDEX idx_task_runner    ON errand_task(runner_id, status);
CREATE INDEX idx_task_requester ON errand_task(requester_id, created_at);

CREATE TABLE errand_taskitem (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id          INTEGER NOT NULL REFERENCES errand_task(id) ON DELETE CASCADE,
  item_name        TEXT    NOT NULL,
  quantity         INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 99),
  unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
  note             TEXT,
  line_total_cents INTEGER GENERATED ALWAYS AS (quantity * unit_price_cents) STORED
);

-- 一单最多一个接单者（并发选人的数据库级防线）
CREATE UNIQUE INDEX uq_bid_accepted ON errand_bid(task_id) WHERE status='accepted';
-- 一单最多一条处理中的纠纷
CREATE UNIQUE INDEX uq_dispute_open ON errand_dispute(task_id) WHERE status IN ('open','reviewing');
```

### 3.4 规范化

**8 张表均为 3NF**：单一代理主键；非主属性完全依赖主键；枚举与金额原子；`taskitem` 不冗余订单信息。

**有意的反规范化**（各配一致性手段）：

| 冗余列 | 可推导自 | 理由 | 保证 |
|---|---|---|---|
| `user.rating_sum` + `rating_count` | `review.rating` | 详情页/排行高频读 | 评价事务内累加；R10 复核 |
| `user.completed_orders` | `task` 完成计数 | 排行与信用门槛 | 确认收货事务 +1 |
| `wallettx.balance_after_cents` | 历史流水 | 可审计、免全表求和 | 事务写快照；Q5 对账 |
| `task.status` 与 `tasklog` 并存 | 最后一条日志 | 列表页免子查询 | 同事务写；Q6 校验 |
| `task.print_price_cents` | 由 `print_*` 重算 | 计价快照，防止改价回溯 | R11 核对 |

`line_total_cents` 用**生成列**，由 DBMS 计算，杜绝应用层三处各算一遍。

### 3.5 索引策略（15 个，含 2 个部分索引）

| 索引 | 表 | 类型 | 服务的查询 |
|---|---|---|---|
| `username` / `email` / `phone` | user | 唯一（3 个） | 登录、注册查重 |
| `idx_task_open_board` | task | **部分** `WHERE status='open'` | Q1 广场、Q2 推荐 |
| `idx_task_feed` | task | 复合 `(status, created_at)` | Q1 默认流、Q4 按日统计 |
| `idx_task_runner` | task | 复合 `(runner_id, status)` | Q3 我接的 |
| `idx_task_requester` | task | 复合 `(requester_id, created_at)` | Q3 我发布的 |
| `idx_bid_task_status` | bid | 复合 `(task_id, status)` | 详情页投标列表 |
| `idx_bid_runner` | bid | 复合 `(runner_id, created_at)` | Q2 反连接 |
| `uq_bid_accepted` | bid | **部分唯一** | 并发选人兜底 |
| `idx_tx_user` | wallettx | 复合 `(user_id, created_at)` | Q5 对账、流水列表 |
| `idx_log_task` | tasklog | 复合 `(task_id, id)` | 时间线、Q6 一致性 |
| `idx_review_reviewee` | review | 复合 `(reviewee_id, created_at)` | 详情页均分 |
| `idx_dispute_status` | dispute | 复合 `(status, created_at)` | 后台纠纷队列 |
| `uq_dispute_open` | dispute | **部分唯一** | 防重复申诉 |

原则：只给真实出现在 `WHERE/ORDER BY` 的列建索引；能靠复合前缀覆盖的不建单列；只针对子集的高频查询用部分索引。

### 3.6 数据库视图（SQL VIEW，2 个）

| 数据库视图 | 内容 | 用途 |
|---|---|---|
| `v_task_board` | 订单 + 发布者名/信用 + `pending_bids` + `minutes_left` | 广场列表 |
| `v_daily_metrics` | 按日单量、完成数、取消数、完成率 | 仪表盘折线 |

```sql
CREATE VIEW v_task_board AS
SELECT t.id, t.title, t.category, t.status, t.reward_cents, t.est_cost_cents,
       t.deadline, t.urgency, t.created_at, t.requester_id,
       u.username AS requester_name, u.credit_score AS requester_credit,
       (SELECT COUNT(*) FROM errand_bid b
         WHERE b.task_id = t.id AND b.status='pending') AS pending_bids,
       CAST(ROUND((julianday(t.deadline) - julianday('now')) * 1440) AS INTEGER) AS minutes_left
FROM errand_task t JOIN errand_user u ON u.id = t.requester_id;

CREATE VIEW v_daily_metrics AS
SELECT date(created_at) AS d, COUNT(*) AS total,
       SUM(status='completed') AS completed,
       SUM(status='cancelled') AS cancelled,
       ROUND(100.0 * SUM(status='completed') / COUNT(*), 2) AS completion_rate
FROM errand_task GROUP BY date(created_at);
```

### 3.7 查询清单（8 条核心）

| 编号 | 用途 | SQL 要点 | 索引 |
|---|---|---|---|
| Q1 | 广场列表 | `status='open'` + 分类 + 剩余分钟 + 分页 | `idx_task_open_board` |
| Q2 | 跑腿员推荐流 | `NOT EXISTS` 排除已投标；`max(分钟,0.5)` 防除零 | `idx_task_feed` + `idx_bid_runner` |
| Q3 | 我的订单（发布/承接） | 条件聚合投标数，按 role 切换字段 | `idx_task_requester` / `idx_task_runner` |
| Q4 | 每日单量与完成率 | `date()` 分组 + `SUM(状态)` + `100.0*` | `v_daily_metrics` |
| Q5 | 钱包对账 + 守恒 | 逐账户余额对账，另核对充值和应托管额调整后的全局差额 | `idx_tx_user` |
| Q6 | 状态一致性 | 关联子查询取 `MAX(log.id)` 比对 `task.status` | `idx_log_task` |
| Q7 | 跑腿员排行 | CTE 聚合 + `RANK() OVER (ORDER BY income DESC)` | `idx_task_runner` |
| Q8 | 分类履约与逾期 | `julianday` 差值求分钟 + 逾期率 | 聚合 |

**报表 12 条**（`scripts/report_queries.sql`）：R01 每日单量/完成率 · R02 分类单量与客单价 · R03 小时热力 · R04 平均接单时长 · R05 佣金总额 · R06 托管存量 · R07 余额 Top10 · R08 退款率 · R09 跑腿员收入分位数 · R10 评分分布 · R11 文印页数分布 · R12 纠纷率。

### 3.8 样例查询

```sql
-- Q1 广场
SELECT t.id, t.title, t.category, t.reward_cents, t.deadline, t.urgency,
       u.username AS requester_name,
       CAST(ROUND((julianday(t.deadline) - julianday('now')) * 1440) AS INTEGER) AS minutes_left
FROM errand_task t JOIN errand_user u ON u.id = t.requester_id
WHERE t.status='open' AND t.category='food' AND t.deadline > datetime('now')
ORDER BY (t.urgency='urgent') DESC, t.created_at DESC
LIMIT 20 OFFSET 0;
-- 期望：SEARCH t USING INDEX idx_task_open_board (category=?)

-- Q5 钱包对账（期望 0 行）
SELECT u.id, u.balance_cents,
       IFNULL(SUM(w.amount_cents),0) AS ledger_net,
       u.balance_cents - IFNULL(SUM(w.amount_cents),0) AS diff
FROM errand_user u LEFT JOIN errand_wallettx w ON w.user_id = u.id
GROUP BY u.id, u.balance_cents
HAVING diff <> 0;

-- Q5b 守恒差额（期望 0 分）
SELECT (
    SELECT COALESCE(SUM(amount_cents), 0)
    FROM errand_wallettx
    WHERE kind <> 'topup'
) + (
    SELECT COALESCE(SUM(reward_cents + est_cost_cents), 0)
    FROM errand_task
    WHERE status IN ('open', 'matched', 'purchasing', 'delivering', 'disputed')
) AS diff_cents;

-- Q7 排行
WITH done AS (
  SELECT runner_id, COUNT(*) AS orders, SUM(reward_cents) AS income
  FROM errand_task WHERE status='completed' AND runner_id IS NOT NULL
  GROUP BY runner_id
)
SELECT u.username, d.orders, d.income,
       ROUND(1.0*u.rating_sum/NULLIF(u.rating_count,0),2) AS rating_avg,
       RANK() OVER (ORDER BY d.income DESC) AS rk
FROM done d JOIN errand_user u ON u.id = d.runner_id
ORDER BY rk LIMIT 10;
```

---

## 4. Backend Design

### 4.1 状态机

```text
open ──accept_bid──▶ matched ──purchasing──▶ purchasing ──delivering──▶ delivering ──confirm──▶ completed
 │                      │                                                     │
 └──cancel──▶ cancelled │                                                     └──dispute──▶ disputed
 └──过期──▶ expired      └──dispute──▶ disputed ──admin resolve──▶ cancelled / completed
```

| from | to | 谁触发 | 接口 |
|---|---|---|---|
| open | matched | 发布者选中 | F17 |
| open | cancelled | 发布者 | F11 |
| open | expired | 定时任务 | S17 |
| matched | purchasing | 接单者 | F13 |
| purchasing | delivering | 接单者 | F13 |
| delivering | completed | 发布者 | F13 |
| 非终态 | disputed | 双方 | F21 |
| disputed | cancelled / completed | Admin | F33 |

### 4.2 路由与函数清单（20 条）

> 编号沿用全量方案，**缺号即本版不做**，避免与既有文档冲突。

| # | 方法 | 路径 | 接口函数（view） | 参数（`?` 可选） | 返回 | 权限 |
|---|---|---|---|---|---|---|
| F01 | POST | `/api/auth/register/` | `register` | `username, email, password, phone?` | user + token | 公开 |
| F02 | POST | `/api/auth/login/` | `login` | `username, password` | user + token | 公开 |
| F03 | POST | `/api/auth/logout/` | `logout` | — | `{detail}` | 登录 |
| F04 | GET | `/api/auth/me/` | `me` | — | user | 登录 |
| F08 | GET | `/api/tasks/` | `task_list` | `category?, status?, q?, sort?, urgency?, page?, page_size?` | 分页 TaskSummary | 登录 |
| F09 | POST | `/api/tasks/` | `task_create` | `title, category, pickup_location, dropoff_location, reward_cents, deadline, description?, est_cost_cents?, contact_phone?, urgency?, items[]?, print_pages?, print_copies?, print_color?, print_duplex?, print_paper?` | TaskDetail + `wallet_balance_cents` | 登录 |
| F10 | GET | `/api/tasks/{id}/` | `task_detail` | 路径 id | TaskDetail（含 `next_statuses`、`my_bid`、`has_review`） | 登录 |
| F11 | POST | `/api/tasks/{id}/cancel/` | `task_cancel` | `reason` | TaskDetail + 退款额 | 发布者 |
| F12 | GET | `/api/tasks/mine/` | `task_mine` | `role`（requester/runner）, `status?, page?` | 分页 TaskSummary | 登录 |
| F13 | POST | `/api/tasks/{id}/status/` | `task_status` | `to_status`（purchasing/delivering/completed）, `note?` | TaskDetail | 接单者（completed 为发布者） |
| F15 | POST | `/api/tasks/{id}/bids/` | `bid_create` | `eta_minutes, quoted_fee_cents?, message?` | Bid | 跑腿员 |
| F16 | GET | `/api/tasks/{id}/bids/` | `bid_list` | 路径 id | Bid[] | 登录（跑腿员仅见自己） |
| F17 | POST | `/api/bids/{id}/accept/` | `bid_accept` | 路径 id | TaskDetail | 发布者 |
| F19 | POST | `/api/tasks/{id}/review/` | `review_create` | `rating, tags?, comment?` | Review | 发布者 |
| F21 | POST | `/api/tasks/{id}/disputes/` | `dispute_create` | `reason, description` | Dispute | 双方 |
| F23 | GET | `/api/wallet/` | `wallet_summary` | — | WalletSummary | 登录 |
| F24 | GET | `/api/wallet/transactions/` | `wallet_tx_list` | `kind?, page?` | 分页 WalletTx | 登录 |
| F25 | POST | `/api/wallet/topup/` | `wallet_topup` | `amount_cents` | WalletSummary | 登录 |
| F28 | GET | `/api/admin/stats/` | `admin_stats` | `days?` | AdminStats | Admin |
| F33 | POST | `/api/admin/disputes/{id}/resolve/` | `admin_dispute_resolve` | `action`（refund/release/reject）, `note` | Dispute + 资金 | Admin |

参数约束与错误码见[函数参数细则](./Campus_errand_platform_函数设计.md)。统一约定：金额 `*_cents` 整数、时间 ISO 8601、列表 `{count,page,page_size,results}`、错误 `{code,message,fields?}`。

### 4.3 Service 层（保留 18 个，编号不变）

| 编号 | 函数 | 参数 | 事务要点 |
|---|---|---|---|
| S01 | `create_task` | `requester, payload` | CAS 冻结 → 建单/明细 → 冻结流水 → 日志 |
| S02 | `cancel_task` | `actor, task_id, reason` | 状态 → `cancelled` + 全额退款 + 日志 |
| S03 | `advance_status` | `actor, task_id, to_status, note` | 校验迁移 → 更新 → 日志（`completed` 转 S04） |
| S04 | `confirm_receipt` | `requester, task_id` | 释放托管 + 佣金 + `completed_orders+1` + 信用分 |
| S05 | `submit_bid` | `runner, task_id, eta_minutes, quoted_fee_cents?, message?` | 资质/状态/时限校验 + 唯一键防重 |
| S06 | `accept_bid` | `requester, task_id, bid_id` | **CAS 更新订单** → 接受该投标 → 其余拒绝 → 日志 |
| S08 | `freeze` | `user, task, amount_cents` | `UPDATE ... WHERE balance>=?` 查影响行数 |
| S09 | `release` | `task` | 跑腿员净得 `est+reward−佣金`，平台得佣金 |
| S10 | `refund` | `user, task, amount_cents` | 入账 `kind='refund'` |
| S11 | `topup` | `user, amount_cents` | 日累计 ≤ 5,000 元 |
| S12 | `summary` | `user` | 余额 + 冻结额 + 累计收支 |
| S13 | `submit_review` | `reviewer, task_id, rating, tags?, comment?` | 插评价 → 累加 `rating_sum/count` → 评分 ≤2 扣信用 5 分（原 S14 内联） |
| S15 | `open_dispute` | `actor, task_id, reason, description` | 订单置 `disputed` + 日志 |
| S16 | `resolve_dispute` | `admin, dispute_id, action, note` | refund / release / reject 三路分流 |
| S17 | `close_expired_tasks` | `limit` | 批量过期 → `expired` + 退款（每批 100） |
| S18 | `assert_transition` | `from_status, to_status` | 纯函数，白名单 |
| S19 | `estimate_print_price` | `pages, copies, color_mode, duplex, paper_size` | 纯函数返回分 |
| S20 | `next_statuses` | `task, viewer` | 纯函数，下发前端按钮 |

### 4.4 并发实现（录屏重点）

```python
@transaction.atomic
def accept_bid(requester, task_id: int, bid_id: int):
    bid = Bid.objects.select_related('runner').get(pk=bid_id, task_id=task_id)
    if bid.status != 'pending':
        raise BusinessError('INVALID_STATE', '该投标已失效')
    affected = Task.objects.filter(
        pk=task_id, requester_id=requester.id, status='open'
    ).update(runner_id=bid.runner_id, status='matched',
             accepted_at=utc_now_text(), version=F('version') + 1)
    if affected == 0:
        raise BusinessError('INVALID_STATE', '该订单已被其他跑腿员接单')
    bid.status = 'accepted'; bid.save(update_fields=['status'])
    Bid.objects.filter(task_id=task_id, status='pending').exclude(pk=bid.pk) \
               .update(status='rejected')
    log_event(task_id, requester, 'open', 'matched')
```

三个原子事务：**T1 下单冻结**（S01）、**T2 选中接单**（S06）、**T3 确认收货分账**（S04）。辅助：`retry_on_locked` 对 `database is locked` 做 50/100/200/400ms 退避。

### 4.5 错误码（8 个）

| code | HTTP | 场景 |
|---|---|---|
| `VALIDATION_ERROR` | 400 | 类型/范围/必填 |
| `UNAUTHENTICATED` | 401 | Token 缺失或失效 |
| `FORBIDDEN` | 403 | 非当事人、非 Admin |
| `NOT_FOUND` | 404 | 订单/投标/纠纷不存在 |
| `INVALID_STATE` | 409 | 状态机不允许 |
| `DUPLICATE` | 409 | 重复投标/评价/申诉 |
| `INSUFFICIENT_BALANCE` | 422 | 余额 < 托管额 |
| `RULE_VIOLATION` | 422 | 未认证、信用分不足、超时、充值超限 |

---

## 5. Frontend Design

### 5.1 页面（7 个）

| # | 路由 | 页面 | 角色 | 主要 API |
|---|---|---|---|---|
| 1 | `/login` | 登录 / 注册 | 公开 | F01, F02 |
| 2 | `/` | 订单广场 | 全部 | F08, F10 |
| 3 | `/tasks/new` | 发布订单（含文印计价） | 需求方 | F09, F23 |
| 4 | `/tasks/:id` | 详情：投标列表、状态推进、评价、申诉 | 全部 | F10, F11, F13, F16, F17, F19, F21 |
| 5 | `/my` | 我的（我发布的 / 我接的，双 Tab） | 全部 | F12, F16 |
| 6 | `/wallet` | 钱包：余额、冻结额、流水、充值 | 全部 | F23, F24, F25 |
| 7 | `/admin` | 后台：KPI、折线、饼图、纠纷队列与裁决 | Admin | F28, F33 |

> 「跑腿工作台」并入 `/my` 的第二个 Tab，省掉 1 页 3 组件；「个人资料」整页删除。

### 5.2 接口封装（20 个）

| 函数 | 参数 | 返回 | 对应 |
|---|---|---|---|
| `register` | `{username,email,password,phone?}` | `AuthResult` | F01 |
| `login` | `{username,password}` | `AuthResult` | F02 |
| `logout` | — | `void` | F03 |
| `me` | — | `User` | F04 |
| `listTasks` | `TaskQuery` | `Page<TaskSummary>` | F08 |
| `createTask` | `CreateTaskPayload` | `TaskDetail & {wallet_balance_cents}` | F09 |
| `getTask` | `id` | `TaskDetail` | F10 |
| `cancelTask` | `id, reason` | `TaskDetail` | F11 |
| `myTasks` | `{role, status?, page?}` | `Page<TaskSummary>` | F12 |
| `advanceStatus` | `id, to_status, note?` | `TaskDetail` | F13 |
| `submitBid` | `taskId, {eta_minutes, quoted_fee_cents?, message?}` | `Bid` | F15 |
| `listBids` | `taskId` | `Bid[]` | F16 |
| `acceptBid` | `bidId` | `TaskDetail` | F17 |
| `submitReview` | `taskId, {rating, tags?, comment?}` | `Review` | F19 |
| `openDispute` | `taskId, {reason, description}` | `Dispute` | F21 |
| `getWallet` | — | `WalletSummary` | F23 |
| `listWalletTx` | `{kind?, page?}` | `Page<WalletTx>` | F24 |
| `topup` | `amount_cents` | `WalletSummary` | F25 |
| `adminStats` | `{days?}` | `AdminStats` | F28 |
| `adminResolveDispute` | `id, {action, note}` | `Dispute` | F33 |

### 5.3 组件（21 个）

| 组 | 组件 |
|---|---|
| layout（3） | AppLayout, Topbar, AuthGuard |
| common（8） | Button, Input, Modal, Badge, Toast, EmptyState, Pagination, StatCard |
| task（7） | TaskCard, TaskFilterBar, TaskForm（明细 + 文印计价内嵌）, StatusStepper, TaskTimeline, BidList, ReviewModal |
| admin（3） | DailyTrendChart, CategoryPie, DisputeTable |

### 5.4 关键类型

| 类型 | 字段要点 |
|---|---|
| `TaskSummary` | `id, title, category, status, reward_cents, deadline, urgency, pending_bids, minutes_left` |
| `TaskDetail` | `TaskSummary` + `items[], print_*, timeline[], my_bid, has_review, next_statuses, contact_phone` |
| `Bid` | `id, runner_id, runner_name, runner_rating, quoted_fee_cents, eta_minutes, status` |
| `WalletSummary` | `balance_cents, escrow_cents, income_cents, expense_cents` |
| `AdminStats` | `total_tasks, completion_rate, late_rate, gmv_cents, commission_cents, daily[], categories[]` |
| `Page<T>` | `count, page, page_size, results[]` |

### 5.5 状态与数据流

1. `AuthContext` 持 `user+token`（localStorage），`AuthGuard` 拦未登录；401 清 Token 跳登录。
2. `request<T>()` 统一注入 Token、解析 `{code,message,fields}`、抛 `ApiError`。
3. 金额全链路整数分：`toCents()` 输入、`formatMoney()` 展示。
4. 状态按钮只渲染后端 `next_statuses`，避免可点但 409。
5. 后台图表 60s 刷新，页面隐藏时暂停。

---

## 6. Evaluation and Results

### 6.1 指标（两周版）

| 维度 | 指标 | 方法 | 目标 |
|---|---|---|---|
| 查询效率 | 8 条查询耗时与访问路径 | `benchmark_queries.py` × 建/删索引各 5 次 | 均命中预期索引，P95 < 300ms |
| 并发正确性 | 成功/冲突数、是否超卖 | 20 线程并发 `accept_bid` | 1 成功 / 19 个 409 |
| 一致性 | 对账差异、资金守恒差额 | Q5 + Q5b | 均 0 |
| 可用性 | 3 任务完成率与耗时 | 5 名同学实测 | 完成率 ≥ 90%，单任务 < 90s |

### 6.2 查询效率（演示库实测）

2026-12-01 UTC 演示库包含 500 单、1,200 条投标、1,545 条日志和 1,500 条钱包流水。测量环境为 Python 3.10.6、Django 5.1.15、SQLite 3.37.2。脚本从实际 selector 捕获 SQL，将同一份数据库备份至两份内存副本，并分别运行 `ANALYZE`。基线组移除 11 个业务性能索引，保留主键、唯一约束与 SQLite 自动索引。Q1 和 Q3 的耗时均包含分页总数与当页查询。每组执行 5 次，P95 使用最近秩法估计。

| 查询 | 基线中位数（ms） | 有索引中位数（ms） | 有索引 P95（ms） | 有索引组的访问路径 |
|---|---:|---:|---:|---|
| Q1 广场 | 0.138 | 0.140 | 0.157 | `idx_task_open_board` 范围检索，投标计数使用 `idx_bid_task_status` |
| Q2 推荐流 | 0.130 | 0.123 | 0.139 | `idx_task_open_board` 筛选，反连接使用投标唯一索引 |
| Q3 我的订单 | 0.531 | 0.576 | 0.610 | 当页查询使用 `idx_task_requester`，总数查询扫描订单表 |
| Q4 每日指标 | 0.245 | 0.212 | 0.240 | `v_daily_metrics` 扫描覆盖索引 `idx_task_feed`，补齐无单日期 |
| Q5 对账 | 0.552 | 0.228 | 0.236 | `idx_tx_user` 按账户查流水 |
| Q6 状态一致性 | 9.968 | 0.183 | 0.200 | `idx_log_task` 覆盖查询每单最新日志，缺日志也计为异常 |
| Q7 排行 | 0.075 | 0.062 | 0.076 | `idx_task_runner` 筛选完成单，窗口函数排名 |
| Q8 分类履约 | 0.210 | 0.242 | 0.270 | `idx_task_feed` 按创建时间范围检索，按类别聚合 |

Q6 使用日志索引后，中位耗时由 9.968 ms 降至 0.183 ms。Q5 按账户索引读取流水的中位耗时为 0.228 ms。全部有索引查询的本轮 P95 在 0.139–0.610 ms，反映本机演示规模下的数据库执行耗时。两组完整访问路径由 `python -m scripts.benchmark_queries demo.sqlite3` 输出。

### 6.3 并发与一致性

| 场景 | 线程 | 实测 | 验证层级 |
|---|---:|---|---|
| 同一订单并发选中 | 20 | 1 个条件更新成功，19 个冲突，库中 1 条 `accepted` | 在文件型 SQLite 副本执行方案的 CAS 事务。F17 HTTP 状态码待任务 C 接入后测量 |
| 余额仅够 1 次的并发下单 | 10 | 1 次成功，9 次 `INSUFFICIENT_BALANCE`，成功订单只有一笔冻结，余额为 0 | D 的文件型测试库用建单与冻结事务复现，F09 HTTP 接口待任务 C 接入后测量 |
| 对账 Q5、守恒 Q5b、状态 Q6 | — | 账户差异 0 行，守恒差额 0 分，状态差异 0 行 | 正式迁移后的 500 单演示库，另通过 SQLite 完整性与外键检查 |

Q5b 以流水净额减外部充值、加当前应托管额计算差额，与任务 D 的钱包实现一致。用 D 的代码逐单核对当前托管，并核对 140 个完成单的分账、佣金和报价差额退款。D 的分账、时区与余额并发共 9 项测试通过。R01–R12 全部执行，R08 统计发生过入账退款的订单，包含完成结算时的报价差额退款。

种子脚本固定随机种子及 UTC 基准日。500 单中含 120 个文印单、40 个零投标订单、40 条纠纷。140 条评价对应全部 140 个完成单，符合每单一评约束。日志按八种订单状态和实际纠纷路径生成，共 1,545 条。

### 6.4 未做与后续

扩展性压测（2k→20k 单）、WebSocket 实时推送、真实支付、跑腿员认证流程，列入后续工作；本文只报已实现范围的数据。

### 6.5 可用性

5 名同学各做 3 件事：① 发布一单文印订单；② 以跑腿员身份投标；③ 管理员裁决一条纠纷。记完成率、耗时、卡点，并填 5 题量表（找到下单入口 / 看懂状态 / 明白托管金额 / 找到确认收货 / 后台图表易读）。

---

## 7. Deliverables

| 要求 | 文件 | 承接任务 |
|---|---|---|
| Database schema | `backend/scripts/schema.sql`（8 表 + 2 SQL 视图 + 15 索引） | A |
| Models & 迁移 | `errand/models.py`、`migrations/` | A |
| Backend logic | `views/*.py`、`urls.py`、`services/*.py`、`selectors/*.py`、`permissions.py`、`utils.py` | C · D |
| Frontend | `frontend/src/`（7 页 21 组件 api.ts types.ts） | E · F |
| 数据生成 | `scripts/generate_seed_data.py` | B |
| 测试与评估 | `errand/tests/`、`scripts/benchmark_queries.py`、`report_queries.sql`、`check_integrity.py` | B · C · D |
| 文档 | `docs/`（方案、函数细则、ER、数据字典、测试报告、演示脚本） | 全员 |
| 一键启动 | `README.md`：建库 → 种子 → 后端 → 前端 | 全员 |

---

## 8. Screencast（5–8 分钟）

| 时间 | 画面 | 讲解点 | 对应要求 |
|---|---|---|---|
| 0:00–0:30 | 首页 + 架构图 | 校园代办；托管 + 信用 + 仲裁 | Overview |
| 0:30–1:10 | 登录 → 广场筛选 | 卡片剩余分钟由 SQL 算出 | UI + query |
| 1:10–2:20 | 发布文印订单 | 计价器算价 → 提交 → 余额与托管变化 | 事务 T1 |
| 2:20–3:10 | 切跑腿员 → 投标 | `UNIQUE(task_id, runner_id)` 防重复 | UI + 约束 |
| 3:10–4:00 | 选中投标 | 其余自动拒绝；口述 CAS 防同时接单 | 并发 |
| 4:00–5:00 | 推进状态 → 确认收货 | 时间线、余额、佣金 | 数据流 |
| 5:00–6:00 | 终端：基准 + 对账 | `EXPLAIN QUERY PLAN`、Q5 返回 0 行 | query execution |
| 6:00–7:00 | 后台 + 纠纷裁决 | KPI/图表来自数据库视图与聚合；裁决触发退款 | backend ops |
| 7:00–7:30 | 收尾 | 范围与后续工作 | — |

**准备**：`python manage.py seed_demo` 重建数据；四个窗口登录 `student01`/`runner01`/`runner02`/`admin`；终端 `cd backend` 放大字号。

---

## 9. 两周排期与六项分工

### 9.1 六个任务选项（认领制，不预设人选）

- A、B 属数据库，C、D 属后端，E、F 属前端；一项一人，正好 2+2+2。
- 耦合只通过三样：**F 编号**、**表/索引名**、**页面/组件名**。
- 认领在 Issues 建 `task-A`…`task-F`；跨任务改文件先对齐承接人。

#### 任务 A｜数据库 1：模式与订单侧查询（8 表 / 15 索引 / 2 SQL 视图 / 4 个查询函数 · 9 人日）

| # | 具体内容（表 / 列 / 索引 / 函数） | 交付物 | 依赖 | 验收 |
|---|---|---|---|---|
| A1 | `errand_user`：`username/email/phone` 唯一，`role`、`runner_status` 四态、`credit_score 0–150`、`balance_cents ≥ 0`、`rating_sum/rating_count/completed_orders` | `scripts/schema.sql` | 契约冻结 | 建表零报错 |
| A2 | `errand_task`：8 状态 CHECK、`reward_cents 100–50000`、`est_cost_cents ≤ 200000`、文印 6 列 + `CHECK (category='print' OR print_pages IS NULL)`、`runner_id` 与 `accepted_at` 同空同非 | 同上 | A1 | 非法状态插入被拒 |
| A3 | `errand_taskitem`：`quantity 1–99`、`unit_price_cents ≥ 0`、生成列 `line_total_cents` | 同上 | A2 | 插入后生成列自动算对 |
| A4 | `errand_bid`：`UNIQUE(task_id, runner_id)`、`eta_minutes 1–600`、部分唯一索引 `uq_bid_accepted` | 同上 | A2 | 第二条 accepted 被拒 |
| A5 | `errand_tasklog`：`from_status/to_status`、`actor_id`、默认 UTC 时间 | 同上 | A2 | 时间线按 id 有序 |
| A6 | `errand_wallettx`：`kind` 6 类 CHECK、`amount_cents <> 0`、`balance_after_cents ≥ 0` | 同上 | A1 | 0 金额被拒 |
| A7 | `errand_review`：`task_id` UNIQUE、`rating 1–5`、`reviewer <> reviewee` | 同上 | A2 | 同单二次评价被拒 |
| A8 | `errand_dispute`：`reason` 5 类、`status 5` 态、部分唯一索引 `uq_dispute_open` | 同上 | A2 | 同单两条 open 被拒 |
| A9 | 15 个索引：`idx_task_feed`、`idx_task_open_board`（部分）、`idx_task_runner`、`idx_task_requester`、`idx_bid_task_status`、`idx_bid_runner`、`idx_tx_user`、`idx_log_task`、`idx_review_reviewee`、`idx_dispute_status` + 3 个唯一约束 | 同上 | A1–A8 | `PRAGMA index_list` 数量吻合 |
| A10 | 2 个数据库视图 `v_task_board`、`v_daily_metrics` | `schema.sql` | A2 | 与手写聚合结果一致 |
| A11 | `models.py` 8 个 Model：`User`、`Task`、`TaskItem`、`Bid`、`TaskLog`、`WalletTx`、`Review`、`Dispute` + `Meta.constraints` | `errand/models.py` | A1–A8 | `makemigrations` 无变更 |
| A12 | `0001_initial.py` + `0002_views_indexes.py`（`RunSQL` 建数据库视图与部分索引） | `migrations/` | A11 | `migrate` 后结构一致 |
| A13 | `settings.py`：SQLite `OPTIONS`（WAL / timeout 20 / `IMMEDIATE`）、DRF Token、CORS | `campus_errand/settings.py` | — | 并发脚本无 locked 报错 |
| A14 | `selectors/task.py`：`board_page`(Q1)、`recommend_for_runner`(Q2)、`my_tasks`(Q3)、`status_consistency`(Q6) | `selectors/task.py` | A11 | 返回结构与 §5.4 一致 |
| A15 | Q1/Q2/Q3 的 `EXPLAIN QUERY PLAN` 记录（命中索引、扫描行数） | `docs/数据字典.md` | A14 | 三条均 `SEARCH ... USING INDEX` |
| A16 | 评审 C 的 T1/T2、D 的 T3 是否正确使用 CAS 与流水 | 评审记录 | C/D 初版 | 每笔资金变动都有流水 |

#### 任务 B｜数据库 2：数据工程与评估数据（种子 / 12 报表 / 基准 / 5 个指标函数 · 8 人日）

| # | 具体内容（脚本 / 函数 / 报表） | 交付物 | 依赖 | 验收 |
|---|---|---|---|---|
| B1 | `generate_seed_data.py` 骨架：固定 `random.seed(42)`、清库顺序、幂等可重跑 | 脚本 | A11 | 跑两次数据一致 |
| B2 | 40 个用户：`admin`、`platform`、`student01`、`runner01–03`（approved）、`u01–u34` | 同上 | B1 | 账户数与附录一致 |
| B3 | 500 张订单：8 状态按 25/12/10/10/28/6/6/3 分布，含 120 单文印 | 同上 | B2 | 各状态计数符合预期 |
| B4 | 800 条明细 + 1200 条投标（每单 0–4 人，部分单无人投标） | 同上 | B3 | 单独核对 40 个零投标订单，R08 核对发生退款的订单 |
| B5 | 1545 条 `tasklog`（按状态链生成）+ 1500 条流水（`topup/escrow_freeze/escrow_release_in/commission/refund`） | 同上 | B3 | Q5b 差额为 0 |
| B6 | 140 条评价（每个完成单一条，1–5 星分布）+ 40 条纠纷（5 类原因、3 状态） | 同上 | B3 | 均分不等于 5.0 |
| B7 | 余额自洽：每个用户 `balance_cents` 由流水重算回写 | 同上 | B5 | Q5 返回 0 行 |
| B8 | `selectors/metrics.py`：`daily_metrics`(Q4)、`wallet_reconcile`(Q5)、`ledger_balance`(Q5b)、`runner_rank`(Q7)、`category_fulfilment`(Q8) | `selectors/metrics.py` | A11 | 仪表盘接口非空 |
| B9 | `report_queries.sql`：R01–R12 逐条 | `scripts/report_queries.sql` | B5 | 12 条均无语法错 |
| B10 | `benchmark_queries.py`：8 条查询 × 有/无索引 × 5 次，解析 `EXPLAIN QUERY PLAN`，输出 Markdown | `scripts/benchmark_queries.py` | B8 | 生成 §6.2 完整表 |
| B11 | `check_integrity.py`：Q5 + Q5b + Q6 + `integrity_check` + `foreign_key_check` | `scripts/check_integrity.py` | B8 | 五项全过输出 PASS |
| B12 | ER 图（`docs/ER图.mmd` + PNG）与数据字典（8 表逐字段） | `docs/` | A1–A8 | 与 DDL 零差异 |
| B13 | 回填 §6.2、§6.3 实测数值 | 本文 | B10/B11 | 表格无空格 |

#### 任务 C｜后端 1：账号、订单与投标（12 个接口 / 7 个 Service · 10 人日）

| # | 具体内容（函数 / 文件） | 交付物 | 依赖 | 验收 |
|---|---|---|---|---|
| C1 | `register` (F01)：校邮箱后缀校验、密码强度、`Token.objects.create` | `views/auth_views.py` | A11 | 重复邮箱 409 |
| C2 | `login` (F02)：`authenticate` + 签发 Token | 同上 | C1 | 错误密码 400 不泄露账号信息 |
| C3 | `logout` (F03)：删除当前 Token | 同上 | C2 | 旧 Token 立即 401 |
| C4 | `me` (F04)：返回 `id/username/role/runner_status/balance_cents/credit_score` | 同上 | C2 | 刷新页面仍登录 |
| C5 | `task_list` (F08)：解析 `category/status/q/sort/urgency/page` → 调 `board_page` | `views/task_views.py` | A14 | 与 Q1 结果一致 |
| C6 | `task_create` (F09)：`items[]` 校验、文印字段校验、调 `S19` 算价、调 `S01` | 同上 | C8 | 文印价由服务端算出 |
| C7 | `task_detail` (F10)：按查看者裁剪 `contact_phone`、拼 `my_bid`、算 `has_review`、调 `S20` 给 `next_statuses` | 同上 | A14 | 非当事人看不到电话；已评价单 `has_review=true` |
| C8 | `create_task` (S01)：CAS 冻结 → 建 task/items → 冻结流水 → `tasklog(open)` | `services/order_service.py` | A14 | 余额不足不产生任何行 |
| C9 | `cancel_task` (S02) + `task_cancel` (F11)：仅 `open` 可由发布者直接取消并全额退款；`matched` 返回 409 | 同上 + `views/task_views.py` | C8 | 取消后余额复原 |
| C10 | `task_mine` (F12)：按 `role` 切 `requester_id`/`runner_id`，分页 | `views/task_views.py` | A14 | 两 Tab 数据正确 |
| C11 | `submit_bid` (S05) + `bid_create` (F15)：资质/状态/时限校验，`quoted ≤ reward` | `services/bid_service.py` | C8 | 自己发单投标被拒 |
| C12 | `accept_bid` (S06) + `bid_accept` (F17)：**CAS 更新** + 其余置 `rejected` | 同上 | C8 | 并发出 1 成功 19 冲突 |
| C13 | `bid_list` (F16)：发布者见全部，跑腿员仅见自己 | `views/bid_views.py` | C11 | 越权看不到他人投标 |
| C14 | `assert_transition` (S18)、`estimate_print_price` (S19)、`next_statuses` (S20) | `services/rules.py` | — | 单测覆盖全部迁移与 4 档计价 |
| C15 | `permissions.py`：`IsApprovedRunner`、`IsRequester`、`IsRunner`、`IsAdmin` | `errand/permissions.py` | — | 权限矩阵逐格通过 |
| C16 | `utils.py`：`paginate`、`parse_datetime`、`escape_like`、`retry_on_locked`、`log_event` | `errand/utils.py` | — | 越界分页被收敛 |
| C17 | `urls.py` 20 条路由 + `serializers/user.py`、`task.py`、`bid.py` | `errand/urls.py`、`serializers/` | C1–C13 | 路由与 §4.2 一致 |
| C18 | `tests/test_order_flow.py`：下单→投标→选中→推进→收货 + 非法迁移 | `errand/tests/` | C8–C12 | 全绿 |
| C19 | `tests/test_bid_concurrency.py`：20 线程抢单，断言 1 成功 / 19 个 409 | 同上 | C12 | 连跑 3 次稳定 |

#### 任务 D｜后端 2：履约、资金、评价、纠纷与后台（8 个接口 / 11 个 Service · 9.5 人日）

| # | 具体内容（函数 / 文件） | 交付物 | 依赖 | 验收 |
|---|---|---|---|---|
| D1 | `advance_status` (S03) + `task_status` (F13)：三值校验、写日志、`completed` 转 S04 | `services/order_service.py`（含 `views/task_views.py`） | C8、D3 | 非法迁移 409 |
| D2 | `freeze` (S08)：CAS 扣款 + `balance_after_cents` 快照 | `services/wallet_service.py` | A6 | 余额不足无流水 |
| D3 | `confirm_receipt` (S04) + `release` (S09)：跑腿员净得 `est+reward−佣金`，平台得 10% | 同上 | D2 | 三方金额相加等于冻结额 |
| D4 | `refund` (S10)：取消与裁决共用 | 同上 | D2 | 退款额等于冻结额 |
| D5 | `topup` (S11) + `wallet_topup` (F25)：日累计 ≤ 5,000 元 | 同上 + `views/ops_views.py` | D2 | 超限 422 |
| D6 | `summary` (S12) + `wallet_summary` (F23)：余额/冻结/累计收支 | 同上 | D2 | 冻结额等于进行中订单之和 |
| D7 | `wallet_tx_list` (F24)：按 `kind` 过滤 + 分页 | `views/ops_views.py` | D6 | 流水条数与库一致 |
| D8 | `submit_review` (S13) + `review_create` (F19)：评分累加、评分 ≤2 扣信用 5 分 | `services/review_service.py` | D3 | 二次评价 409 |
| D9 | `open_dispute` (S15) + `dispute_create` (F21)：订单置 `disputed` | `services/dispute_service.py` | D1 | 同单两条 open 被拒 |
| D10 | `resolve_dispute` (S16) + `admin_dispute_resolve` (F33)：refund/release/reject 三路 | 同上 + `views/ops_views.py` | D9、D3 | 状态与资金同时正确 |
| D11 | `admin_stats` (F28)：调 `daily_metrics`/`category_fulfilment`/`runner_rank` | `views/ops_views.py` | B8 | 4 KPI + 折线 + 饼图有数据 |
| D12 | `close_expired_tasks` (S17) + 管理命令：批量 100，过期退款 | `management/commands/` | D4 | 跑一次过期单清零 |
| D13 | `tests/test_wallet_ledger.py`：三路径资金 + 对账 0 行 | `errand/tests/` | D2–D10 | 全绿 |

#### 任务 E｜前端 1：基建与交易主流程（3 页 / 14 组件 / 10 个封装 · 9 人日）

| # | 具体内容（页面 / 组件 / 函数） | 交付物 | 依赖 | 验收 |
|---|---|---|---|---|
| E1 | 脚手架：Vite + TS + Tailwind 配置、`App.tsx` 路由表 7 条（其中 `/tasks/:id`、`/my`、`/wallet`、`/admin` 先挂 `<Placeholder/>` 占位，由任务 F 替换为真实页面）、`AuthGuard` | `src/App.tsx` | — | 7 路由可达，未登录被拦 |
| E2 | `types.ts`：`TaskSummary`、`TaskDetail`、`Bid`、`WalletSummary`、`AdminStats`、`Page<T>`、`ApiError` | `src/types.ts` | 契约 | `tsc --noEmit` 零错 |
| E3 | `api.ts` 基建：`request<T>()`（Token、错误信封、401 登出）、`setToken` | `src/services/api.ts` | E2 | 401 自动回登录 |
| E4 | `api.ts` 10 个封装：`register/login/logout/me/listTasks/createTask/getTask/cancelTask/myTasks/getWallet` | 同上 | E3 | 签名与 §5.2 一致 |
| E5 | `AuthContext` + `useApi`：登录态持久化、`data/loading/error/reload` | `contexts/`、`hooks/` | E4 | 刷新保持登录 |
| E6 | layout 3 组件：`AppLayout`、`Topbar`（含余额与角色）、`AuthGuard` | `components/layout/` | E1 | 三角色菜单不同 |
| E7 | common 8 组件：`Button`、`Input`、`Modal`、`Badge`、`Toast`、`EmptyState`、`Pagination`、`StatCard` | `components/common/` | E1 | 全站不重复造轮子 |
| E8 | `/login` 页：登录/注册双 Tab、演示账号一键填、错误提示 | `pages/LoginPage.tsx` | E4 | 密码错误提示不泄露账号 |
| E9 | `/` 广场页：`TaskCard`、`TaskFilterBar`、分页、超时置灰、空态 | `pages/TaskBoardPage.tsx` | E4 | 筛选参数与后端一致 |
| E10 | `/tasks/new` 页：`TaskForm`（明细行 + 文印字段 + 实时计价）、托管预览 | `pages/TaskCreatePage.tsx` | E4 | 托管 = 悬赏 + 预算 |
| E11 | `utils/format.ts`：`formatMoney`、`toCents`、`statusMeta`、`formatLeft` | `src/utils/format.ts` | — | 金额无浮点误差 |

#### 任务 F｜前端 2：详情、我的、钱包与后台（4 页 / 7 组件 / 10 个封装 · 9.5 人日）

**边界：F 与 E 不重叠**

| 归属 | 内容 |
|---|---|
| E 建好，F **只复用不改** | `AppLayout`、`Topbar`、`AuthGuard`、8 个 common 组件、`types.ts`、`api.ts` 里的 `request<T>()` 与 E4 的 10 个封装 |
| F **新建 11 个文件** | 页面 `TaskDetailPage`、`MyPage`、`WalletPage`、`AdminPage`；组件 `StatusStepper`、`TaskTimeline`、`BidList`、`ReviewModal`、`DailyTrendChart`、`CategoryPie`、`DisputeTable` |
| F **追加 2 处** | `App.tsx`：把 E1 的 4 个 `<Placeholder/>` 换成真实页面；`api.ts`：在 `/* ===== F 区段 ===== */` 注释下追加 10 个封装（不碰 E 的区段，避免 merge 冲突） |

**开工前提与内部顺序**：等 E2（`types.ts`）、E4（10 个封装）、E5（`AuthContext`+`useApi`）、E6（layout）落地后接手；等待期间先用 mock JSON 把 4 个页面静态化。内部顺序固定为 **F-8 → F-1 → F-2/F-3 → F-4/F-5 → F-6/F-7 → F-9 → F-10 → F-11 → F-12**，前一项页面能打开再开下一项。

> 行号 `F-1…F-12` 是**子任务**编号，接口编号仍用 `F01/F09/F17` 这类两位写法，两者不混用。

| # | 子任务 | 具体内容（文件 / 组件 / 接口 / 状态字段） | 依赖 | 验收标准 | 人日 |
|---|---|---|---|---|---|
| F-1 | 详情页骨架与字段裁剪 | 新建 `pages/TaskDetailPage.tsx`：`useApi(() => getTask(id), [id])`；页面分 4 块——标题栏（`Badge` 显示 `status` + `formatLeft(minutes_left)`）、信息卡（地点/悬赏/预算/截止/描述；`print_*` 仅 `category='print'` 时显示）、投标区（F-4/F-5）、动作区（F-2/F-6/F-7）；`contact_phone` 为 `null` 时整行不渲染 | E5、E6、C7 | 三种角色打开同一单：需求方看到"确认收货"，跑腿员看到"已购买/配送"，第三方只看到信息；未接单者看不到手机号 | 1 |
| F-2 | 状态步进器 | `components/task/StatusStepper.tsx`：**只消费** `task.next_statuses`（由 `S20` 按查看者算好，前端不再自己判角色；数组为空时整块不渲染）；点击 → `advanceStatus(id, s, note?)` → 成功后 `reload()`；请求中禁用按钮防重复提交 | F-1、E4 | 数组外的状态点不出来；非当事人打开他人订单时按钮数为 0；点击后 `tasklog` 多一条 | 0.5 |
| F-3 | 时间线 | `components/task/TaskTimeline.tsx`：渲染 `task.timeline[]` 的 `from_status → to_status`、`created_at`、`note`；空数组显示"暂无记录" | F-1 | 条目数与 `tasklog` 查询结果一致，按时间升序 | 0.5 |
| F-4 | 投标列表与选中 | `components/task/BidList.tsx`：每行展示 `runner_name`、`runner_rating`、`eta_minutes`、`quoted_fee_cents`、`status` 徽章；仅发布者且订单 `open` 时出现"选他"按钮 → `ConfirmDialog` 二次确认（文案含"其余投标将被拒绝，托管资金保留至完成"）→ `acceptBid(bidId)` → `reload()` | F-1、C12 | 选中后其余行 1 次刷新内变"已拒绝"；重复点按不会发出第二个请求 | 1 |
| F-5 | 投标弹窗 | 详情页内嵌（复用 E 的 `Modal`）：`eta_minutes`（1–600）+ 报价（默认等于 `task.reward_cents`，可下调，用 `toCents`）+ 留言（≤255）→ `submitBid(taskId, …)`；自己发布的单不渲染入口 | F-1、C11 | 报价高于悬赏被前端拦下并提示；提交成功后列表出现自己 | 0.5 |
| F-6 | 评价 | `components/task/ReviewModal.tsx`：星级 1–5 + 最多 3 个标签 + 评论（≤255）→ `submitReview`；入口条件三选：`status='completed'`、`user.id === task.requester_id`、`task.has_review === false`；提交成功后按钮消失 | F-1、D8 | 已评价的单不再出现入口；并发/重复提交收到 409 `DUPLICATE` 时提示"已评价过"而非白屏 | 0.5 |
| F-7 | 申诉 | 详情页内联表单（不单独建组件）：原因下拉 5 类 + 描述（10–1000 字）+ 提交 → `openDispute(taskId, …)`；已有 `open/reviewing` 纠纷时按钮置灰并显示状态 | F-1、D9 | 提交后订单状态变 `disputed`，时间线新增一条 | 0.5 |
| F-8 | 10 个接口封装 | 在 `services/api.ts` 的 F 区段追加：`advanceStatus`、`submitBid`、`listBids`、`acceptBid`、`submitReview`、`openDispute`、`listWalletTx`、`topup`、`adminStats`、`adminResolveDispute` | E3 | 签名与 §5.2 逐字一致；`tsc --noEmit` 零错 | 0.5 |
| F-9 | `/my` 双 Tab | 新建 `pages/MyPage.tsx`：Tab1 `myTasks({role:'requester'})`、Tab2 `myTasks({role:'runner'})`；行内显示状态徽章、`formatLeft`、悬赏；点击进详情 | E4、C10 | 两 Tab 各 20 条分页正确；空 Tab 显示 `EmptyState` | 1 |
| F-10 | `/wallet` | 新建 `pages/WalletPage.tsx`：3 个 `StatCard`（可用余额 `balance_cents` / 冻结中 `escrow_cents` / 累计收入 `income_cents`）+ `kind` 筛选 + 流水表（`listWalletTx` 分页）+ 充值 `Modal`（1–5000 元，`toCents`，成功后刷新 `getWallet`） | E4、D6 | 流水金额求和等于余额；充值后两个数字同时增加 | 1 |
| F-11 | `/admin` 上半 | 新建 `pages/AdminPage.tsx` + `DailyTrendChart` + `CategoryPie`：4 个 KPI（`total_tasks`/`completion_rate`/`late_rate`/`gmv_cents`）、`daily[]` 30 天折线、`categories[]` 饼图 | E4、D11 | KPI 与 `v_daily_metrics` 最新一行一致；曲线不是一条直线 | 1 |
| F-12 | `/admin` 下半 + 走查 | `components/admin/DisputeTable.tsx`：队列表（订单标题/原因/状态/已挂起时长）+ 抽屉（描述 + `refund`/`release`/`reject` 三键 + 必填备注）→ `adminResolveDispute`；外加图表空态（`EmptyState`/`Skeleton`）与响应式收尾 | F-11、D10 | 裁决后行状态变 `refunded`/`released`/`rejected`；1440px 与 390px 均无横向滚动 | 1. |

<details>
<summary><b>任务 F 的完成定义（DoD）</b>——8 条全过才算交付</summary>

- [ ] 4 个页面在 1440px 与 390px 下可用，无横向滚动、无遮挡
- [ ] 详情页三种角色看到不同按钮；未接单方看不到 `contact_phone`
- [ ] 选中投标后其余行变"已拒绝"，且不会发出第二个 accept 请求
- [ ] 确认收货后钱包余额与"累计收入"同步变化，流水多出一条
- [ ] 后台 4 个 KPI 与 `v_daily_metrics` 最新一行一致
- [ ] 裁决后纠纷行状态与资金流水同时更新
- [ ] 所有请求失败都有 `Toast` 或 `EmptyState`，无白屏
- [ ] `tsc --noEmit` 零错误；除 `catch` 外不出现 `any`

</details>

> **工作量**：A 9 + B 8 + C 10 + D 9.5 + E 9 + F 9.5 ≈ **55 人日**；6 人 × 10 工作日 = 60，留 5 人日缓冲（集中在 D13–D14）。若进度落后，按此顺序砍：评价（F19/S13）→ 纠纷（F21/F33）→ 后台图表（F-11/F-12）→ 文印计价（S19）。这四项都能在任务内独立摘除，不影响主链路。

### 9.2 风险

| 风险 | 对策 |
|---|---|
| 后端两人改同一文件冲突 | 已拆 `views/` 4 文件、`serializers/` 4 文件；D 不碰 `task_views.py` 的 C 区段 |
| SQLite 写锁报错 | WAL + `timeout=20` + `IMMEDIATE` + `retry_on_locked` 四件套，第 2 天就配好 |
| 前端等接口空转 | D2 前给出 `types.ts` + mock JSON；E/F 可先跑通页面 |
| 答辩前数据/环境崩 | 种子脚本 30 秒重建；`schema.sql` 可空库重来；D13 前录一版兜底视频 |

---

## 附录 A 演示账号

| 账号 | 密码 | 角色 | 用途 |
|---|---|---|---|
| `admin` | `admin123` | Admin | 后台与裁决 |
| `platform` | — | 系统 | 佣金收款，不可登录 |
| `student01` | `123456` | 需求方 | 发单，余额 ¥1,500 |
| `runner01` | `123456` | 已认证跑腿员 | 40 单、均分 4.8 |
| `runner02` | `123456` | 已认证跑腿员 | 25 单、信用 92 |
| `runner03` | `123456` | 已认证跑腿员 | 用于并发选人演示 |

## 附录 B 术语

| 术语 | 含义 |
|---|---|
| Escrow 托管 | 下单冻结悬赏+预算，完成释放，取消退回 |
| CAS 条件更新 | `UPDATE ... WHERE 状态/余额满足` + 检查影响行数，替代行锁 |
| 部分索引 | `CREATE INDEX ... WHERE status='open'`，只索引子集 |
| 事件溯源 | `tasklog` 记历史，主表只存当前态 |
| 反规范化 | 有意保留的冗余列（`rating_sum`、`completed_orders`） |
