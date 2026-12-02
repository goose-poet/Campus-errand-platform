"""C16 helper contracts shared by the task selectors and transactional services."""
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from django.db import OperationalError, transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone as django_timezone

from errand.models import Task, TaskLog, User
from errand.utils import escape_like, log_event, paginate, parse_datetime, retry_on_locked


class SelectorHelperTests(SimpleTestCase):
    def test_pagination_defaults_and_bounds(self):
        self.assertEqual(paginate(None, 'invalid'), (1, 20))
        self.assertEqual(paginate('-3', '100'), (1, 50))
        self.assertEqual(paginate('12', '0'), (12, 1))

    def test_datetime_preserves_utc_and_iso_precision(self):
        utc = datetime(2026, 12, 2, 3, 45, 1, 123456, tzinfo=timezone.utc)
        self.assertIsNone(parse_datetime(None))
        self.assertIsNone(parse_datetime(''))
        self.assertEqual(parse_datetime(utc.replace(tzinfo=None)), utc)
        self.assertEqual(parse_datetime('2026-12-02 03:45:01.123456'), utc)
        self.assertEqual(parse_datetime('2026-12-02T11:45:01.123456+08:00'), utc)

    def test_escape_like_handles_existing_escape_characters(self):
        self.assertEqual(escape_like(r'50%_A\B'), r'50\%\_A\\B')

    def test_wrapped_sqlite_lock_retries_after_the_transaction_exits(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / 'lock.db'
            holder = sqlite3.connect(db, timeout=0)
            writer = sqlite3.connect(db, timeout=0)
            try:
                holder.execute('CREATE TABLE events (id INTEGER PRIMARY KEY)')
                holder.execute('BEGIN IMMEDIATE')
                delays = []

                def write():
                    try:
                        with writer:
                            return writer.execute('INSERT INTO events VALUES (1)').rowcount
                    except sqlite3.OperationalError as exc:
                        raise OperationalError(*exc.args) from exc

                def release(delay):
                    self.assertFalse(writer.in_transaction)
                    delays.append(delay)
                    holder.commit()

                self.assertEqual(retry_on_locked(write, wait=release), 1)
                self.assertEqual(delays, [0.05])
                self.assertEqual(holder.execute('SELECT id FROM events').fetchall(), [(1,)])
            finally:
                writer.close()
                holder.close()


class LogEventTests(TestCase):
    def test_log_is_part_of_the_callers_transaction(self):
        user = User.objects.create(username='log-test', email='log-test@example.org')
        task = Task.objects.create(requester=user, title='取书', category='other',
                                   pickup_location='A', dropoff_location='B', reward_cents=200,
                                   deadline=django_timezone.now() + timedelta(hours=1))
        created = log_event(task.pk, user, None, 'open')
        with self.assertRaises(RuntimeError), transaction.atomic():
            log_event(task.pk, user, 'open', 'cancelled', note='撤销')
            raise RuntimeError('roll back order cancellation')
        self.assertEqual(list(TaskLog.objects.filter(task=task).values_list(
            'pk', 'actor_id', 'from_status', 'to_status', 'note'
        )), [(created.pk, user.pk, None, 'open', None)])
