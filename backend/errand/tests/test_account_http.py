"""Account flows over HTTP against Django's isolated test database."""
from concurrent.futures import ThreadPoolExecutor
from secrets import token_hex
from threading import Barrier

from django.test import LiveServerTestCase
from rest_framework.authtoken.models import Token

from errand.models import User
from errand.tests.test_bid_http import request


class AccountHTTPTests(LiveServerTestCase):
    def setUp(self):
        self.payload = {
            'username': 'student123',
            'email': 'Student123@MY.CityU.EDU.HK',
            'password': token_hex(12),
        }

    def post(self, action, payload=None, token=None):
        return request(self.live_server_url, 'POST', f'/api/auth/{action}/', token, payload)

    def me(self, token=None):
        return request(self.live_server_url, 'GET', '/api/auth/me/', token)

    def test_register_login_me_logout(self):
        status, auth = self.post('register', {
            **self.payload, 'role': 'admin', 'balance_cents': 10000,
            'is_staff': True, 'is_superuser': True, 'runner_status': 'approved',
        })
        self.assertEqual(status, 201)
        user = User.objects.get(username=self.payload['username'])
        self.assertTrue(user.check_password(self.payload['password']))
        self.assertFalse(user.is_superuser or user.is_staff)
        self.assertIsNone(user.phone)
        self.assertEqual(user.email, 'student123@my.cityu.edu.hk')
        self.assertEqual(auth['user'], {
            'id': user.pk, 'username': user.username, 'role': 'member',
            'runner_status': 'unverified', 'balance_cents': 0, 'credit_score': 100,
        })
        self.assertEqual(self.me(auth['token']), (200, auth['user']))
        self.assertEqual(self.post('logout', token=auth['token'])[0], 200)
        self.assertEqual(self.me(auth['token'])[0], 401)
        self.assertEqual(self.me()[0], 401)
        status, login = self.post('login', self.payload, token=auth['token'])
        self.assertEqual(status, 200)
        self.assertEqual(self.me(login['token']), (200, auth['user']))

    def test_registration_boundaries_and_normalized_login(self):
        payload = {**self.payload, 'username': 'ＡＢＣ', 'password': 'z-' + token_hex(3),
                   'phone': '12345678'}
        self.assertEqual(self.post('register', payload)[0], 201)
        self.assertEqual(self.post('login', payload)[0], 200)
        self.assertEqual(User.objects.get(username='ABC').phone, payload['phone'])

    def test_registration_rejections_leave_no_account_or_token(self):
        invalid = (
            ('email', 'someone@example.org'), ('email', 'a@my.cityu.edu.hk.evil'),
            ('email', 'a@sub.my.cityu.edu.hk'), ('email', '@my.cityu.edu.hk'),
            ('username', 'ab'), ('username', 'a' * 31), ('username', '\ud800'),
            ('phone', '123'), ('phone', '8' * 21),
            ('password', 'a3b4c5d'), ('password', 'Password123'), ('password', 123456789),
        )
        for field, value in invalid:
            with self.subTest(field=field):
                status, error = self.post('register', {**self.payload, field: value})
                self.assertEqual((status, error.get('code')), (400, 'VALIDATION_ERROR'))
                self.assertIn(field, error['fields'])
        self.assertEqual(self.post('register', [self.payload])[0], 400)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Token.objects.exists())

    def test_existing_unique_fields_conflict(self):
        User.objects.create(username='existing', email='Existing@MY.CITYU.EDU.HK', phone='12345678')
        for field, value in [('username', 'existing'), ('email', 'existing@my.cityu.edu.hk'),
                             ('phone', '12345678')]:
            with self.subTest(field=field):
                status, error = self.post('register', {**self.payload, field: value})
                self.assertEqual((status, error.get('code')), (409, 'DUPLICATE'))
        self.assertEqual(User.objects.count(), 1)
        self.assertFalse(Token.objects.exists())

    def test_existing_accounts_and_generic_failed_login(self):
        weak_password = token_hex(3)
        user = User.objects.create_user(username='legacy', email='legacy@example.org',
                                        password=weak_password)
        self.assertEqual(self.post('login', {'username': 'legacy', 'password': weak_password})[0], 200)
        unknown = self.post('login', {'username': 'unknown', 'password': weak_password})
        wrong = self.post('login', {'username': 'legacy', 'password': token_hex(12)})
        user.is_active = False
        user.save(update_fields=['is_active'])
        inactive = self.post('login', {'username': 'legacy', 'password': weak_password})
        self.assertEqual(unknown, wrong)
        self.assertEqual(unknown, inactive)
        self.assertEqual((wrong[0], wrong[1].get('code')), (400, 'VALIDATION_ERROR'))

    def test_concurrent_registrations_issue_one_account_and_token(self):
        barrier = Barrier(2)

        def signup(index):
            barrier.wait(timeout=10)
            payload = {**self.payload, 'username': f'student{index}'}
            return self.post('register', payload)[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(signup, range(2))), [201, 409])
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(Token.objects.count(), 1)
