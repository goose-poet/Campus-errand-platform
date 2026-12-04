<!-- README-I18N:START -->
[English](./README.md) | **简体中文**
<!-- README-I18N:END -->

# Campus Errand Platform · 校园跑腿平台

一个围绕 SQLite 构建的全栈校园跑腿应用：发布订单 → 跑腿员投标 → 选中接单 → 状态推进 → 确认收货分账 → 评价与纠纷裁决，资金全程托管，账本可对账。

- 后端：Django 5.1 + DRF，8 张表 / 2 个视图 / 18 个索引，20 个接口
- 前端：React 18 + Vite + Tailwind（正式版，7 个页面全部实现）与一套独立演示版（mock 数据）
- 数据：可复现种子数据、12 条报表 SQL、查询基准与完整性检查脚本

## 功能

| 模块 | 已实现 |
| --- | --- |
| 账号 | 注册、登录、登出、当前用户（Token 鉴权） |
| 广场 | 分类 / 紧急度 / 关键词筛选，最新 / 悬赏 / 截止 / 性价比四种排序，分页；跑腿员另有推荐流 |
| 订单 | 发布（含文印计价）、详情（信息 / 投标 / 时间线）、我的订单（我发布的 / 我接的）、取消订单（托管全额退回）、状态推进（购买中 → 配送中） |
| 投标 | 投标、投标列表、发布者选中接单（并发下只有一人成功） |
| 资金 | 下单冻结、确认收货分账（跑腿员净得 + 平台 10% 佣金）、取消退款、充值、流水、余额汇总 |
| 评价 | 完成后评价跑腿员（评分 / 标签 / 评论，同一单不能重复评价） |
| 纠纷 | 订单双方发起申诉，管理员裁决（退款 / 放款 / 驳回） |
| 后台 | 4 项 KPI、日单量趋势、分类分布、纠纷队列 |

## 目录结构

```
campus-errand-platform/
├── backend/                        后端（Django）
│   ├── campus_errand/              项目配置：settings.py、urls.py、wsgi.py
│   ├── errand/
│   │   ├── models.py               8 个 Model、34 个 CHECK、11 个索引、生成列
│   │   ├── migrations/             0001 建表与约束、0002 建两个视图
│   │   ├── serializers/            user / task / bid / operations 出入参
│   │   ├── services/               订单、投标、钱包、评价、申诉、过期单
│   │   ├── selectors/              广场、推荐流、我的订单、报表指标
│   │   ├── views/                  accounts / orders / bids / ops
│   │   ├── management/commands/    seed_demo、close_expired_tasks
│   │   ├── tests/                  15 个测试模块（含并发与账本测试）
│   │   └── utils.py                BusinessError、分页、异常处理器
│   ├── scripts/                    schema.sql、种子生成、报表 SQL、基准、完整性检查
│   ├── requirements.txt
│   └── manage.py
├── frontend/                       正式前端（React Router + Tailwind，接真实 API）
│   ├── src/pages/                  登录、广场、发布、详情、我的、钱包、管理端（7 页）
│   ├── src/components/             通用组件、订单组件、管理端图表
│   ├── src/{contexts,hooks,services,utils}/
│   ├── harness/                    验收脚本（jsdom 挂载真实 App，跑完整流程）
│   └── vite.config.ts              /api 代理到 127.0.0.1:8000
├── demo/                           独立演示前端（hash 路由 + 内置 mock 数据，不依赖后端）
├── docs/                           开发方案、数据字典、ER 图、各模块交接说明、事务评审
├── verification/                   验收证据与复现说明
└── README.md                       英文版入口（中文版见 README.zh.md）
```

## 依赖项

| 层 | 依赖 | 版本 |
| --- | --- | --- |
| 运行时 | Python | 3.12 |
| 数据库 | SQLite | 3.45（Python 自带，无需单独安装） |
| 后端 | Django | 5.1.15 |
| | djangorestframework | 3.16.1（3.18 与 Django 5.1 不兼容） |
| | django-cors-headers | 4.9.0 |
| | Faker | >= 30（仅种子脚本使用） |
| 前端 | Node.js / npm | >= 18 |
| | react、react-dom | 18.3 |
| | react-router-dom | 6.26 |
| | vite | 5.4 |
| | tailwindcss | 3.4 |
| | jsdom | 仅 `npm run verify` 使用（devDependency） |

