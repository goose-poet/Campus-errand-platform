"""Cross-module acceptance on real HTTP, a file database and D's wallet."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.test import LiveServerTestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from errand.models import Task, TaskLog, User, WalletTx
from errand.services.wallet_service import escrow_mismatches, ledger_conservation_gap, reconcile_mismatches
from .test_bid_http import request


class OrderFlowTests(LiveServerTestCase):
    def setUp(self):
        self.tokens = {}
        for username in ('publisher', 'winner', 'second', 'platform'):
            user = User.objects.create(username=username, email=f'{username}@example.org',
                                       runner_status='approved')
            self.tokens[username] = Token.objects.create(user=user).key

    def call(self, actor, method, path, expected, payload=None):
        status, body = request(self.live_server_url, method, '/api/' + path,
                               self.tokens[actor], payload)
        self.assertEqual(status, expected, (method, path, body))
        return body

    def matched_order(self, reward=500, budget=200, quote=400, topup=2000):
        self.call('publisher', 'POST', 'wallet/topup/', 200, {'amount_cents': topup})
        task = self.call('publisher', 'POST', 'tasks/', 201, {
            'title': '领取图书', 'category': 'document',
            'pickup_location': '图书馆', 'dropoff_location': '书院',
            'reward_cents': reward, 'est_cost_cents': budget,
            'deadline': (timezone.now() + timedelta(hours=2)).isoformat(),
        })
        bids = f"tasks/{task['id']}/bids/"
        winner = self.call('winner', 'POST', bids, 201, {'eta_minutes': 15, 'quoted_fee_cents': quote})
        self.call('second', 'POST', bids, 201, {'eta_minutes': 20})
        self.call('publisher', 'POST', f"bids/{winner['id']}/accept/", 200)
        self.assertCountEqual([row['status'] for row in self.call('publisher', 'GET', bids, 200)],
                              ['accepted', 'rejected'])
        return task['id']

    def test_wallet_and_matching(self):
        task_id = self.matched_order()
        wallet = self.call('publisher', 'GET', 'wallet/', 200)
        self.assertEqual((wallet['balance_cents'], wallet['escrow_cents']), (1300, 700))
        rows = self.call('publisher', 'GET', 'wallet/transactions/?kind=escrow_freeze', 200)
        self.assertEqual([(r['task_id'], r['amount_cents']) for r in rows['results']], [(task_id, -700)])
        self.assertEqual(list(TaskLog.objects.filter(task_id=task_id).order_by('pk')
                              .values_list('to_status', flat=True)), ['open', 'matched'])

    def test_through_receipt_and_settlement(self):
        task_id = self.matched_order(reward=2000, budget=1000, quote=1800, topup=5000)
        path = f'tasks/{task_id}/status/'
        def advance(actor, target, expected):
            return self.call(actor, 'POST', path, expected, {'to_status': target})

        self.assertEqual(advance('winner', 'delivering', 409)['code'], 'INVALID_STATE')
        self.assertEqual(advance('second', 'purchasing', 403)['code'], 'FORBIDDEN')
        self.assertEqual(advance('winner', 'purchasing', 200)['status'], 'purchasing')
        self.assertEqual(advance('winner', 'delivering', 200)['status'], 'delivering')
        self.assertEqual(advance('winner', 'completed', 403)['code'], 'FORBIDDEN')
        self.assertEqual(advance('publisher', 'completed', 200)['status'], 'completed')
        self.assertEqual(advance('publisher', 'completed', 409)['code'], 'INVALID_STATE')
        self.assertEqual(list(TaskLog.objects.filter(task_id=task_id).order_by('pk')
                              .values_list('to_status', flat=True)),
                         ['open', 'matched', 'purchasing', 'delivering', 'completed'])
        self.assertCountEqual(WalletTx.objects.filter(task_id=task_id).values_list('kind','amount_cents'),
                              [('escrow_freeze', -3000), ('escrow_release_in', 2620),
                               ('commission', 180), ('refund', 200)])
        for user, balance in [('publisher', 2200), ('winner', 2620), ('second', 0), ('platform', 180)]:
            wallet = self.call(user, 'GET', 'wallet/', 200)
            self.assertEqual((wallet['balance_cents'], wallet['escrow_cents']), (balance, 0))
        runner = User.objects.get(username='winner')
        self.assertEqual((runner.completed_orders, runner.credit_score), (1, 101))
        self.assertIsNotNone(Task.objects.get(pk=task_id).completed_at)
        self.assertEqual(reconcile_mismatches(), [])
        self.assertEqual(escrow_mismatches(), [])
        self.assertEqual(ledger_conservation_gap(), 0)


    def delivering_order(self):
        task_id = self.matched_order()
        path = f'tasks/{task_id}/status/'
        for target in ('purchasing', 'delivering'):
            self.call('winner', 'POST', path, 200, {'to_status': target})
        return Task.objects.get(pk=task_id), path

    def test_concurrent_receipts_settle_once(self):
        task, path = self.delivering_order()
        User.objects.filter(username='winner').update(credit_score=150)
        barrier = Barrier(2)

        def confirm():
            barrier.wait(timeout=10)
            return request(self.live_server_url, 'POST', '/api/' + path, self.tokens['publisher'],
                           {'to_status': 'completed', 'note': '已签收'})

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = [pool.submit(confirm) for _ in range(2)]
            self.assertCountEqual([result.result()[0] for result in responses], [200, 409])
        runner = User.objects.get(username='winner')
        self.assertEqual((runner.balance_cents, runner.completed_orders, runner.credit_score), (560, 1, 150))
        self.assertEqual(TaskLog.objects.get(task=task, to_status='completed').note, '已签收')
        self.assertEqual(WalletTx.objects.filter(task=task, kind='commission').count(), 1)
        self.assertEqual(ledger_conservation_gap(), 0)

    def test_settlement_failure_rolls_back_status_and_partial_payment(self):
        task, path = self.delivering_order()
        # Commission is posted after the runner's payout. Remove its recipient
        # to exercise a real failure midway through settlement.
        User.objects.filter(username='platform').delete()
        self.call('publisher', 'POST', path, 500, {'to_status': 'completed'})
        current = Task.objects.get(pk=task.pk)
        self.assertEqual((current.status, current.version, current.completed_at),
                         ('delivering', task.version, None))
        runner = User.objects.get(username='winner')
        self.assertEqual((runner.balance_cents, runner.completed_orders, runner.credit_score), (0, 0, 100))
        self.assertFalse(TaskLog.objects.filter(task=task, to_status='completed').exists())
        self.assertEqual(list(WalletTx.objects.filter(task=task).values_list('kind', flat=True)),
                         ['escrow_freeze'])
        self.assertEqual(escrow_mismatches(), [])
        self.assertEqual(ledger_conservation_gap(), 0)
