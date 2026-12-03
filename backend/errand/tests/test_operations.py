from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier

from django.core.management import call_command
from django.test import LiveServerTestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from errand.models import Dispute, Task, User, WalletTx
from errand.services.expiry_service import close_expired_tasks
from errand.services.wallet_service import escrow_mismatches, ledger_conservation_gap, reconcile_mismatches
from .test_bid_http import request


class OperationsTests(LiveServerTestCase):
    def setUp(self):
        self.tokens = {}
        for name in ('owner', 'runner', 'other', 'admin', 'platform'):
            user = User.objects.create(username=name, email=f'{name}@example.org',
                                       role='admin' if name == 'admin' else 'member',
                                       runner_status='approved')
            self.tokens[name] = Token.objects.create(user=user).key
        self.call('owner', 'wallet/topup/', {'amount_cents': 30000})

    def call(self, actor, path, payload=None, expected=200):
        status, body = request(self.live_server_url, 'GET' if payload is None else 'POST',
                               '/api/' + path, self.tokens[actor], payload)
        self.assertEqual(status, expected, body)
        return body

    def order(self, matched=False):
        task = self.call('owner', 'tasks/', {
            'title': '领取图书', 'category': 'document', 'pickup_location': '图书馆',
            'dropoff_location': '书院', 'reward_cents': 2000, 'est_cost_cents': 1000,
            'deadline': (timezone.now() + timedelta(hours=1)).isoformat(),
        }, 201)['id']
        if matched:
            bid = self.call('runner', f'tasks/{task}/bids/', {'eta_minutes': 10, 'quoted_fee_cents': 1800}, 201)
            self.call('owner', f"bids/{bid['id']}/accept/", {})
        return task

    def dispute(self, task):
        return self.call('owner', f'tasks/{task}/disputes/', {
            'reason': 'other', 'description': '请核实这个订单的交接记录。'
        }, 201)['id']

    def verdict(self, dispute, action, expected=200):
        return self.call('admin', f'admin/disputes/{dispute}/resolve/',
                         {'action': action, 'note': '已核对交接记录'}, expected)

    def clean_ledger(self):
        self.assertEqual(reconcile_mismatches(), [])
        self.assertEqual(escrow_mismatches(), [])
        self.assertEqual(ledger_conservation_gap(), 0)

    def test_reject_restores_delivery_then_refund_and_no_duplicate(self):
        task = self.order(matched=True)
        self.call('runner', f'tasks/{task}/status/', {'to_status': 'purchasing'})
        path = f'tasks/{task}/disputes/'
        body = {'reason': 'late', 'description': '请核实这个订单的交接记录。'}
        self.call('other', path, body, 403)
        dispute = self.call('runner', path, body, 201)['id']
        self.assertEqual(self.call('owner', path, body, 409)['code'], 'DUPLICATE')
        self.call('owner', f'admin/disputes/{dispute}/resolve/', {'action': 'refund', 'note': '退款'}, 403)
        self.assertEqual(self.verdict(dispute, 'reject')['funds'], {})
        self.assertEqual(Task.objects.get(pk=task).status, 'purchasing')
        self.assertEqual(WalletTx.objects.filter(task_id=task).count(), 1)
        second = self.dispute(task)
        self.assertEqual(self.verdict(second, 'refund')['funds']['refund_cents'], 3000)
        self.verdict(second, 'refund', 409)
        self.assertEqual(Task.objects.get(pk=task).status, 'cancelled')
        self.clean_ledger()

    def test_release_review_and_dashboard(self):
        task = self.order(matched=True)
        review = f'tasks/{task}/review/'
        data = {'rating': 2, 'tags': ['迟到'], 'comment': '未准时送到'}
        self.call('owner', review, data, 409)
        dispute = self.dispute(task)
        self.call('owner', 'admin/stats/', expected=403)
        self.assertEqual(self.call('admin', 'admin/stats/')['disputes'][0]['id'], dispute)
        funds = self.verdict(dispute, 'release')['funds']
        self.assertEqual(funds, {'runner_in': 2620, 'commission': 180, 'refund_back': 200})
        self.call('runner', review, data, 403)
        self.call('owner', review, {'rating': 6}, 400)
        self.assertEqual(self.call('owner', review, data, 201)['tags'], ['迟到'])
        self.assertEqual(self.call('owner', review, data, 409)['code'], 'DUPLICATE')
        runner = User.objects.get(username='runner')
        self.assertEqual((runner.rating_sum, runner.rating_count, runner.credit_score, runner.completed_orders),
                         (2, 1, 96, 1))
        stats = self.call('admin', 'admin/stats/?days=3')
        self.assertEqual((stats['total_tasks'], stats['completion_rate'], stats['late_rate'],
                          stats['gmv_cents'], stats['commission_cents']), (1, 100, 0, 2800, 180))
        self.assertEqual(len(stats['daily']), 3)
        self.assertEqual(stats['categories'][0]['category'], 'document')
        self.assertEqual(stats['runner_rank'][0]['username'], 'runner')
        self.assertEqual(stats['disputes'], [])
        self.call('admin', 'admin/stats/?days=0', expected=400)
        self.clean_ledger()

    def test_failed_release_leaves_dispute_open(self):
        task = self.order()
        dispute = self.dispute(task)
        self.verdict(dispute, 'release', 409)
        row = Dispute.objects.get(pk=dispute)
        self.assertEqual((row.status, row.handler_id, row.resolved_at), ('open', None, None))
        self.assertEqual(row.task.status, 'disputed')
        self.clean_ledger()

    def test_competing_verdicts_only_one_settles(self):
        task = self.order(matched=True)
        dispute = self.dispute(task)
        barrier = Barrier(2)

        def resolve(action):
            barrier.wait(timeout=10)
            return request(self.live_server_url, 'POST', f'/api/admin/disputes/{dispute}/resolve/',
                           self.tokens['admin'], {'action': action, 'note': '已核实。'})[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(resolve, ['refund', 'release']), [200, 409])
        self.clean_ledger()

    def test_expiry_batches_retry_and_exclusions(self):
        expired = [self.order(), self.order(), self.order()]
        matched = self.order(matched=True)
        future = self.order()
        Task.objects.filter(pk__in=[*expired, matched]).update(deadline=timezone.now()-timedelta(minutes=1))
        self.assertEqual(close_expired_tasks(limit=2), 3)
        output = StringIO()
        call_command('close_expired_tasks', stdout=output)
        self.assertIn('0 单', output.getvalue())
        self.assertEqual(Task.objects.filter(pk__in=expired, status='expired').count(), 3)
        self.assertEqual(Task.objects.get(pk=matched).status, 'matched')
        self.assertEqual(Task.objects.get(pk=future).status, 'open')
        self.assertEqual(WalletTx.objects.filter(kind='refund', amount_cents=3000).count(), 3)
        self.clean_ledger()

    def test_expiry_racing_acceptance(self):
        task = self.order()
        bid = self.call('runner', f'tasks/{task}/bids/', {'eta_minutes': 10}, 201)
        Task.objects.filter(pk=task).update(deadline=timezone.now()-timedelta(minutes=1))
        barrier = Barrier(2)

        def accept():
            barrier.wait(timeout=10)
            return request(self.live_server_url, 'POST', f"/api/bids/{bid['id']}/accept/",
                           self.tokens['owner'], {})[0]

        with ThreadPoolExecutor(max_workers=1) as pool:
            response = pool.submit(accept)
            barrier.wait(timeout=10)
            count = close_expired_tasks()
            http_status = response.result()
            status = Task.objects.get(pk=task).status
            self.assertIn((count, http_status, status), [(0, 200, 'matched'), (1, 409, 'expired')])
        self.clean_ledger()

    def test_concurrent_reviews_only_count_once(self):
        task = self.order(matched=True)
        self.verdict(self.dispute(task), 'release')
        User.objects.filter(username='runner').update(credit_score=3)
        barrier = Barrier(2)

        def review():
            barrier.wait(timeout=10)
            return request(self.live_server_url, 'POST', f'/api/tasks/{task}/review/',
                           self.tokens['owner'], {'rating': 1})[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(review) for _ in range(2)]
            self.assertCountEqual([f.result() for f in futures], [201, 409])
        runner = User.objects.get(username='runner')
        self.assertEqual((runner.rating_sum, runner.rating_count, runner.credit_score), (1, 1, 0))
