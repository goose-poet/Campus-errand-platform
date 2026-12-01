# 任务 A 数据层交接说明

本文件说明任务 A（A01–A15）的交付内容、关键命令与验收方式。A16（业务事务评审）依赖 service 层实现，尚未开始。

## 1. 交付物与首次建库

### 1.1 交付物

| 文件 | 对应任务 | 内容 |
| --- | --- | --- |
| `backend/scripts/schema.sql` | A01–A10 | 手写 DDL：**8 张表、2 个视图、18 个索引**，可脱离 Django 直接建库 |
| `backend/errand/models.py` | A11 | 8 个 Model、34 个 `CheckConstraint`、11 个 `Index`、3 个 `UniqueConstraint`、1 个 `GeneratedField` |
| `backend/errand/migrations/0001_initial.py` | A12 | 由模型生成，含全部表与约束 |
| `backend/errand/migrations/0002_views_indexes.py` | A12（内容属 A10） | `RunSQL` 创建两个视图，带 `reverse_sql` |
| `backend/campus_errand/settings.py` | A13 | SQLite 连接参数、`AUTH_USER_MODEL`、DRF 鉴权与分页、CORS |
| `backend/manage.py`、`campus_errand/{urls,wsgi}.py`、`errand/{apps,urls}.py`、`errand/utils.py` | A13 | 项目骨架、`BusinessError`、`StandardPagination`、异常处理器 |
| `backend/errand/selectors/task.py` | A14 | Q1 广场、Q2 推荐流、Q3 我的订单、Q6 状态一致性 |
| `docs/数据字典.md` | A15 | 索引清单与 Q1/Q2/Q3 的 `EXPLAIN QUERY PLAN` 实测记录 |

### 1.2 首次建库（必须先执行）

拉取代码后先激活虚拟环境，再执行迁移：

```powershell
cd backend
..\.venv\Scripts\Activate.ps1        # 或全程使用 ..\.venv\Scripts\python.exe
python manage.py migrate
```

**预期输出**：`Applying errand.0001_initial... OK`、`Applying errand.0002_views_indexes... OK`，并在 `backend/` 目录下生成 **`db.sqlite3`**（约 240 KB）。

**若该文件已存在**，命令输出 `No migrations to apply.`，属正常现象。

**数据库文件位置**：`backend/db.sqlite3`。查看方式见 §3.2 的 `dbshell` 替代命令，或执行 `python -m sqlite3 db.sqlite3`（Python 3.12 自带命令行）。

执行完成后，库中应有 **17 张表**（8 张业务表 + 9 张 Django 自带表）、**2 个视图**、**35 个索引**。

## 2. 数据库对象

| 项 | 内容 |
| --- | --- |
| 表 | `errand_user`、`errand_task`、`errand_taskitem`、`errand_bid`、`errand_tasklog`、`errand_wallettx`、`errand_review`、`errand_dispute`（**共 8 张**） |
| 视图 | `v_task_board`（含 `pending_bids`、`minutes_left`）、`v_daily_metrics`（**共 2 个**） |
| 索引 | **18 个**：13 个显式 + 5 个由 `UNIQUE` 约束生成 |
| 金额 | **整数「分」**，列名以 `_cents` 结尾 |
| 时间 | **UTC 文本** `YYYY-MM-DD HH:MM:SS.ffffff`，可直接比较，亦可被 `julianday()` 解析 |
| 枚举 | **`TEXT` + `CHECK (col IN (...))`** |

写入数据须满足以下约束，**违反时由数据库直接拒绝**：

1. `status` 为 `matched`、`purchasing`、`delivering`、`completed` 时，**`runner_id` 不得为空**；
2. `status='completed'` **须同时写入 `completed_at`**，`status='cancelled'` **须同时写入 `cancelled_at`**；
3. `category='print'` **须同时写入 `print_pages` 与 `print_price_cents`**；其他类别下这两列**须为 `NULL`**；
4. `errand_wallettx.amount_cents` 的**符号须与 `kind` 一致**（充值、入账、佣金、退款为正，冻结为负，`adjust` 可正可负）；除 `topup`、`adjust` 外，**`task_id` 不得为空**；
5. `errand_review` **每单仅允许一条**，且 **`reviewer_id ≠ reviewee_id`**；写入后**须同步更新** `errand_user.rating_sum` 与 `rating_count`；
6. `errand_dispute` 处于终态（`refunded`、`released`、`rejected`）时，**`resolved_at`、`handler_id`、`resolution_note` 三项均不得为空**。

## 3. 关键命令

所有命令在 `backend/` 目录下执行。**Windows 环境须显式调用解释器**（`python manage.py <子命令>`），直接执行 `manage.py` 会被文件关联打开编辑器。

### 3.1 结构与迁移

