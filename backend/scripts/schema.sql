-- ============================================================================
-- Campus Errand Platform - SQLite Schema
--
-- Delivered incrementally, one task at a time:
--   [A01] errand_user  -> [A02] errand_task  -> [A03] errand_taskitem  -> [A04] errand_bid
--   -> [A05] errand_tasklog -> [A06] errand_wallettx -> [A07] errand_review -> [A08] errand_dispute
--   -> [A09] indexes (per table + ledger) -> [A10] views -> [A12] migrations
--
-- Run: sqlite3 backend/db.sqlite3 < backend/scripts/schema.sql
--
-- Conventions
--   * money  : INTEGER cents (*_cents), never REAL - avoids float drift in ledger sums
--   * time   : TEXT, UTC, 'YYYY-MM-DD HH:MM:SS.ffffff' - the same format Django's
--              sqlite3 adapter writes, so string comparison and julianday() work
--   * enum   : TEXT + CHECK (SQLite has no native ENUM)
--   * boolean: INTEGER 0/1 + CHECK
--   * tokens : lowercase English; clients never invent new values
--
-- 中文说明：本文件按任务增量交付，[A01]-[A10] 与方案 §9.1 的分工表一一对应。四条全局约定：
-- 金额一律用整数存"分"，避免浮点导致对账不平；时间一律存 UTC 文本，与 Django 写库
-- 格式一致，故可直接做字符串比较；枚举用 TEXT + CHECK；布尔用 0/1 + CHECK。
-- ============================================================================

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- ----------------------------------------------------------------------------
-- [A01] - errand_user: members / runner status / wallet
--
-- The first 11 columns are Django AbstractUser's standard columns and must keep
-- their names and meaning: models.py declares `class User(AbstractUser)` with
-- AUTH_USER_MODEL = 'errand.User', so authenticate(), password hashing and
-- createsuperuser keep working without any custom auth code.
-- Business columns are appended after the standard block.
--
-- TODO(A11): models.py must override username to max_length=30, otherwise
-- makemigrations emits VARCHAR(150) and drifts from this CHECK.
-- Decision (option A, confirmed): keep this CHECK at 3-30 and override the model
-- field to max_length=30 in A11, so the database still backs the rule up.
--
-- 中文：前 11 列是 Django AbstractUser 的标准列，必须同名同义，A11 才能直接写
-- `class User(AbstractUser)` + AUTH_USER_MODEL，复用 authenticate()、密码哈希与
-- createsuperuser，不必自写认证。业务列追加在标准列之后。
-- 遗留项处理（已定方案 A）：DDL 保留 3-30 的 CHECK，A11 把模型字段覆写为
-- max_length=30，使数据库与模型一致，长度规则仍由数据库兜底。
-- ----------------------------------------------------------------------------
CREATE TABLE errand_user (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    password         TEXT    NOT NULL,
    last_login       TEXT,
    is_superuser     INTEGER NOT NULL DEFAULT 0 CHECK (is_superuser IN (0, 1)),
    username         TEXT    NOT NULL UNIQUE
                     CHECK (length(username) BETWEEN 3 AND 30),
    first_name       TEXT    NOT NULL DEFAULT '',
    last_name        TEXT    NOT NULL DEFAULT '',
    email            TEXT    NOT NULL UNIQUE
                     CHECK (length(email) BETWEEN 5 AND 254
                            AND instr(email, '@') > 1),
    is_staff         INTEGER NOT NULL DEFAULT 0 CHECK (is_staff IN (0, 1)),
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    date_joined      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),

    -- business columns
    phone            TEXT    UNIQUE
                     CHECK (phone IS NULL OR length(phone) BETWEEN 8 AND 20),
    role             TEXT    NOT NULL DEFAULT 'member'
                     CHECK (role IN ('member', 'admin')),
    runner_status    TEXT    NOT NULL DEFAULT 'unverified'
                     CHECK (runner_status IN ('unverified', 'pending',
                                              'approved', 'suspended')),
    credit_score     INTEGER NOT NULL DEFAULT 100
                     CHECK (credit_score BETWEEN 0 AND 150),
    rating_sum       INTEGER NOT NULL DEFAULT 0 CHECK (rating_sum >= 0),
    rating_count     INTEGER NOT NULL DEFAULT 0 CHECK (rating_count >= 0),
    completed_orders INTEGER NOT NULL DEFAULT 0 CHECK (completed_orders >= 0),
    balance_cents    INTEGER NOT NULL DEFAULT 0 CHECK (balance_cents >= 0),

    -- cross-column invariant: every review is 1-5 stars, so count <= sum <= 5*count
    -- (holds trivially when count = 0)
    CHECK (rating_sum BETWEEN rating_count AND 5 * rating_count)
);

