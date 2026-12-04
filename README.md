<!-- README-I18N:START -->
**English** | [简体中文](./README.zh.md)
<!-- README-I18N:END -->

# Campus Errand Platform

A full-stack campus errand application built on SQLite: publish an order → runners bid → the requester picks a runner → the order advances through its states → the requester confirms receipt and funds are settled → review and dispute arbitration. Money is held in escrow end to end, and the ledger stays reconcilable.

- Backend: Django 5.1 + DRF — 8 tables / 2 views / 18 indexes, 20 endpoints
- Frontend: React 18 + Vite + Tailwind (all 7 pages implemented) plus a standalone mock-data demo
- Data: reproducible seed data, 12 reporting queries, benchmark and integrity-check scripts

## Features

| Area | Implemented |
| --- | --- |
| Account | Register, log in, log out, current user (token auth) |
| Board | Filter by category / urgency / keyword, four sort orders (latest, reward, deadline, value), pagination; recommendation feed for runners |
| Orders | Publish (with print pricing), detail page (info / bids / timeline), my orders (posted / accepted), cancel an open order (escrow refunded in full), advance status (purchasing → delivering) |
| Bids | Place a bid, list bids, requester selects a runner (only one succeeds under concurrency) |
| Money | Escrow on publish, settlement on receipt confirmation (runner payout + 10% platform commission), refunds, top-up, transaction list, wallet summary |
| Reviews | Rate the runner after completion (stars / tags / comment; one review per order) |
| Disputes | Either party opens a dispute; an admin resolves it (refund / release / reject) |
| Admin | Four KPIs, daily trend, category breakdown, dispute queue |

## Directory Structure

```
campus-errand-platform/
├── backend/                        Backend (Django)
│   ├── campus_errand/              Project settings: settings.py, urls.py, wsgi.py
│   ├── errand/
│   │   ├── models.py               8 models, 34 CHECK constraints, 11 indexes, generated column
│   │   ├── migrations/             0001 creates tables and constraints, 0002 creates the two views
│   │   ├── serializers/            user / task / bid / operations request and response shapes
│   │   ├── services/               orders, bids, wallet, reviews, disputes, expired orders
│   │   ├── selectors/              task board, recommendation feed, my tasks, dashboard metrics
│   │   ├── views/                  accounts / orders / bids / ops
│   │   ├── management/commands/    seed_demo, close_expired_tasks
│   │   ├── tests/                  15 test modules (including concurrency and ledger tests)
│   │   └── utils.py                BusinessError, pagination, exception handler
│   ├── scripts/                    schema.sql, seed generator, report SQL, benchmark, integrity check
│   ├── requirements.txt
│   └── manage.py
├── frontend/                       Production frontend (React Router + Tailwind, real API)
│   ├── src/pages/                  login, board, create, detail, my tasks, wallet, admin (7 pages)
│   ├── src/components/             shared components, order components, admin charts
│   ├── src/{contexts,hooks,services,utils}/
│   ├── harness/                    acceptance harness (jsdom mounts the real App and runs the full flow)
│   └── vite.config.ts              proxies /api to 127.0.0.1:8000
├── demo/                           Standalone demo frontend (hash routing + built-in mock data, no backend needed)
├── docs/                           design document, data dictionary, ER diagram, module handover notes, transaction review
├── verification/                   acceptance evidence and reproduction instructions
└── README.md                       English entry (Chinese version: README.zh.md)
```

## Dependencies

| Layer | Dependency | Version |
| --- | --- | --- |
| Runtime | Python | 3.12 |
| Database | SQLite | 3.45 (bundled with Python, nothing to install) |
| Backend | Django | 5.1.15 |
| | djangorestframework | 3.16.1 (3.18 is incompatible with Django 5.1) |
| | django-cors-headers | 4.9.0 |
| | Faker | >= 30 (used by the seed script only) |
| Frontend | Node.js / npm | >= 18 |
| | react, react-dom | 18.3 |
| | react-router-dom | 6.26 |
| | vite | 5.4 |
| | tailwindcss | 3.4 |
| | jsdom | used by `npm run verify` only (devDependency) |

