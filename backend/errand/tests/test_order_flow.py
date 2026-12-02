"""Cross-module acceptance on real HTTP, a file database and D's wallet."""
from datetime import timedelta

from django.test import LiveServerTestCase
from django.urls import Resolver404, resolve
from django.utils import timezone
from rest_framework.authtoken.models import Token

from errand.models import TaskLog, User, WalletTx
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

    def matched_order(self):
        self.call('publisher', 'POST', 'wallet/topup/', 200, {'amount_cents': 2000})
        task = self.call('publisher', 'POST', 'tasks/', 201, {
            'title': '领取图书', 'category': 'document',
            'pickup_location': '图书馆', 'dropoff_location': '书院',
            'reward_cents': 500, 'est_cost_cents': 200,
            'deadline': (timezone.now() + timedelta(hours=2)).isoformat(),
        })
        bids = f"tasks/{task['id']}/bids/"
        winner = self.call('winner', 'POST', bids, 201, {'eta_minutes': 15, 'quoted_fee_cents': 400})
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
        try:
            resolve('/api/tasks/1/status/')
        except Resolver404:
            self.skipTest('C18 awaits the F13 fulfilment endpoint from module D')
        task_id = self.matched_order()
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
                              [('escrow_freeze', -700), ('escrow_release_in', 560),
                               ('commission', 40), ('refund', 100)])
        for user, balance in [('publisher', 1400), ('winner', 560), ('second', 0), ('platform', 40)]:
            wallet = self.call(user, 'GET', 'wallet/', 200)
            self.assertEqual((wallet['balance_cents'], wallet['escrow_cents']), (balance, 0))
        self.assertEqual(User.objects.get(username='winner').completed_orders, 1)
