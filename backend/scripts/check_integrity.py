import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from errand.selectors.metrics import LEDGER_BALANCE_SQL, STATUS_CONSISTENCY_SQL, WALLET_RECONCILE_SQL

CHECKS = (
    ("Q5 wallet reconciliation", WALLET_RECONCILE_SQL, []),
    ("Q5b ledger conservation", LEDGER_BALANCE_SQL, [(0,)]),
    ("Q6 task status consistency", STATUS_CONSISTENCY_SQL, []),
    ("SQLite integrity_check", "PRAGMA integrity_check", [("ok",)]),
    ("SQLite foreign_key_check", "PRAGMA foreign_key_check", []),
)


def main():
    parser = argparse.ArgumentParser(description="Check an existing SQLite database without writing to it.")
    parser.add_argument("database", type=Path)
    args = parser.parse_args()

    passed = True
    try:
        database_uri = args.database.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(database_uri, uri=True)) as connection:
            connection.execute("BEGIN")
            for name, query, expected in CHECKS:
                rows = connection.execute(query).fetchall()
                if rows == expected:
                    print(f"PASS {name}")
                else:
                    passed = False
                    print(f"FAIL {name} ({len(rows)} rows): {rows[:5]}")
    except sqlite3.Error as error:
        print(f"FAIL database check: {error}", file=sys.stderr)
        return 1

    if passed:
        print("PASS all five integrity checks")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