Python 依赖写在 `backend/requirements.txt`，前端依赖写在 `frontend/package.json`，各自独立安装。以下命令默认 `python` 指向 Python 3.12 环境。

## 运行方式

以下命令在仓库根目录 `campus-errand-platform/` 下开始，按顺序执行。

### 1. 后端初始化

```powershell
cd backend
python -m pip install -r requirements.txt
python manage.py migrate                # 建 8 张表、2 个视图、18 个索引
```

预期输出：`Applying errand.0001_initial... OK`、`Applying errand.0002_views_indexes... OK`，并在 `backend/` 下生成 `db.sqlite3`。

### 2. 填充数据

```powershell
python manage.py seed_demo
```

默认以当天 UTC 日期为基准，生成 40 个用户、500 条订单（含 120 张文印单），以及对应的明细、投标、状态日志、钱包流水、评价与纠纷。

可选参数：

| 参数 | 作用 |
| --- | --- |
| `--as-of 2026-11-30` | 以指定 UTC 日期为基准，保证数据可复现 |
| `--reset` | 先清空业务数据再重建（重复灌数据时使用） |

### 3. 启动后端

```powershell
python manage.py runserver 127.0.0.1:8000
```

服务地址 `http://127.0.0.1:8000/`，接口前缀 `/api/`。

### 4. 前端安装依赖

另开一个终端，回到仓库根目录：

```powershell
cd frontend
npm install
```

### 5. 启动前端

```powershell
npm run dev
```

访问 `http://127.0.0.1:5173/`。`vite.config.ts` 已把 `/api` 代理到 `127.0.0.1:8000`，因此**后端需先启动**，否则页面接口全部失败。

### 可选：独立演示前端（mock 数据）

`demo/` 是另一套前端，使用内置假数据，不依赖后端：

```powershell
cd demo
npm install
npm run dev        # http://127.0.0.1:5173/campus-errand/  注意路径前缀
```

详见 [demo/README.md](demo/README.md)。

## 演示账号

| 账号 | 密码 | 角色 |
| --- | --- | --- |
| `student01` | `123456` | 需求方 |
| `runner01` / `runner02` / `runner03` | `123456` | 已认证跑腿员 |
| `admin` | `admin123` | 管理员（纠纷裁决、运营统计） |
| `platform` | 不可登录 | 平台账户，仅接收佣金 |

## 验证与数据脚本

```powershell
cd backend
python manage.py check                              # 系统检查
python manage.py makemigrations --check --dry-run   # 模型与迁移是否一致
python manage.py test errand.tests                  # 自动化测试
python -m scripts.check_integrity db.sqlite3        # 五项完整性检查
python -m scripts.benchmark_queries db.sqlite3      # Q1–Q8 查询耗时
python -m sqlite3 db.sqlite3                        # 命令行查看数据库
```

前端：

```powershell
cd frontend
npm run typecheck      # tsc --noEmit
npm run verify         # jsdom 挂载真实 App，连 8000 跑完整流程（需先 seed 并启动后端）
npm run build          # 生产构建
```

报表 SQL 见 `backend/scripts/report_queries.sql`（R01–R12），可直接在 SQLite 命令行执行。

## 文档

| 文档 | 内容 |
| --- | --- |
| [开发方案](docs/Campus_errand_platform_开发方案.md) | 需求、架构、数据库设计、接口契约、评估方法 |
| [数据字典](docs/数据字典.md) | 18 个索引说明与 Q1–Q3 的 `EXPLAIN QUERY PLAN` 实测记录 |
| [ER 图](docs/ER图.png) | 8 张表的关系图（源码见 `docs/ER图.mmd`） |
| [数据层交接说明](docs/任务A数据层交接说明.md) | 表结构、约束、关键命令与验收方式 |
| [接口交接说明](docs/任务C接口交接.md) | 12 个接口的请求/响应与错误码 |
| [钱包接口说明](docs/F23-F25-wallet-api.md) | 钱包汇总、流水与充值的约定和限额 |
| [事务评审记录](docs/事务评审记录.md) | 下单冻结、选中接单、确认收货分账与取消、裁决的资金流核对结果 |
| [前端交接说明](docs/任务E交接说明.md) | 页面结构、状态流转与已知限制 |
| [验收自检清单](docs/验收自检清单.md) | 逐项验收结论 |