-- [A01] indexes: none beyond the UNIQUE constraints on username / email / phone
-- (SQLite auto-creates one unique index per UNIQUE). No query in the two-week
-- scope filters a list of runners by runner_status - can_bid reads a single row
-- by primary key - so no extra index is added.
--
-- 中文：A1 除 username / email / phone 三个 UNIQUE 自动生成的唯一索引外不额外建索引。
-- 两周版没有"按 runner_status 列表筛选跑腿员"的查询（can_bid 走主键读单行），
-- 遵循"只给真实出现在 WHERE/ORDER BY 的列建索引"的原则。

-- ----------------------------------------------------------------------------
-- [A02] - errand_task: order header (current state only; history lives in A5)
--
-- Notes
--   * legal status transitions depend on history and actor, so they are NOT
--     expressible as a CHECK; they live in S18 assert_transition.
--   * deadline is compared against the clock in the serializer: datetime('now')
--     is non-deterministic and SQLite forbids it inside CHECK. Only the text
--     format is guarded here, because every deadline comparison is a string
--     comparison.
--   * print_* columns are folded into this table instead of a 1:1 printjob table.
--     print_pages / print_price_cents carry the business meaning and are the only
--     nullable pair; the other four are options with valid defaults, so they stay
--     NOT NULL and a row is never ambiguous.
--   * partial index covers open orders only - exactly what the board queries.
--   * both user foreign keys are ON DELETE RESTRICT. SET NULL for runner_id would
--     collide with the "every state after matching must have a runner" check, so
--     deleting a runner with live orders would fail with a CHECK error instead of
--     an FK error; accounts are banned via is_active, never hard-deleted.
--
-- 中文：订单头表，只存"当前状态"，历史在 A5 日志表。
-- ① 8 个状态间的合法迁移依赖历史与操作者，无法用 CHECK 表达，交给 S18。
-- ② deadline 与当前时间的比较放在序列化器：datetime('now') 是非确定性函数，SQLite
--    禁止在 CHECK 中使用；这里只校验文本格式，因为所有 deadline 比较都是字符串比较。
-- ③ 文印 6 个字段并入本表，省掉 1:1 的 printjob 表。只有 pages/price 承载业务语义、
--    成对可空；其余 4 个是选项且有合法默认值，保持 NOT NULL，行语义不会含糊。
-- ④ 部分索引只覆盖 open 单，正好是广场查询需要的那部分。
-- ⑤ 两个用户外键都用 ON DELETE RESTRICT。runner_id 若用 SET NULL，会与"接单后必须
--    有接单者"的 CHECK 直接冲突，删跑腿员时报的是 CHECK 错而非外键错；账号一律用
--    is_active 封禁，不物理删除，故 RESTRICT 更贴合语义（方案 §3.3 的 SET NULL 需同步改）。
-- ----------------------------------------------------------------------------
CREATE TABLE errand_task (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    requester_id      INTEGER NOT NULL
                      REFERENCES errand_user (id) ON DELETE RESTRICT,
    runner_id         INTEGER
                      REFERENCES errand_user (id) ON DELETE RESTRICT,

    title             TEXT    NOT NULL
                      CHECK (length(trim(title)) BETWEEN 2 AND 120),
    description       TEXT,
    category          TEXT    NOT NULL
                      CHECK (category IN ('food', 'medicine', 'print', 'document', 'other')),

    pickup_location   TEXT    NOT NULL CHECK (length(trim(pickup_location)) > 0),
    dropoff_location  TEXT    NOT NULL CHECK (length(trim(dropoff_location)) > 0),
    contact_phone     TEXT    CHECK (contact_phone IS NULL
                                     OR length(contact_phone) BETWEEN 8 AND 20),

    reward_cents      INTEGER NOT NULL CHECK (reward_cents BETWEEN 100 AND 50000),
    est_cost_cents    INTEGER NOT NULL DEFAULT 0
                      CHECK (est_cost_cents BETWEEN 0 AND 200000),
    deadline          TEXT    NOT NULL
                      CHECK (deadline GLOB
                             '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]*'),
    urgency           TEXT    NOT NULL DEFAULT 'normal'
                      CHECK (urgency IN ('normal', 'urgent')),
    status            TEXT    NOT NULL DEFAULT 'open'
                      CHECK (status IN ('open', 'matched', 'purchasing', 'delivering',
                                        'completed', 'cancelled', 'expired', 'disputed')),

    -- print options (meaningful only when category = 'print')
    print_pages       INTEGER CHECK (print_pages IS NULL
                                     OR print_pages BETWEEN 1 AND 1000),
    print_copies      INTEGER NOT NULL DEFAULT 1 CHECK (print_copies BETWEEN 1 AND 50),
    print_color       TEXT    NOT NULL DEFAULT 'bw'
                      CHECK (print_color IN ('bw', 'color')),
    print_duplex      INTEGER NOT NULL DEFAULT 1 CHECK (print_duplex IN (0, 1)),
    print_paper       TEXT    NOT NULL DEFAULT 'A4'
                      CHECK (print_paper IN ('A4', 'A3')),
    print_price_cents INTEGER CHECK (print_price_cents IS NULL
                                     OR print_price_cents >= 0),

    cancel_reason     TEXT,
    version           INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),
    accepted_at       TEXT,
    completed_at      TEXT,
    cancelled_at      TEXT,

    -- no runner implies no accept timestamp
    CHECK (runner_id IS NOT NULL OR accepted_at IS NULL),
    -- every state after matching must have a runner
    CHECK (status IN ('open', 'expired', 'cancelled', 'disputed')
           OR runner_id IS NOT NULL),
    -- print orders must carry pages + price; non-print orders must not
    CHECK (category <> 'print'
           OR (print_pages IS NOT NULL AND print_price_cents IS NOT NULL)),
    CHECK (category = 'print'
           OR (print_pages IS NULL AND print_price_cents IS NULL)),
    -- terminal states must carry their timestamp
    CHECK (status <> 'completed' OR completed_at IS NOT NULL),
    CHECK (status <> 'cancelled' OR cancelled_at IS NOT NULL)
);