Python dependencies are declared in `backend/requirements.txt`; frontend dependencies in `frontend/package.json`. The two are installed independently. The commands below assume `python` already points at a Python 3.12 environment.

## Getting Started

Run the commands below from the repository root `campus-errand-platform/`, in order.

### 1. Backend setup

```powershell
cd backend
python -m pip install -r requirements.txt
python manage.py migrate                # creates 8 tables, 2 views, 18 indexes
```

Expected output: `Applying errand.0001_initial... OK` and `Applying errand.0002_views_indexes... OK`, plus a generated `db.sqlite3` under `backend/`.

### 2. Seed data

```powershell
python manage.py seed_demo
```

By default this seeds relative to the current UTC date: 40 users, 500 orders (120 of them print orders), together with order items, bids, status logs, wallet transactions, reviews and disputes.

Optional flags:

| Flag | Effect |
| --- | --- |
| `--as-of 2026-11-30` | Seed relative to the given UTC date, so results are reproducible |
| `--reset` | Clear existing business data before seeding (use when re-seeding) |

### 3. Start the backend

```powershell
python manage.py runserver 127.0.0.1:8000
```

Serves `http://127.0.0.1:8000/`; all endpoints live under `/api/`.

### 4. Install frontend dependencies

Open a second terminal and return to the repository root:

```powershell
cd frontend
npm install
```

### 5. Start the frontend

```powershell
npm run dev
```

Open `http://127.0.0.1:5173/`. `vite.config.ts` proxies `/api` to `127.0.0.1:8000`, so **the backend must be running first**; otherwise every request on the page fails.

### Optional: standalone demo frontend (mock data)

`demo/` is a second frontend that runs on built-in mock data and needs no backend:

```powershell
cd demo
npm install
npm run dev        # http://127.0.0.1:5173/campus-errand/  note the path prefix
```

See [demo/README.md](demo/README.md) for details.

## Demo Accounts

| Account | Password | Role |
| --- | --- | --- |
| `student01` | `123456` | Requester |
| `runner01` / `runner02` / `runner03` | `123456` | Approved runners |
| `admin` | `admin123` | Administrator (dispute arbitration, operations dashboard) |
| `platform` | cannot log in | Platform account, receives commission only |

## Verification and Data Scripts

```powershell
cd backend
python manage.py check                              # system checks
python manage.py makemigrations --check --dry-run   # models match migrations?
python manage.py test errand.tests                  # automated tests
python -m scripts.check_integrity db.sqlite3        # five integrity checks
python -m scripts.benchmark_queries db.sqlite3      # Q1–Q8 query timings
python -m sqlite3 db.sqlite3                        # inspect the database from the CLI
```

Frontend:

```powershell
cd frontend
npm run typecheck      # tsc --noEmit
npm run verify         # jsdom mounts the real App and drives the full flow against port 8000
npm run build          # production build
```

Reporting SQL lives in `backend/scripts/report_queries.sql` (R01–R12) and can be executed directly in the SQLite CLI.

## Documentation

| Document | Contents |
| --- | --- |
| [Design document](docs/Campus_errand_platform_开发方案.md) | Requirements, architecture, database design, API contracts, evaluation plan |
| [Data dictionary](docs/数据字典.md) | The 18 indexes and measured `EXPLAIN QUERY PLAN` records for Q1–Q3 |
| [ER diagram](docs/ER图.png) | Relationship diagram of the 8 tables (source: `docs/ER图.mmd`) |
| [Data layer handover](docs/任务A数据层交接说明.md) | Schema, constraints, key commands and acceptance checks |
| [API handover](docs/任务C接口交接.md) | Request/response shapes and error codes for the 12 endpoints |
| [Wallet API notes](docs/F23-F25-wallet-api.md) | Conventions and limits for wallet summary, transactions and top-up |
| [Transaction review](docs/事务评审记录.md) | Money-flow audit of order escrow, runner selection, settlement, cancellation and arbitration |
| [Frontend handover](docs/任务E交接说明.md) | Page structure, state flow and known limitations |
| [Acceptance checklist](docs/验收自检清单.md) | Item-by-item acceptance results |