| 命令 | 用途 | 使用场景 |
| --- | --- | --- |
| `python manage.py check` | 执行系统检查：应用配置、模型、URLconf、DRF 设置 | 修改 `settings.py`、`models.py`、`urls.py` 后；**预期输出 `System check identified no issues`** |
| `python manage.py makemigrations errand` | 对比模型与迁移文件，生成新迁移 | **修改 `models.py` 后** |
| `python manage.py makemigrations --check --dry-run` | 仅校验模型与迁移是否一致，不写文件 | 交接与提测前；**预期输出 `No changes detected`** |
| `python manage.py migrate` | 应用全部未执行的迁移 | **首次建库**或拉取新迁移后；已应用时输出 `No migrations to apply.` |
| `python manage.py migrate --plan` | 列出待执行或待回滚的迁移，不执行 | **回滚前确认顺序** |
| `python manage.py migrate --fake-initial` | 仅写入初始迁移记录，不建表 | 数据库已由 `scripts/schema.sql` 建好，**需补齐迁移记录时** |
| `python manage.py migrate errand 0001` | 回滚到指定迁移；`0002` 的 `reverse_sql` 会**删除两个视图** | 验证迁移可逆性；**不适用于已有业务数据的库** |
| `python manage.py showmigrations errand` | 列出迁移及其实施状态 | 确认 `0001`、`0002` 是否**均为 `[X]`** |
| `python manage.py sqlmigrate errand 0001` | 打印该迁移将执行的 SQL，不执行 | 与 `scripts/schema.sql` 逐项对照，**验证两条建库路径等价** |

`sqlmigrate` 的输出包含 `new__errand_*` 表。**SQLite 不支持 `ALTER TABLE ADD CONSTRAINT`**，Django 通过"建新表、拷贝数据、删除旧表、重命名"实现约束追加，因此 `0001` 在空库上会**重建表 35 次**（45 个 `CREATE TABLE` 减去 10 个首次建表）。`schema.sql` 将 `CHECK` 直接写入 `CREATE TABLE`，一次建表完成；**两条路径的最终约束一致**。

### 3.2 运行与调试

| 命令 | 用途 | 使用场景 |
| --- | --- | --- |
| `python manage.py runserver` | 启动开发服务器，默认 `http://127.0.0.1:8000/` | 本地联调；前端开发服务器 `5173` **已在 CORS 白名单内**。需其他设备访问时使用 `runserver 0.0.0.0:8000` 并配置 `DJANGO_ALLOWED_HOSTS` |
| `python manage.py shell` | 进入已加载模型与设置的交互终端 | 临时查询、构造演示数据 |
| `python manage.py shell -c "<代码>"` | 执行单行脚本后退出 | 脚本化验证，例如读取连接参数 |
| `python manage.py test errand.tests -v 2` | 运行单元与接口测试 | 提交前回归；`errand/tests/__init__.py` 必须存在，测试库为文件型 `test_concurrency.sqlite3` |
| `python manage.py diffsettings` | 输出当前配置与 Django 默认值的差异 | 核对 `AUTH_USER_MODEL`、`DATABASES['OPTIONS']`、`REST_FRAMEWORK` **是否生效** |
| `python manage.py inspectdb errand_user errand_task` | 由现有数据库反向生成模型代码 | 核对 `schema.sql` 与 `models.py` 的**列名、类型、可空性** |
| `python manage.py dbshell` | 打开数据库命令行 | **需要 `sqlite3.exe` 在 PATH 中**；本机未安装，使用下方替代命令 |

`dbshell` 的替代方式（读取同一数据库文件）：

```powershell
python -c "import sqlite3;c=sqlite3.connect('db.sqlite3');print(c.execute('SELECT name FROM sqlite_master WHERE type=\"view\"').fetchall())"
```

### 3.3 账号与数据

| 命令 | 用途 | 使用场景 |
| --- | --- | --- |
| `python manage.py createsuperuser` | 交互式创建超级用户 | 需要调试账号时 |
| `python manage.py drf_create_token <username>` | 为指定用户签发 DRF Token 并输出 | **不经过登录接口**直接调用 API 时 |
| `python manage.py flush --no-input` | 清空全部数据，保留表结构 | 重跑种子脚本前；**会一并删除 `admin`、`platform` 等账号** |
| `python manage.py dumpdata errand --indent 2 -o seed.json` | 导出数据为 JSON 快照 | 演示前备份或提交样本数据 |
| `python manage.py loaddata seed.json` | 由 JSON 快照恢复数据 | 恢复备份；**建议先执行 `flush`** |

其余 Django 内置命令（`startapp`、`startproject`、`compilemessages`、`makemessages`、`createcachetable`、`sendtestemail`、`testserver`、`generateschema`、`squashmigrations`、`sqlsequencereset`、`optimizemigration`、`clearsessions`、`remove_stale_contenttypes`）**在本模块不使用**。

## 4. 典型操作序列

**修改模型后**：

```powershell
cd backend
python manage.py makemigrations errand
python manage.py sqlmigrate errand 0002      # 核对生成的 SQL
python manage.py migrate
python manage.py showmigrations errand
python manage.py check
```

**首次建库（两种方式择一）**：