CREATE INDEX idx_task_feed       ON errand_task (status, created_at);
CREATE INDEX idx_task_open_board ON errand_task (category, deadline)
                                 WHERE status = 'open';
CREATE INDEX idx_task_runner     ON errand_task (runner_id, status);
CREATE INDEX idx_task_requester  ON errand_task (requester_id, created_at);

-- [A09] Index ledger: kept at the end of this file; it is updated as each task lands.
--
-- 中文：索引总账放在文件末尾，每完成一个任务更新一次，避免各处数字互相矛盾。

-- ----------------------------------------------------------------------------
-- [A03] - errand_taskitem: line items of an order (food / medicine / generic)
--
-- line_total_cents is a STORED generated column: the amount is derived by the
-- database, so the application can never persist a total that disagrees with
-- quantity * unit_price_cents. The column is read-only - writing to it fails.
-- idx_item_task exists because SQLite does NOT auto-index foreign keys and the
-- detail page always reads items by task_id; without it every detail view scans
-- the whole table. This is the one index beyond the plan's list (see ledger).
--
-- 中文：订单明细行（餐饮/药品/通用）。`line_total_cents` 是 STORED 生成列，金额由数据库
-- 推导，应用层不可能写入"与 quantity * unit_price_cents 不一致"的合计，且该列只读。
-- idx_item_task 是给 `WHERE task_id = ?` 用的：SQLite 不会自动为外键建索引，而详情页
-- 每次都要按 task_id 取明细，不建就会全表扫描（这也是方案 15 个索引之外多出的那一个，
-- 见文件末尾的索引总账）。
-- ----------------------------------------------------------------------------
CREATE TABLE errand_taskitem (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id          INTEGER NOT NULL
                     REFERENCES errand_task (id) ON DELETE CASCADE,
    item_name        TEXT    NOT NULL
                     CHECK (length(trim(item_name)) BETWEEN 1 AND 120),
    quantity         INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 99),
    unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents BETWEEN 0 AND 100000),
    note             TEXT    CHECK (note IS NULL OR length(note) <= 200),
    line_total_cents INTEGER GENERATED ALWAYS AS (quantity * unit_price_cents) STORED
);

CREATE INDEX idx_item_task ON errand_taskitem (task_id);

