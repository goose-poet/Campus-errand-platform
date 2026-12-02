"""Stage 1 acceptance through real HTTP, real tokens and file-backed SQLite."""
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from django.test import LiveServerTestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from errand.models import Bid, Review, Task, TaskLog, User, WalletTx
from errand.services.wallet_service import release


def request(base, method, path, token=None, payload=None):
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
    if token:
        headers['Authorization'] = 'Token ' + token
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(base + path, data=body, method=method, headers=headers)
    try:
        response = build_opener(ProxyHandler({})).open(req, timeout=35)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        data = json.loads(raw) if response.headers.get_content_type() == 'application/json' else {}
        return response.status, data


class BidHTTPTests(LiveServerTestCase):
    def setUp(self):
        self.people = [
            User.objects.create(username=name, email=name+'@example.org',
                                runner_status='approved', credit_score=60, balance_cents=900)
            for name in ('owner', 'runner1', 'runner2', 'other')
        ]
        self.tokens = [Token.objects.create(user=u).key for u in self.people]
        self.task = self.new_task()

    def new_task(self):
        return Task.objects.create(requester=self.people[0], title='取午餐', category='food',
                                   pickup_location='食堂', dropoff_location='宿舍', reward_cents=500,
                                   deadline=timezone.now()+timedelta(hours=1), contact_phone='12345678')

    def url(self, task=None):
        return f'/api/tasks/{(task or self.task).pk}/bids/'

    def submit(self, person=1, task=None, **fields):
        return request(self.live_server_url, 'POST', self.url(task), self.tokens[person],
                       {'quoted_fee_cents': 450, 'eta_minutes': 15, **fields})

    def choose(self, bid, person=0):
        return request(self.live_server_url, 'POST', f'/api/bids/{bid}/accept/', self.tokens[person])

    def bid_pair(self, task):
        ids = []
        for person in (1, 2):
            status, data = self.submit(person, task)
            self.assertEqual(status, 201, data)
            self.assertEqual(data['status'], 'pending')
            ids.append(data['id'])
        return ids

    def test_submit_validation_and_no_failed_writes(self):
        for fields in ({'eta_minutes': 0}, {'eta_minutes': 601}, {'eta_minutes': None},
                       {'eta_minutes': True}, {'message': 'x'*256}, {'quoted_fee_cents': -1}):
            with self.subTest(fields=fields):
                status, body = self.submit(**fields)
                self.assertEqual((status, body.get('code')), (400, 'VALIDATION_ERROR'))
        for changes in ({'credit_score': 59}, {'runner_status': 'pending'}):
            user = self.people[1]
            User.objects.filter(pk=user.pk).update(**changes)
            self.assertEqual(self.submit()[0], 422)
            user.save()
        self.assertEqual(self.submit(0)[0], 403)
        self.assertEqual(self.submit(quoted_fee_cents=501)[0], 422)
        self.task.deadline = timezone.now()-timedelta(minutes=1)
        self.task.save()
        self.assertEqual(self.submit()[0], 422)
        self.assertFalse(self.task.bids.exists())
        self.assertFalse(self.task.logs.exists())

    def test_missing_eta_and_unstorable_text(self):
        for payload in ({'quoted_fee_cents': 450},
                        {'quoted_fee_cents': 450, 'eta_minutes': 15, 'message': '\ud800'}):
            status, body = request(self.live_server_url, 'POST', self.url(), self.tokens[1], payload)
            self.assertEqual((status, body.get('code')), (400, 'VALIDATION_ERROR'))
        self.assertFalse(self.task.bids.exists())

    def test_optional_quote_and_positive_minimum(self):
        status, body = request(self.live_server_url, 'POST', self.url(), self.tokens[1],
                               {'eta_minutes': 15})
        self.assertEqual(status, 201, body)
        self.assertIsNone(body['quoted_fee_cents'])
        self.assertIsNone(self.task.bids.get(pk=body['id']).quoted_fee_cents)
        status, body = self.submit(2, quoted_fee_cents=0)
        self.assertEqual((status, body.get('code')), (400, 'VALIDATION_ERROR'))
        self.assertEqual(self.submit(2, quoted_fee_cents=1)[0], 201)

    def test_omitted_quote_settles_at_reward(self):
        User.objects.create(username='platform', email='platform@example.org')
        status, task = request(self.live_server_url, 'POST', '/api/tasks/', self.tokens[0], {
            'title': '图书馆取书', 'category': 'document', 'pickup_location': '图书馆',
            'dropoff_location': '宿舍', 'reward_cents': 500, 'est_cost_cents': 200,
            'deadline': self.task.deadline.isoformat(),
        })
        self.assertEqual(status, 201, task)
        status, bid = request(self.live_server_url, 'POST', f"/api/tasks/{task['id']}/bids/",
                              self.tokens[1], {'eta_minutes': 15})
        self.assertEqual(status, 201, bid)
        self.assertEqual(self.choose(bid['id'])[0], 200)
        order = Task.objects.get(pk=task['id'])
        # D owns the fulfilment HTTP flow. Exercise its actual settlement service
        # with a completed fixture and the escrow created by C.
        order.status, order.completed_at = 'completed', timezone.now()
        order.save(update_fields=['status', 'completed_at'])
        self.assertEqual(release(order), {'runner_in': 650, 'commission': 50, 'refund_back': 0})
        Review.objects.create(task=order, reviewer=self.people[0], reviewee=self.people[1], rating=5)
        status, detail = request(self.live_server_url, 'GET', f'/api/tasks/{order.pk}/', self.tokens[0])
        self.assertEqual(status, 200)
        self.assertTrue(detail['has_review'])

    def test_detail_and_refreshed_list_after_selection(self):
        first, second = self.bid_pair(self.task)
        self.assertEqual(self.choose(first)[0], 200)
        for person, mine, phone in ((0, None, True), (1, first, True), (2, second, False),
                                    (3, None, False)):
            status, detail = request(self.live_server_url, 'GET', f'/api/tasks/{self.task.pk}/',
                                     self.tokens[person])
            self.assertEqual(status, 200, detail)
            self.assertEqual(detail['my_bid'] and detail['my_bid']['id'], mine)
            self.assertEqual(detail['contact_phone'], '12345678' if phone else None)
            self.assertEqual(detail['next_statuses'], ['purchasing'] if person == 1 else [])
        status, rows = request(self.live_server_url, 'GET', self.url(), self.tokens[0])
        self.assertEqual(status, 200)
        self.assertEqual([(r['id'], r['status']) for r in rows],
                         [(first, 'accepted'), (second, 'rejected')])

    def test_submit_boundaries_and_duplicate(self):
        for person, eta in ((1, 1), (2, 600)):
            status, data = self.submit(person, eta_minutes=eta, quoted_fee_cents=500, message='x'*255)
            self.assertEqual(status, 201, data)
            self.assertEqual(set(data), {
                'id', 'runner_id', 'runner_name', 'runner_rating', 'quoted_fee_cents',
                'eta_minutes', 'status',
            })
            self.assertEqual(data['runner_id'], self.people[person].pk)
            self.assertEqual(data['runner_rating'], 0.0)
            self.assertEqual(data['eta_minutes'], eta)
            status, data = self.submit(person)
            self.assertEqual((status, data['code']), (409, 'DUPLICATE'))
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, 'open')
        self.assertEqual(self.task.bids.filter(status='pending').count(), 2)

    def test_list_visibility_and_missing_resources(self):
        for person in (0, 3):
            self.assertEqual(request(self.live_server_url,'GET',self.url(),self.tokens[person]), (200, []))
        a, b = self.bid_pair(self.task)
        for person, visible in enumerate(({a, b}, {a}, {b}, set())):
            status, rows = request(self.live_server_url, 'GET', self.url(), self.tokens[person])
            self.assertEqual(status, 200)
            self.assertEqual({row['id'] for row in rows}, visible)
        for method, path in (('GET','/api/tasks/999999/'), ('GET','/api/tasks/999999/bids/'), ('POST','/api/tasks/999999/bids/'),
                             ('POST','/api/bids/999999/accept/')):
            status, data = request(self.live_server_url, method, path, self.tokens[0], {})
            self.assertEqual((status, data.get('code')), (404, 'NOT_FOUND'))

    def test_authentication_on_all_three_routes(self):
        revoked = self.tokens[3]
        Token.objects.filter(key=revoked).delete()
        for token in (None, revoked):
            for method, path in (('GET', f'/api/tasks/{self.task.pk}/'), ('GET', self.url()), ('POST', self.url()), ('POST', '/api/bids/1/accept/')):
                status, data = request(self.live_server_url, method, path, token)
                self.assertEqual((status, data.get('code')), (401, 'UNAUTHENTICATED'))

    def assert_match(self, task, winner, bids):
        task.refresh_from_db()
        won = Bid.objects.get(pk=winner)
        self.assertEqual((task.status, task.runner_id, task.version), ('matched', won.runner_id, 1))
        self.assertIsNotNone(task.accepted_at)
        self.assertEqual(list(task.bids.filter(status='accepted').values_list('id', flat=True)), [winner])
        self.assertEqual(set(task.bids.filter(status='rejected').values_list('id', flat=True)), set(bids)-{winner})
        self.assertEqual(list(task.logs.values_list('from_status','to_status','actor_id')),
                         [('open','matched',self.people[0].pk)])
        self.assertFalse(WalletTx.objects.exists())
        self.assertEqual(list(User.objects.order_by('pk').values_list('balance_cents', flat=True)), [900]*4)

    def test_selection_detail_permissions_and_repeat(self):
        a, b = self.bid_pair(self.task)
        status, body = self.choose(a, person=2)
        self.assertEqual((status, body.get('code')), (403, 'FORBIDDEN'))
        self.assertFalse(self.task.logs.exists())
        self.assertEqual(self.task.bids.filter(status='pending').count(), 2)
        status, detail = self.choose(a)
        self.assertEqual(status, 200)
        self.assertEqual((detail['id'], detail['status'], detail['runner_id'], detail['pending_bids']),
                         (self.task.pk,'matched',self.people[1].pk,0))
        self.assertIsNone(detail['my_bid'])
        self.assertFalse(detail['has_review'])
        self.assertEqual(detail['next_statuses'], [])
        self.assertEqual(detail['contact_phone'], '12345678')
        self.assertEqual(detail['items'], [])
        self.assertEqual([entry['to_status'] for entry in detail['timeline']], ['matched'])
        for bid in (a,b):
            status, body = self.choose(bid)
            self.assertEqual((status, body['code']), (409, 'INVALID_STATE'))
        status, body = self.submit(3)
        self.assertEqual((status, body['code']), (409, 'INVALID_STATE'))
        self.assert_match(self.task,a,[a,b])

    def test_concurrent_selection_three_rounds(self):
        for round_no in range(1, 4):
            task = self.new_task()
            bids = self.bid_pair(task)
            start = Barrier(20)
            def choose_at_once(index):
                start.wait(timeout=15)
                return self.choose(bids[index % 2])
            with ThreadPoolExecutor(max_workers=20) as pool:
                results = list(pool.map(choose_at_once, range(20)))
            counts = Counter((status, data.get('code')) for status, data in results)
            self.assertEqual(counts, {(200, None):1, (409, 'INVALID_STATE'):19}, f'round {round_no}')
            winner = task.bids.get(status='accepted')
            self.assertEqual(next(data for status, data in results if status == 200)['runner_id'], winner.runner_id)
            self.assert_match(task, winner.pk, bids)
