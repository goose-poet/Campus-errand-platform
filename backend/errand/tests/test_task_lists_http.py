"""Q1/Q3 through the real URLconf, token authentication and file-backed SQLite."""
from datetime import timedelta
from urllib.parse import urlencode

from django.test import LiveServerTestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from errand.models import Bid, Task, User
from errand.selectors.task import board_page, my_tasks
from .test_bid_http import request


class TaskListHTTPTests(LiveServerTestCase):
    board = '/api/tasks/'
    mine = '/api/tasks/mine/'

    def setUp(self):
        self.alice, self.bob, self.cam = [
            User.objects.create(username=name, email=f'{name}@example.org')
            for name in ('alice', 'bob', 'cam')
        ]
        self.token = Token.objects.create(user=self.alice).key
        self.bob_token = Token.objects.create(user=self.bob).key
        self.now = timezone.now()
        self.lunch = self.make(101, self.alice, 400, 8, category='food', urgency='urgent',
                               title=r'午餐 50%_A\B')
        self.book = self.make(102, self.bob, 300, 1, category='document', title='取书')
        self.dinner = self.make(103, self.cam, 800, 12, category='food', title='午餐 50XXAB')
        self.late = self.make(104, self.alice, 500, -1)
        self.taken = self.make(105, self.bob, 500, -2, status='matched', runner=self.alice)
        self.sent = self.make(106, self.alice, 500, 3, status='matched', runner=self.bob)
        self.third = self.make(107, self.bob, 500, 3, status='matched', runner=self.cam)
        Bid.objects.create(task=self.dinner, runner=self.alice, eta_minutes=15)

    def make(self, key, owner, reward, hours, **overrides):
        fields = dict(title=f'订单 {key}', category='other', pickup_location='A', dropoff_location='B')
        task = Task.objects.create(id=key, requester=owner, reward_cents=reward,
                                   deadline=self.now+timedelta(hours=hours), **(fields | overrides))
        Task.objects.filter(pk=key).update(created_at=self.now + timedelta(seconds=key))
        return task

    def get(self, path, params=None, token=None):
        url = path + '?' + urlencode(params or {}, doseq=True)
        status, data = request(self.live_server_url, 'GET', url, token or self.token)
        self.assertEqual(status, 200, data)
        self.assertEqual(set(data), {'count', 'page', 'page_size', 'results'})
        return data

    def ids(self, data):
        return [row['id'] for row in data['results']]

    def test_board_order_matches_selector_and_expected_for_each_sort(self):
        for sort, expected in {'latest': [103, 102, 101], 'reward': [103, 101, 102],
                               'deadline': [102, 101, 103], 'value': [102, 103, 101]}.items():
            with self.subTest(sort=sort):
                params = {'sort': sort}
                result = self.get(self.board, params)
                self.assertEqual(self.ids(result), expected)
                self.assertEqual(self.ids(result), self.ids(board_page(params, self.alice)))
                self.assertEqual(result['count'], 3)
        self.assertEqual(self.get(self.board)['results'][0]['pending_bids'], 1)

    def test_board_filters_and_literal_keyword(self):
        params = dict(category='food', urgency='urgent', status='open', q=r'50%_A\B')
        data = self.get(self.board, params)
        self.assertEqual(self.ids(data), [101])
        self.assertEqual(self.ids(board_page(params)), [101])
        self.assertEqual(self.get(self.board, {'q': '找不到'})['count'], 0)
        self.assertEqual(set(self.ids(self.get(self.board, {'status':'open,matched'}))),
                         {101, 102, 103, 105, 106, 107})
        self.assertEqual(self.ids(self.get(self.board, {'status':'matched'})), [107, 106, 105])

    def test_mine_uses_token_both_roles_and_no_bid_only_or_other_orders(self):
        for role, user, token, expected in [
            ('requester', self.alice, self.token, [106, 104, 101]),
            ('runner', self.alice, self.token, [105]),
            ('requester', self.bob, self.bob_token, [107, 105, 102]),
            ('runner', self.bob, self.bob_token, [106]),
        ]:
            with self.subTest(role=role, viewer=user.username):
                data = self.get(self.mine, {'role':role, 'user_id':self.cam.pk}, token)
                self.assertEqual(self.ids(data), expected)
                self.assertEqual(data['count'], len(expected))
                self.assertEqual(self.ids(data), self.ids(my_tasks(user, role=role)))
        self.assertEqual(self.ids(self.get(self.mine, {'role':'requester','status':'matched'})), [106])
        self.assertEqual(self.get(self.mine, {'role':'runner','status':'open'})['count'], 0)

    def test_first_second_and_past_end_pages_keep_count_and_stable_ties(self):
        Task.objects.filter(pk__in=(101, 102, 103)).update(deadline=self.now+timedelta(hours=4),
                                                           reward_cents=500, created_at=self.now)
        for sort in ('latest', 'deadline', 'reward', 'value'):
            with self.subTest(sort=sort):
                first = self.get(self.board, dict(sort=sort, page_size=2))
                second = self.get(self.board, dict(sort=sort, page_size=2, page=2))
                self.assertEqual(self.ids(first)+self.ids(second), [103, 102, 101])
                self.assertEqual((first['count'], second['count'], second['page']), (3, 3, 2))
        for path, base in ((self.board, {}), (self.mine, {'role':'requester'})):
            first = self.get(path, base | {'page_size':2})
            second = self.get(path, base | {'page':2, 'page_size':2})
            expected = [103, 102, 101] if path == self.board else [106, 104, 101]
            self.assertEqual(self.ids(first)+self.ids(second), expected)
            for page in (3, 10**25):
                data = self.get(path, base | dict(page=page, page_size=2))
                self.assertEqual((data['count'], data['page'], self.ids(data)), (3, page, []))
            data = self.get(path, base | dict(page=-1, page_size=80))
            self.assertEqual((data['page'], data['page_size']), (1, 50))
            self.assertEqual(self.get(path, base | {'page_size':0})['page_size'], 1)
            self.assertEqual(self.get(path, base)['page_size'], 20)

    def test_bad_inputs_and_authentication(self):
        for path, params in ((self.board, {'category':'fiction'}), (self.board, {'urgency':'fast'}),
                             (self.board, {'sort':'wrong'}), (self.board, {'page':'1.5'}),
                             (self.mine, {}), (self.mine, {'role':'admin'}),
                             (self.mine, {'role':'runner','status':'open,unknown'})):
            status, body = request(self.live_server_url, 'GET', path+'?'+urlencode(params), self.token)
            self.assertEqual((status, body.get('code')), (400,'VALIDATION_ERROR'))
        Token.objects.filter(user=self.bob).delete()
        for path in (self.board, self.mine+'?role=runner'):
            for token in (None, self.bob_token):
                status, body = request(self.live_server_url,'GET',path,token)
                self.assertEqual((status, body.get('code')), (401,'UNAUTHENTICATED'))