-- ----------------------------------------------------------------------------
-- [A04] - errand_bid: runner offers on one order
--
-- UNIQUE (task_id, runner_id): a runner offers at most once per order.
-- uq_bid_accepted: a partial UNIQUE index that turns "one accepted bid per
-- order" into a database invariant - the last line of defence for the concurrent
-- accept path (S06 issues a conditional UPDATE first; this index catches any
-- leftover race).
-- Two rules cannot be declared here because they need other rows or tables:
--   * a runner may not bid on their own order   -> S05 can_bid
--   * quoted_fee_cents <= task.reward_cents     -> S05 validation
-- runner_id keeps ON DELETE CASCADE: bids are ephemeral and nothing references
-- them, unlike errand_task.runner_id which is RESTRICT. Accounts are banned via
-- is_active, so neither path fires in normal operation.
--
-- 中文：投标表。`UNIQUE(task_id, runner_id)` 保证一人一单只投一次；
-- `uq_bid_accepted` 是部分唯一索引，把"一单最多一个接单者"变成数据库层面的不变式，
-- 作为并发选人的最后一道防线（S06 先做条件更新，这个索引兜住漏网的竞态）。
-- 有两条规则写不进这里，因为它们依赖别的行或别的表：跑腿员不能投自己的单、报价不得
-- 高于悬赏，分别由 S05 can_bid 与入参校验负责。
-- runner_id 保持 ON DELETE CASCADE（投标是临时数据，也没有任何表引用它），与
-- errand_task.runner_id 的 RESTRICT 不同；账号一律 is_active 封禁，两条路径实际都不会触发。
-- ----------------------------------------------------------------------------
CREATE TABLE errand_bid (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id          INTEGER NOT NULL
                     REFERENCES errand_task (id) ON DELETE CASCADE,
    runner_id        INTEGER NOT NULL
                     REFERENCES errand_user (id) ON DELETE CASCADE,
    quoted_fee_cents INTEGER CHECK (quoted_fee_cents IS NULL
                                    OR quoted_fee_cents BETWEEN 0 AND 50000),
    eta_minutes      INTEGER NOT NULL CHECK (eta_minutes BETWEEN 1 AND 600),
    message          TEXT    CHECK (message IS NULL OR length(message) <= 255),
    status           TEXT    NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'accepted', 'rejected', 'withdrawn')),
    created_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),

    UNIQUE (task_id, runner_id)
);

CREATE INDEX idx_bid_task_status ON errand_bid (task_id, status);
CREATE INDEX idx_bid_runner      ON errand_bid (runner_id, created_at);
-- database-level invariant for the concurrent accept path
CREATE UNIQUE INDEX uq_bid_accepted ON errand_bid (task_id)
                                    WHERE status = 'accepted';

-- ----------------------------------------------------------------------------
-- [A05] - errand_tasklog: append-only status history (event log)
--
-- The task row holds the current state; this table holds how it got there.
-- Insert-only by design: no UPDATE/DELETE endpoint exists, so the log can be
-- trusted as an audit trail and replayed in the timeline UI.
-- actor_id is NULL for system-driven transitions (expired by S17; auto-release
-- inside S04) and ON DELETE SET NULL keeps history if an actor account is ever
-- removed - unlike errand_task.runner_id, which is RESTRICT because a matched
-- order must keep a runner.
-- from_status is NULL only on the first record (null -> 'open'), and a no-op
-- transition is rejected so Q6's "last log equals task.status" check stays
-- meaningful.
-- idx_log_task (task_id, id) serves the timeline and Q6's MAX(id) lookup; id is
-- AUTOINCREMENT-monotonic, so ordering by id equals ordering by time.
--
-- 中文：状态流水表，只追加不修改（没有 UPDATE/DELETE 接口），因此可当审计日志，也供
-- 详情页时间线回放。actor_id 为 NULL 表示系统触发（S17 过期关单、S04 完成时自动释放）；
-- ON DELETE SET NULL 保证账号消失后历史仍在——与 errand_task.runner_id 的 RESTRICT 取舍
-- 不同，因为这里没有"必须有人"的语义。from_status 只在首条记录为 NULL（null → open），
-- 并禁止"状态没变"的空迁移，否则 Q6 的"最后一条日志 == task.status"校验会失去意义。
-- idx_log_task (task_id, id) 同时服务时间线与 Q6 的 MAX(id) 子查询；id 由 AUTOINCREMENT
-- 单调递增，故按 id 排序等价于按时间排序。
-- ----------------------------------------------------------------------------
CREATE TABLE errand_tasklog (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id     INTEGER NOT NULL
                REFERENCES errand_task (id) ON DELETE CASCADE,
    actor_id    INTEGER
                REFERENCES errand_user (id) ON DELETE SET NULL,
    from_status TEXT    CHECK (from_status IS NULL OR from_status IN
                               ('open', 'matched', 'purchasing', 'delivering',
                                'completed', 'cancelled', 'expired', 'disputed')),
    to_status   TEXT    NOT NULL
                CHECK (to_status IN ('open', 'matched', 'purchasing', 'delivering',
                                     'completed', 'cancelled', 'expired', 'disputed')),
    note        TEXT    CHECK (note IS NULL OR length(note) <= 255),
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),

    -- a transition must actually change the state
    CHECK (from_status IS NULL OR from_status <> to_status)
);

