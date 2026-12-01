import argparse
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter_ns

PERFORMANCE_INDEXES_SQL = """
SELECT indexes.name
FROM sqlite_schema AS schema
JOIN pragma_index_list(schema.tbl_name) AS indexes ON indexes.name = schema.name
WHERE schema.type = 'index' AND schema.tbl_name GLOB 'errand_*'
  AND schema.tbl_name NOT IN ('errand_user_groups', 'errand_user_user_permissions')
  AND indexes.origin = 'c' AND indexes.[unique] = 0
ORDER BY indexes.name
"""


def _capture_queries(connection):
    from errand.models import User
    from errand.selectors import metrics, task

    student = User.objects.get(username='student01')
    runner = User.objects.get(username='runner01')
    selectors = {
        'Q1': lambda: task.board_page({'status': 'open', 'category': 'food', 'sort': 'deadline'}),
        'Q2': lambda: task.recommend_for_runner(runner),
        'Q3': lambda: task.my_tasks(student, role='requester'),
        'Q4': metrics.daily_metrics,
        'Q5': metrics.wallet_reconcile,
        'Q6': task.status_consistency,
        'Q7': metrics.runner_rank,
        'Q8': metrics.category_fulfilment,
    }
    queries = {}
    for name, selector in selectors.items():
        statements = []

        def record(execute, sql, params, many, context):
            statements.append((sql.replace('%s', '?'), params or ()))
            return execute(sql, params, many, context)

        with connection.execute_wrapper(record):
            selector()
        queries[name] = statements
    return queries


def _measure(connection, statements):
    plans = []
    for index, (sql, params) in enumerate(statements, 1):
        details = [row[3].replace('|', '\\|') for row in connection.execute('EXPLAIN QUERY PLAN ' + sql, params)]
        plans.append(f'{index}. ' + ', '.join(details) if len(statements) > 1 else ', '.join(details))
    elapsed = []
    for _ in range(5):
        started = perf_counter_ns()
        for sql, params in statements:
            connection.execute(sql, params).fetchall()
        elapsed.append((perf_counter_ns() - started) / 1_000_000)
    return median(elapsed), max(elapsed), '<br>'.join(plans)


def main():
    parser = argparse.ArgumentParser(description="Benchmark Q1–Q8 on in-memory copies of a seeded SQLite database.")
    parser.add_argument("database", type=Path)
    args = parser.parse_args()

    import django
    from django.core.exceptions import ObjectDoesNotExist
    from django.db import DatabaseError, connection

    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_errand.settings')
    django.setup()
    connection.settings_dict['NAME'] = ':memory:'
    database_uri = args.database.resolve().as_uri() + "?mode=ro"
    try:
        with (
            closing(sqlite3.connect(database_uri, uri=True)) as source,
            closing(sqlite3.connect(":memory:")) as baseline,
        ):
            connection.ensure_connection()
            indexed = connection.connection
            source.backup(indexed)
            indexed.execute('ANALYZE')
            indexed.backup(baseline)
            names = [name for (name,) in baseline.execute(PERFORMANCE_INDEXES_SQL)]
            if not names:
                print("FAIL no explicit non-unique errand indexes to compare", file=sys.stderr)
                return 1
            for name in names:
                quoted_name = '"' + name.replace('"', '""') + '"'
                baseline.execute(f"DROP INDEX {quoted_name}")
            baseline.execute('ANALYZE')

            rows = []
            for name, statements in _capture_queries(connection).items():
                baseline_ms, _, baseline_plan = _measure(baseline, statements)
                indexed_ms, indexed_p95, indexed_plan = _measure(indexed, statements)
                rows.append(f"| {name} | {baseline_ms:.3f} | {indexed_ms:.3f} | {indexed_p95:.3f} | {baseline_plan} | {indexed_plan} |")
    except ObjectDoesNotExist:
        print('FAIL run seed_demo first to create the demo accounts', file=sys.stderr)
        return 1
    except (sqlite3.Error, DatabaseError) as error:
        print(f"FAIL benchmark: {error}", file=sys.stderr)
        return 1

    print("SQLite in-memory copies. Five runs per case. P95 is the nearest-rank estimate.")
    print("Removed performance indexes: " + ", ".join(names))
    print("\n| Query | Baseline median (ms) | Indexed median (ms) | Indexed P95 (ms) | Baseline plan | Indexed plan |")
    print("|---|---:|---:|---:|---|---|")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
