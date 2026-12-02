import sqlite3
import tempfile
import unittest
from pathlib import Path
from time import sleep

from errand.utils import retry_on_locked


class SQLiteRetryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "lock.sqlite3"
        self.holder = sqlite3.connect(path, timeout=0)
        self.writer = sqlite3.connect(path, timeout=0, isolation_level="IMMEDIATE")
        self.addCleanup(self.holder.close)
        self.addCleanup(self.writer.close)
        self.holder.execute("PRAGMA journal_mode=WAL")
        self.holder.execute("CREATE TABLE events (id INTEGER PRIMARY KEY)")
        self.attempts = 0

    def write_event(self):
        self.attempts += 1
        with self.writer:
            return self.writer.execute("INSERT INTO events VALUES (1)").rowcount

    def test_no_contention_never_waits(self):
        self.assertEqual(retry_on_locked(self.write_event, wait=self.fail), 1)
        self.assertEqual(self.attempts, 1)

    def test_writer_succeeds_once_after_release(self):
        self.holder.execute("BEGIN IMMEDIATE")
        delays = []

        def release_after_backoff(delay):
            delays.append(delay)
            self.assertFalse(self.writer.in_transaction)
            sleep(delay)
            self.holder.commit()

        self.assertEqual(retry_on_locked(self.write_event, wait=release_after_backoff), 1)
        self.assertEqual(delays, [0.05])
        self.assertEqual(self.attempts, 2)
        self.assertEqual(self.holder.execute("SELECT id FROM events").fetchall(), [(1,)])

    def test_exhaustion_preserves_lock_error_and_leaves_no_write(self):
        self.holder.execute("BEGIN IMMEDIATE")
        delays = []

        def wait(delay):
            delays.append(delay)
            sleep(delay)

        with self.assertRaises(sqlite3.OperationalError) as caught:
            retry_on_locked(self.write_event, wait=wait)
        self.assertEqual(caught.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY)
        self.assertEqual(delays, [0.05, 0.1, 0.2, 0.4])
        self.assertEqual(self.attempts, 5)
        self.assertFalse(self.writer.in_transaction)
        self.assertEqual(self.holder.execute("SELECT COUNT(*) FROM events").fetchone(), (0,))

    def test_non_lock_errors_are_not_retried(self):
        self.write_event()
        with self.assertRaises(sqlite3.IntegrityError):
            retry_on_locked(self.write_event, wait=self.fail)
        with self.assertRaises(sqlite3.OperationalError):
            retry_on_locked(lambda: self.writer.execute("SELECT * FROM missing"), wait=self.fail)
        def invalid_order():
            raise ValueError("database is locked")
        with self.assertRaises(ValueError):
            retry_on_locked(invalid_order, wait=self.fail)