CREATE INDEX idx_log_task ON errand_tasklog (task_id, id);

-- ----------------------------------------------------------------------------
-- [A06] - errand_wallettx: signed, append-only money ledger
--
-- Every balance change is one row here; errand_user.balance_cents is the running
-- total and balance_after_cents is the snapshot after that row, so any point in
-- time can be audited without re-summing history.
-- amount_cents is SIGNED: credit positive, debit negative. Six kinds:
--   topup              +   money in from the mock payment gateway
--   escrow_freeze      -   order created: reward + estimated cost frozen
--   escrow_release_in  +   order completed: runner receives cost + reward - fee
--   commission         +   platform account receives the 10% fee
--   refund             +   order cancelled or dispute refunded
--   adjust             +-  admin correction, the only kind allowed to be either
-- ('withdraw' is not modelled: the two-week scope has no payout path.)
--
-- Invariants enforced here
--   * amount_cents <> 0 - a zero row is never a real movement
--   * balance_after_cents >= 0 - no negative wallet can ever be written
--   * sign must match the kind - catches a refund stored as a debit, which would
--     silently break both the per-user reconcile (Q5) and the ledger sum (Q5b)
--   * every kind except topup/adjust must reference a task - otherwise the money
--     cannot be traced back to an order
--
-- task_id is ON DELETE RESTRICT, not SET NULL: a SET NULL would clash with the
-- "must reference a task" check, and deleting an order that moved money should be
-- impossible anyway. Seed reset order is therefore wallet tx -> task -> user.
-- No index on task_id: no current query filters the ledger by task (Q5 groups by
-- user, Q5b scans the whole table). Add one only when such a query appears.
--
-- 中文：资金流水表，只追加。每一次余额变动都在这里落一行；`errand_user.balance_cents` 是
-- 累计值，`balance_after_cents` 是该行之后的快照，因此任一时点的余额都能审计，无需重算历史。
-- `amount_cents` 为有符号：入账为正、出账为负。六类：充值 +、下单冻结 −、完成入账 +、
-- 平台佣金 +、退款 +、管理员调账 ±（仅 adjust 允许正负）；不做 withdraw，两周版没有提现。
-- 本表强制四条不变式：金额不为 0；`balance_after_cents` 不得为负；**符号必须与 kind 匹配**
-- （能拦住把退款记成负数的 bug，否则 Q5 对账与 Q5b 守恒会同时失真）；除 topup/adjust 外
-- 必须挂订单，否则这笔钱追溯不到来源。
-- task_id 用 ON DELETE RESTRICT 而非 SET NULL：SET NULL 会与"必须挂订单"的 CHECK 冲突，
-- 而且本来就该禁止删除已经产生资金往来的订单。因此清库顺序是 流水 → 订单 → 用户。
-- 不为 task_id 建索引：目前没有按订单查流水的查询（Q5 按用户分组、Q5b 全表求和），
-- 等真出现这样的查询再加。
-- ----------------------------------------------------------------------------
CREATE TABLE errand_wallettx (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL
                        REFERENCES errand_user (id) ON DELETE RESTRICT,
    task_id             INTEGER
                        REFERENCES errand_task (id) ON DELETE RESTRICT,
    kind                TEXT    NOT NULL
                        CHECK (kind IN ('topup', 'escrow_freeze', 'escrow_release_in',
                                        'commission', 'refund', 'adjust')),
    amount_cents        INTEGER NOT NULL CHECK (amount_cents <> 0),
    balance_after_cents INTEGER NOT NULL CHECK (balance_after_cents >= 0),
    remark              TEXT    CHECK (remark IS NULL OR length(remark) <= 200),
    created_at          TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),

    -- sign must match the kind: credits are positive, escrow_freeze is negative
    CHECK ((kind IN ('topup', 'escrow_release_in', 'commission', 'refund')
            AND amount_cents > 0)
           OR (kind = 'escrow_freeze' AND amount_cents < 0)
           OR kind = 'adjust'),
    -- money must be traceable to an order, except for topup and manual corrections
    CHECK (kind IN ('topup', 'adjust') OR task_id IS NOT NULL)
);

CREATE INDEX idx_tx_user ON errand_wallettx (user_id, created_at);

