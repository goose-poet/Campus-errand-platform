"""F09/F11 with token authentication, real HTTP and file-backed SQLite."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.db import IntegrityError, connection
from django.test import LiveServerTestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from errand.models import Bid, Task, TaskItem, TaskLog, User, WalletTx
from errand.services.order_service import create_task
from errand.services.wallet_service import escrow_outstanding
from .test_bid_http import request


class OrderHTTPTests(LiveServerTestCase):
    def setUp(self):
        self.owner = User.objects.create(username='owner', email='owner@example.org', balance_cents=5000)
        self.other = User.objects.create(username='other', email='other@example.org')
        self.token = Token.objects.create(user=self.owner).key
        self.other_token = Token.objects.create(user=self.other).key
        self.payload = dict(title='领取午餐', category='food', pickup_location='食堂',
                            dropoff_location='宿舍', deadline=(timezone.now()+timedelta(hours=2)).isoformat(),
                            reward_cents=500, est_cost_cents=3000, contact_phone='12345678',
                            items=[dict(item_name='饭盒', quantity=2, unit_price_cents=700)])

    def create(self, **changes):
        return request(self.live_server_url, 'POST', '/api/tasks/', self.token, self.payload | changes)

    def cancel(self, task_id, token=None, **changes):
        return request(self.live_server_url, 'POST', f'/api/tasks/{task_id}/cancel/',
                       token or self.token, {'reason': '改为自取', **changes})

    def balance(self):
        self.owner.refresh_from_db()
        return self.owner.balance_cents

    def assert_counts(self, tasks, items, txs, logs):
        models = (Task, TaskItem, WalletTx, TaskLog)
        self.assertEqual(tuple(model.objects.count() for model in models), (tasks, items, txs, logs))

    def test_ordinary_creation_and_owner_cancellation(self):
        status, detail = self.create()
        self.assertEqual(status, 201, detail)
        task = Task.objects.get(pk=detail['id'])
        self.assertEqual((task.requester_id, task.status, detail['wallet_balance_cents'], self.balance()),
                         (self.owner.pk, 'open', 1500, 1500))
        self.assertEqual(detail['contact_phone'], '12345678')
        self.assertEqual(detail['items'][0]['line_total_cents'], 1400)
        self.assertEqual(escrow_outstanding(task), 3500)
        self.assert_counts(1, 1, 1, 1)
        bid = Bid.objects.create(task=task, runner=self.other, quoted_fee_cents=450, eta_minutes=10)
        status, denied = self.cancel(task.pk, self.other_token)
        self.assertEqual((status, denied.get('code')), (403, 'FORBIDDEN'))
        self.assert_counts(1, 1, 1, 1)
        self.assertEqual(self.balance(), 1500)
        status, done = self.cancel(task.pk)
        self.assertEqual(status, 200, done)
        task.refresh_from_db()
        bid.refresh_from_db()
        self.assertEqual((task.status, task.version, done['refund_cents'], self.balance()),
                         ('cancelled', 1, 3500, 5000))
        self.assertIsNotNone(task.cancelled_at)
        self.assertEqual(task.cancel_reason, '改为自取')
        self.assertEqual(bid.status, 'rejected')
        self.assertEqual(escrow_outstanding(task), 0)
        self.assertEqual(list(task.logs.values_list('from_status', 'to_status', 'actor_id')),
                         [(None, 'open', self.owner.pk), ('open', 'cancelled', self.owner.pk)])
        self.assertEqual(list(task.wallet_txs.order_by('pk').values_list('kind', 'amount_cents', 'balance_after_cents')),
                         [('escrow_freeze', -3500, 1500), ('refund', 3500, 5000)])
        status, repeated = self.cancel(task.pk)
        self.assertEqual((status, repeated.get('code')), (409, 'INVALID_STATE'))
        self.assert_counts(1, 1, 2, 2)
        self.assertEqual(self.balance(), 5000)

    def test_missing_resource_and_invalid_cancellation(self):
        status, missing = self.cancel(999999)
        self.assertEqual((status, missing.get('code')), (404, 'NOT_FOUND'))
        task_id = self.create()[1]['id']
        for reason in (' ', 'x'*201, 42):
            status, invalid = self.cancel(task_id, reason=reason)
            self.assertEqual((status, invalid.get('code')), (400, 'VALIDATION_ERROR'))
        for state in ('matched', 'purchasing', 'delivering', 'disputed', 'completed', 'expired'):
            Task.objects.filter(pk=task_id).update(status=state, runner=self.other, accepted_at=timezone.now(),
                                                   completed_at=timezone.now() if state == 'completed' else None)
            status, denied = self.cancel(task_id)
            self.assertEqual((status, denied.get('code')), (409, 'INVALID_STATE'), state)
        self.assert_counts(1, 1, 1, 1)
        self.assertEqual(self.balance(), 1500)

    def test_revoked_and_missing_token_on_both_endpoints(self):
        Token.objects.filter(user=self.other).delete()
        for token in (None, self.other_token):
            for url in ('/api/tasks/', '/api/tasks/1/cancel/'):
                status, error = request(self.live_server_url, 'POST', url, token, {})
                self.assertEqual((status, error.get('code')), (401, 'UNAUTHENTICATED'))
        self.assert_counts(0, 0, 0, 0)

    def test_insufficient_balance_rolls_back_all_tables(self):
        User.objects.filter(pk=self.owner.pk).update(balance_cents=3499)
        status, error = self.create()
        self.assertEqual((status, error.get('code')), (422, 'INSUFFICIENT_BALANCE'))
        self.assert_counts(0, 0, 0, 0)
        self.assertEqual(self.balance(), 3499)

    def test_database_item_failure_rolls_back_frozen_funds_and_initial_rows(self):
        # Exercise SQLite's real quantity CHECK after the freeze succeeds.
        with self.assertRaises(IntegrityError):
            create_task(self.owner, self.payload | {'items': self.payload['items'] + [
                dict(item_name='无效数量', quantity=100, unit_price_cents=1)]})
        self.assert_counts(0, 0, 0, 0)
        self.assertEqual(self.balance(), 5000)

    def test_failed_refund_rolls_back_status(self):
        # An open order with no matching escrow cannot produce a refund.
        fields = {k: v for k, v in self.payload.items() if k != 'items'}
        task = Task.objects.create(requester=self.owner, **fields)
        status, error = self.cancel(task.pk)
        self.assertEqual((status, error.get('code')), (409, 'INVALID_STATE'))
        task.refresh_from_db()
        self.assertEqual((task.status, task.version, task.cancelled_at), ('open', 0, None))
        self.assert_counts(1, 0, 0, 0)

    def test_reject_invalid_order_and_second_item_without_writes(self):
        item = self.payload['items'][0]
        bad_values = (
            {'title': ' '}, {'title': '\ud800'}, {'reward_cents': True}, {'est_cost_cents': -1},
            {'deadline': '2026-01-01'}, {'contact_phone': '123'}, {'pickup_location': 45},
            {'print_duplex': 0}, {'items': [item, item | {'unit_price_cents': 100001}]},
            {'items': [item | {'quantity': '2'}]}, {'items': [item | {'note': '\ud800'}]},
            {'category': 'print', 'print_pages': 0}, {'category': 'print', 'print_pages': 1, 'print_duplex': 'yes'},
            {'category': 'print', 'print_pages': 1, 'print_paper': 'A2'},
        )
        for fields in bad_values:
            with self.subTest(fields=fields):
                status, error = self.create(**fields)
                self.assertEqual((status, error.get('code')), (400, 'VALIDATION_ERROR'))
        self.assert_counts(0, 0, 0, 0)
        self.assertEqual(self.balance(), 5000)

    def test_server_print_quote_defaults_and_four_tariffs(self):
        del self.payload['items'], self.payload['est_cost_cents']
        # 3 source pages duplex = 2 sheets per copy, rounded independently.
        cases = [({}, 40), ({'print_color': 'color'}, 160),
                 ({'print_paper': 'A3'}, 80), ({'print_paper': 'A3', 'print_color': 'color'}, 320)]
        for options, per_copy in cases:
            status, detail = self.create(category='print', print_pages=3, print_copies=2,
                                         print_price_cents=1, **options)
            self.assertEqual(status, 201, detail)
            self.assertEqual((detail['print_price_cents'], detail['est_cost_cents']), (2*per_copy, 2*per_copy))
            self.assertEqual(len(detail['items']), 1)
            line = detail['items'][0]
            self.assertEqual((line['quantity'], line['unit_price_cents'], line['line_total_cents']),
                             (2, per_copy, 2*per_copy))
            self.assertEqual(escrow_outstanding(detail['id']), 500+2*per_copy)
        self.assert_counts(4, 4, 4, 4)

    def test_print_echo_checked_and_charged_once(self):
        spec = dict(category='print', print_pages=3, print_copies=2, print_duplex=False)
        line = dict(item_name='A4 文印', quantity=2, unit_price_cents=60, note='请装订')
        for changes in ({'est_cost_cents': 119, 'items': [line]},
                        {'est_cost_cents': 120, 'items': [line | {'quantity': 3}]},
                        {'est_cost_cents': 120, 'items': [line, line]}):
            status, error = self.create(**spec, **changes)
            self.assertEqual((status, error.get('code')), (400, 'VALIDATION_ERROR'))
        self.assert_counts(0, 0, 0, 0)
        status, detail = self.create(**spec, est_cost_cents=120, items=[line])
        self.assertEqual(status, 201, detail)
        self.assertEqual(detail['wallet_balance_cents'], 4380)
        self.assertEqual(detail['items'][0]['note'], '请装订')
        self.assertEqual(escrow_outstanding(detail['id']), 620)
        self.assert_counts(1, 1, 1, 1)

    def test_ten_concurrent_creates_exactly_one_freeze(self):
        self.assertNotIn('memory', str(connection.settings_dict['NAME']))
        User.objects.filter(pk=self.owner.pk).update(balance_cents=3500)
        gate = Barrier(10)

        def create_at_once(index):
            gate.wait(timeout=15)
            return self.create(title=f'领取午餐 {index}')

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(create_at_once, range(10)))
        self.assertEqual(Counter((status, result.get('code')) for status, result in results),
                         {(201, None): 1, (422, 'INSUFFICIENT_BALANCE'): 9})
        self.assert_counts(1, 1, 1, 1)
        self.assertEqual((self.balance(), escrow_outstanding(Task.objects.get())), (0, 3500))

    def test_concurrent_cancel_only_one_refund(self):
        task_id = self.create()[1]['id']
        gate = Barrier(10)

        def cancel_at_once(_):
            gate.wait(timeout=15)
            return self.cancel(task_id)

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(cancel_at_once, range(10)))
        self.assertEqual(Counter((status, result.get('code')) for status, result in results),
                         {(200, None): 1, (409, 'INVALID_STATE'): 9})
        self.assertEqual((self.balance(), escrow_outstanding(task_id)), (5000, 0))
        self.assert_counts(1, 1, 2, 2)
