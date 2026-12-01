# Campus Errand Platform

## 建立演示库

在项目根目录建立 Python 3.12 虚拟环境并安装 `backend/requirements.txt`。在 `backend` 目录中执行下面的命令，将迁移、种子数据和验证指向同一个 `demo.sqlite3`。

```powershell
$env:DJANGO_DB_PATH = Join-Path (Get-Location) 'demo.sqlite3'
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py seed_demo
..\.venv\Scripts\python.exe -m scripts.check_integrity demo.sqlite3
..\.venv\Scripts\python.exe -m scripts.benchmark_queries demo.sqlite3
```

`seed_demo` 默认使用当天的 UTC 日期。指定 `--as-of YYYY-MM-DD` 可以复现同一个日期的数据。重建已有演示库时加 `--reset`，它会替换该库现有的业务数据。

演示学生 `student01` 和跑腿员 `runner01`、`runner02`、`runner03` 使用密码 `123456`，管理员 `admin` 使用 `admin123`。

- [报表 SQL](backend/scripts/report_queries.sql)
- [数据字典](docs/数据字典.md) · [ER 图](docs/ER图.png)
- [开发方案与实测（§6）](docs/Campus_errand_platform_开发方案.md#6-evaluation-and-results)