-- ----------------------------------------------------------------------------
-- [A07] - errand_review: one review per order, requester rates the runner
--
-- UNIQUE (task_id) gives "one review per order" for free - it is also the index
-- used when the detail page asks "has this order been reviewed yet"
-- (TaskDetail.has_review).
-- rating is 1-5; the aggregate lives on errand_user as (rating_sum, rating_count)
-- and must be updated in the same transaction:
--     UPDATE errand_user SET rating_sum = rating_sum + :rating,
--                            rating_count = rating_count + 1 WHERE id = :runner_id;
-- [A01]'s CHECK (sum BETWEEN count AND 5*count) then guarantees a sane average, and
-- R10 recomputes SUM(rating)/COUNT(*) to catch any drift.
--
-- All three foreign keys are RESTRICT, including task_id (the plan said CASCADE).
-- A review feeds rating_sum/rating_count; if deleting a task silently deleted its
-- review, the runner's average would stay inflated forever with no error. Blocking
-- the delete is the only way to keep the aggregate honest, and it matches the
-- wallet rule that money history also blocks deletion. Seed reset order therefore
-- is: wallet tx -> review -> task -> user.
--
-- tags holds at most 3 short labels joined by commas (max 120 chars). This is a
-- deliberate 1NF exception: labels are display-only, never filtered or aggregated;
-- if tag statistics are ever needed, split a review_tag table instead of parsing
-- this column in SQL.
--
-- Two rules cannot be CHECKed because they need other rows of errand_task:
-- reviewer must be task.requester, reviewee must be task.runner, and the task must
-- be 'completed'. S13 enforces all three.
--
-- 中文：评价表，一单一评。`UNIQUE(task_id)` 既保证唯一，也正好是详情页判断
-- "是否已评价"（TaskDetail.has_review）时用的索引。评分 1–5；均分冗余存在
-- errand_user 的 (rating_sum, rating_count) 上，必须与插评价在同一事务里累加（上面的
-- UPDATE 语句），再由 A1 的 `sum BETWEEN count AND 5*count` 兜住均分合理性，R10 用
-- SUM(rating)/COUNT(*) 复核是否漂移。
-- 三个外键全部用 RESTRICT，包括 task_id（方案里写的是 CASCADE）：评价会累加到
-- rating_sum/rating_count，如果删订单时把评价一起静默删掉，这个跑腿员的均分就永远虚高
-- 且不报错；禁止删除是保住聚合值的唯一办法，也与"资金历史禁止删除"的规则一致。
-- 因此清库顺序是：流水 → 评价 → 订单 → 用户。
-- tags 是用逗号连接的至多 3 个短标签（≤120 字符），这是刻意的 1NF 例外：标签只用于展示，
-- 从不参与筛选或聚合；将来若真要按标签统计，应拆出 review_tag 表，而不是在 SQL 里解析
-- 这一列。另有两条规则无法用 CHECK 表达（需要读 errand_task 的其他行）：评价人必须是
-- 下单人、被评价人必须是接单人、订单必须是 completed，全部由 S13 负责。
-- ----------------------------------------------------------------------------
CREATE TABLE errand_review (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id     INTEGER NOT NULL UNIQUE
                REFERENCES errand_task (id) ON DELETE RESTRICT,
    reviewer_id INTEGER NOT NULL
                REFERENCES errand_user (id) ON DELETE RESTRICT,
    reviewee_id INTEGER NOT NULL
                REFERENCES errand_user (id) ON DELETE RESTRICT,
    rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    tags        TEXT    CHECK (tags IS NULL OR length(tags) <= 120),
    comment     TEXT    CHECK (comment IS NULL OR length(comment) <= 255),
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),

    -- nobody reviews themselves
    CHECK (reviewer_id <> reviewee_id)
);

CREATE INDEX idx_review_reviewee ON errand_review (reviewee_id, created_at);