```powershell
# 方式一：Django 迁移（推荐）
python manage.py migrate

# 方式二：手写 DDL（用于对照或脱离 Django 建库）
python -c "import sqlite3,pathlib;c=sqlite3.connect('db.sqlite3');c.executescript(pathlib.Path('scripts/schema.sql').read_text(encoding='utf-8'))"
python manage.py migrate --fake-initial
```

## 5. 对外接口约定

| 项 | 约定 |
| --- | --- |
| 鉴权 | **`TokenAuthentication` + `IsAuthenticated`**；请求头 `Authorization: Token <key>` |
| 分页 | **`errand.utils.StandardPagination`**：默认 20 条，上限 50，参数名 `page_size` |
| 错误 | 抛出 `BusinessError(code, message, fields?)`，由 **`errand.utils.api_exception_handler`** 渲染为 `{code, message, fields?}` |
| 列表查询 | 使用 `errand/selectors/task.py` 的 `board_page`、`recommend_for_runner`、`my_tasks`、`status_consistency`，返回**可直接序列化的字典** |
| 金额与时间 | 接口出入参使用**整数分与 ISO 8601 时间**；写库时为**整数分与 UTC `datetime`** |

**字段与约束不得随意变更。** 确需新增列时，须同时更新 `scripts/schema.sql`、`models.py` 并新增迁移。

## 6. 验收方式

| 任务 | 验证方式 | 预期结果 |
| --- | --- | --- |
| A01–A08 | 空库执行 `scripts/schema.sql`，随后逐项插入合法与非法数据 | 合法数据写入成功；非法数据返回对应 **`CHECK constraint failed`** 或 **`FOREIGN KEY constraint failed`** |
| A09 | 查询 `sqlite_master` 中 `errand%` 的索引 | 8 张业务表共 **18 个索引**；**`PRAGMA integrity_check` 返回 `ok`** |
| A10 | 查询两个视图；对视图执行写操作 | 数值与手工聚合一致；写操作报 **`cannot modify ... because it is a view`** |
| A11 | `makemigrations --check --dry-run`、`check` | **`No changes detected`**；**`0 issues`** |
| A12 | `migrate`、`showmigrations errand`；回滚 `0002` 后重新应用 | 迁移全部应用；**回滚后视图消失，重新应用后恢复** |
| A13 | `check`；读取连接的 `PRAGMA` | `0 issues`；**`journal_mode=wal`、`synchronous=1`、`foreign_keys=1`、`busy_timeout=20000`** |
| A14 | 调用四个 selector 函数 | 返回 **`{count, page, page_size, results}`** 结构；`status_consistency()` 在数据一致时返回**空列表** |
| A15 | 查阅 `docs/数据字典.md` | 含 **18 个索引**的说明与 Q1/Q2/Q3 的**执行计划原文** |

读取连接参数（**须通过 Django 连接**：`PRAGMA` 为连接级设置，用原生连接读取会得到默认值）：

```powershell
python manage.py shell -c "from django.db import connection as c; cur=c.cursor(); [ (cur.execute('PRAGMA '+p), print(p, cur.fetchone()[0])) for p in ('journal_mode','synchronous','foreign_keys','busy_timeout') ]"
```

## 7. 已知限制

1. **单个状态值须写作 `status = ?`**。SQLite 不会用 `IN` 匹配 `WHERE status='open'` 的部分索引，`board_page` 已在状态列表长度为 1 时改用等值比较。
2. **并发测试须使用文件型测试库**。`settings.py` 中 `TEST.NAME` 已指向 `test_concurrency.sqlite3`，默认内存库会使各线程持有独立数据库，无法复现竞态。
3. **`errand/tests/__init__.py` 不可缺失**。缺少该文件时 `unittest` 无法定位测试包，将抛出 `TypeError: expected str, bytes or os.PathLike object, not NoneType`。
4. **`errand_user.role` 仅接受 `member` 与 `admin`**。平台账户使用 `role='admin'` 且 `is_active=False`。
5. **版本固定为 Django 5.1.15 与 DRF 3.16.1**。DRF 3.18 与 Django 5.1 无法共存。
6. `0001_initial.py` 由 Django 6.0.2 生成，已在 5.1.15 上完整验证（`migrate`、`check`、`makemigrations --check` 均通过），**无需重新生成**。

## 8. 验证记录

| 项 | 结果 |
| --- | --- |
| 环境 | Python 3.12.9、Django 5.1.15、DRF 3.16.1、SQLite 3.45.3 |
| `schema.sql` 空库执行 | **8 表、2 视图、18 索引**、**`integrity_check = ok`** |
| 约束用例 | A01–A08 共 **124 项**（20/21/8/12/16/18/14/15），结果与预期一致 |
| 模型与迁移一致性 | **`makemigrations --check` → `No changes detected`**；**`check` → `0 issues`** |
| ORM 建库与 DDL 建库比对 | 表集合**一致**、逐表列集合**一致**、逐表索引名**一致** |
| 迁移 | 空库 `migrate` 通过；**`0002` 回滚后视图消失，重新应用后恢复** |
| 查询性能 | 500 单样本下 Q1、Q2、Q3 均**命中预期索引**，耗时**均低于 1 毫秒**，详见 `docs/数据字典.md` |