-- ----------------------------------------------------------------------------
-- [A08] - errand_dispute: complaint and arbitration record
--
-- Lifecycle: open -> reviewing -> refunded | released | rejected
--   refunded   requester wins, the frozen amount is refunded
--   released   runner wins, normal payout happens
--   rejected   evidence insufficient, the task goes back to its previous state
--
-- uq_dispute_open is a PARTIAL unique index on (task_id) covering only the
-- in-flight states. It makes "at most one unresolved dispute per order" a
-- database invariant, so a double-tapped submit in the UI cannot create two
-- arbitration tickets. Because it is partial, a resolved dispute does not block
-- anything - a second dispute after resolution is theoretically allowed and is
-- prevented by S15 (the task is already terminal by then).
--
-- Terminal rows must carry the full resolution: resolved_at, handler_id and a
-- non-empty resolution_note. That is exactly what F33 requires, so a half-written
-- verdict cannot be stored.
--
-- handler_id is RESTRICT, not SET NULL: the terminal-state CHECK requires a
-- handler, and SET NULL would delete-then-fail with a confusing CHECK error.
-- task_id is RESTRICT as well (the plan said CASCADE) to keep arbitration history
-- alive - same reasoning as the wallet ledger.
--
-- Not modelled in the two-week scope: evidence_url (F21 does not accept it), and
-- per-reason SLA tables. Neither rule below is a CHECK, both live in S15/S16:
--   * only the requester or the matched runner may open a dispute
--   * opening one flips errand_task.status to 'disputed' in the same transaction
--
-- 中文：纠纷表。生命周期 open → reviewing → refunded/released/rejected：refunded 表示
-- 需求方胜、冻结额退回；released 表示跑腿员胜、走正常分账；rejected 表示证据不足、
-- 订单回到原状态。
-- `uq_dispute_open` 是只覆盖"处理中"状态的部分唯一索引，把"一单最多一条未决纠纷"变成
-- 数据库不变式，因此界面上连点两次提交也不会生成两张仲裁单；因为是部分索引，已裁决的
-- 纠纷不会挡住任何东西——理论上允许二次申诉，但那时订单已是终态，由 S15 拦下。
-- 终态行必须带齐裁决信息：resolved_at、handler_id 与非空 resolution_note，与 F33 的必填
-- 要求一致，半截写入的裁决存不进来。
-- handler_id 用 RESTRICT 而非 SET NULL：终态 CHECK 要求必须有裁决人，SET NULL 会先置空
-- 再被 CHECK 拒绝，报错反而更绕。task_id 也用 RESTRICT（方案写的是 CASCADE），与资金流水
-- 同理——仲裁历史不应该随订单消失。
-- 两周版不建 evidence_url 列（F21 不接收该参数）。另外两条规则都不在 CHECK 里，归 S15/S16：
-- 只有下单人或已接单的跑腿员能发起申诉；发起时必须在同一事务里把 errand_task.status 置为
-- 'disputed'。
-- ----------------------------------------------------------------------------
CREATE TABLE errand_dispute (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER NOT NULL
                    REFERENCES errand_task (id) ON DELETE RESTRICT,
    opened_by_id    INTEGER NOT NULL
                    REFERENCES errand_user (id) ON DELETE RESTRICT,
    reason          TEXT    NOT NULL
                    CHECK (reason IN ('not_delivered', 'wrong_item', 'damaged',
                                      'late', 'other')),
    description     TEXT    NOT NULL
                    CHECK (length(description) BETWEEN 10 AND 1000),
    status          TEXT    NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'reviewing', 'refunded',
                                      'released', 'rejected')),
    handler_id      INTEGER
                    REFERENCES errand_user (id) ON DELETE RESTRICT,
    resolution_note TEXT    CHECK (resolution_note IS NULL
                                   OR length(resolution_note) <= 255),
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),
    resolved_at     TEXT,

    -- a closed dispute keeps its verdict: timestamp + handler + note
    CHECK (status IN ('open', 'reviewing')
           OR (resolved_at IS NOT NULL
               AND handler_id IS NOT NULL
               AND resolution_note IS NOT NULL
               AND length(trim(resolution_note)) > 0)),
    -- an open dispute has no verdict yet
    CHECK (status NOT IN ('open', 'reviewing') OR resolved_at IS NULL)
);

CREATE INDEX idx_dispute_status ON errand_dispute (status, created_at);
-- at most one unresolved dispute per order (double-submit defence for F21)
CREATE UNIQUE INDEX uq_dispute_open ON errand_dispute (task_id)
                                    WHERE status IN ('open', 'reviewing');

-- ----------------------------------------------------------------------------
-- [A10] - views: read-only projections for the board and the dashboard
--
-- v_task_board joins the requester onto every order and pre-computes two values
-- the board cannot express in a plain column:
--   pending_bids  correlated subquery, served by idx_bid_task_status
--   minutes_left  julianday() difference in minutes, negative once overdue
-- julianday() reads the stored 'YYYY-MM-DD HH:MM:SS[.ffffff]' text as UTC and
-- 'now' is UTC too, so no timezone conversion is needed - that is exactly why the
-- whole schema stores UTC text instead of local time.
-- The view is intentionally NOT filtered to status='open': the same projection
-- also feeds "my tasks" and the admin list, and callers add their own WHERE.
--
-- v_daily_metrics aggregates one row per day that has data. Days with no orders
-- are absent rather than zero-filled: a calendar CTE would need a fixed window
-- inside the view, while F28 takes `days` as a parameter, so gap-filling belongs
-- to B8's selector in Python. completion_rate is multiplied by 100.0 so SQLite
-- performs float division instead of truncating to 0 (integer division trap).
--
-- 中文：两个只读视图。`v_task_board` 把下单人联到每条订单上，并预先算出列表页无法用普通列
-- 表达的两个值：`pending_bids`（相关子查询，走 idx_bid_task_status）与 `minutes_left`
-- （julianday 差值换算成分钟，超时为负）。`julianday()` 把库里存的 UTC 文本按 UTC 解释，
-- `'now'` 也是 UTC，因此不需要任何时区换算——这正是全库统一存 UTC 文本的原因。
-- 视图**故意不**过滤 `status='open'`：同一投影还要供"我的订单"和管理端列表复用，
-- 由调用方自己加 WHERE。
-- `v_daily_metrics` 每个有数据的日期出一行，没有订单的日子不补零：若在视图里套日历 CTE，
-- 窗口长度就写死了，而 F28 的 `days` 是参数，所以补零放在 B8 的 selector 里用 Python 做。
-- `completion_rate` 乘 100.0 是为强制浮点除法，否则 SQLite 会整数相除截断成 0（常见坑）。
-- ----------------------------------------------------------------------------
CREATE VIEW v_task_board AS
SELECT t.id,
       t.title,
       t.category,
       t.status,
       t.reward_cents,
       t.est_cost_cents,
       t.deadline,
       t.urgency,
       t.created_at,
       t.requester_id,
       u.username      AS requester_name,
       u.credit_score  AS requester_credit,
       (SELECT COUNT(*)
          FROM errand_bid b
         WHERE b.task_id = t.id
           AND b.status = 'pending')                       AS pending_bids,
       CAST(ROUND((julianday(t.deadline) - julianday('now')) * 1440) AS INTEGER)
                                                           AS minutes_left
FROM errand_task t
JOIN errand_user u ON u.id = t.requester_id;

CREATE VIEW v_daily_metrics AS
SELECT date(created_at)                                        AS d,
       COUNT(*)                                                AS total,
       SUM(status = 'completed')                               AS completed,
       SUM(status = 'cancelled')                               AS cancelled,
       ROUND(100.0 * SUM(status = 'completed') / COUNT(*), 2)  AS completion_rate
FROM errand_task
GROUP BY date(created_at);

-- ============================================================================
-- [A09] Index ledger
--
-- Explicit CREATE INDEX statements ................................. 13
--   A2  idx_task_feed, idx_task_open_board, idx_task_runner,
--       idx_task_requester ......................................... 4
--   A3  idx_item_task .............................................. 1
--   A4  idx_bid_task_status, idx_bid_runner, uq_bid_accepted ........ 3
--   A5  idx_log_task ............................................... 1
--   A6  idx_tx_user ................................................ 1
--   A7  idx_review_reviewee ........................................ 1
--   A8  idx_dispute_status, uq_dispute_open ........................ 2
--
-- Implicit sqlite_autoindex entries created by UNIQUE constraints ... 5
--   errand_user.username / email / phone ........................... 3
--   errand_bid(task_id, runner_id) ................................. 1
--   errand_review(task_id) ......................................... 1
--   ------------------------------------------------------------------
-- Total indexes in the database ................................... 18
--
-- Reconciliation with the plan's 15: the plan counts the 3 user uniques plus 12
-- explicit indexes, but does not count errand_bid's UNIQUE(task_id, runner_id)
-- nor errand_review's UNIQUE(task_id), and it omits idx_item_task.
--   15 + 2 (the two missing UNIQUEs) + 1 (idx_item_task) = 18
-- Status: A1-A10 complete - 8 tables, 2 views, 18 indexes.
--
-- 中文：索引总账。显式 CREATE INDEX 13 个，UNIQUE 约束自动生成 5 个（user 三个、
-- bid 的 (task_id,runner_id)、review 的 task_id），数据库里合计 18 个。
-- 与方案 §3.5 的 15 对齐口径：方案算了 user 的 3 个唯一索引 + 12 个显式索引，但漏掉了
-- bid 与 review 两个 UNIQUE 自动索引，也没有 idx_item_task。
--   15 + 2（漏算的两个 UNIQUE）+ 1（idx_item_task）= 18
-- 状态：A1–A10 全部完成 —— 8 张表、2 个视图、18 个索引。
--
-- Table count check:
--   errand_user, errand_task, errand_taskitem, errand_bid, errand_tasklog,
--   errand_wallettx, errand_review, errand_dispute                     = 8
-- 中文：表数量核对 —— 上列 8 张，与方案 §3.2 完全一致，无多余表。
-- ============================================================================
