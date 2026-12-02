from datetime import timedelta

from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from errand.models import Task, User, WalletTx
from errand.services import wallet_service

SUMMARY_URL = '/api/wallet/'
TRANSACTIONS_URL = '/api/wallet/transactions/'
TOPUP_URL = '/api/wallet/topup/'


class WalletAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create(
            username='wallet-api-user', email='wallet-api-user@example.test', role='member'
        )
        self.other = User.objects.create(
            username='wallet-api-other', email='wallet-api-other@example.test', role='member'
        )
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

    def test_all_three_endpoints_require_token(self):
        for headers in ({}, {'HTTP_AUTHORIZATION': 'Token invalid'}):
            self.client.credentials(**headers)
            for method, url in (
                (self.client.get, SUMMARY_URL),
                (self.client.get, TRANSACTIONS_URL),
                (self.client.post, TOPUP_URL),
            ):
                with self.subTest(headers=headers, url=url):
                    response = method(url)
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.json()['code'], 'UNAUTHENTICATED')
                    self.assertEqual(response['WWW-Authenticate'], 'Token')

    def test_summary_exposes_only_current_users_wallet(self):
        wallet_service.topup(self.user, 2000)
        wallet_service.topup(self.other, 8000)
        task = Task.objects.create(
            requester=self.user,
            title='钱包接口测试订单',
            category='food',
            pickup_location='A',
            dropoff_location='B',
            reward_cents=500,
            est_cost_cents=100,
            deadline=timezone.now() + timedelta(hours=1),
            status='open',
        )
        wallet_service.freeze(self.user, task, 600)

        response = self.client.get(SUMMARY_URL, {'user_id': self.other.pk})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                'balance_cents': 1400,
                'escrow_cents': 600,
                'income_cents': 0,
                'expense_cents': 0,
            },
        )

    def test_transactions_filter_and_paginate_with_stable_order(self):
        for _ in range(22):
            wallet_service.topup(self.user, 100)
        foreign_tx = wallet_service.topup(self.other, 3000)
        self.assertEqual(foreign_tx['balance_cents'], 3000)
        mine = WalletTx.objects.filter(user=self.user)
        mine.update(created_at=timezone.now())
        expected = list(mine.order_by('-pk').values_list('pk', flat=True))

        response = self.client.get(TRANSACTIONS_URL, {'kind': 'topup', 'user_id': self.other.pk})
        self.assertEqual(response.status_code, 200)
        first = response.json()
        self.assertEqual((first['count'], first['page'], first['page_size']), (22, 1, 20))
        self.assertEqual([item['id'] for item in first['results']], expected[:20])
        self.assertEqual(
            set(first['results'][0]),
            {'id', 'task_id', 'kind', 'amount_cents', 'balance_after_cents', 'created_at'},
        )
        self.assertIsNone(first['results'][0]['task_id'])
        self.assertIsInstance(first['results'][0]['created_at'], str)

        response = self.client.get(TRANSACTIONS_URL, {'page': 99})
        self.assertEqual(response.status_code, 200)
        last = response.json()
        self.assertEqual(last['page'], 2)
        self.assertEqual([item['id'] for item in last['results']], expected[20:])
        response = self.client.get(TRANSACTIONS_URL, {'kind': 'refund'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'count': 0, 'page': 1, 'page_size': 20, 'results': []})

    def test_transactions_reject_invalid_page(self):
        for page in ('0', '-1', '2.1', 'abc'):
            with self.subTest(page=page):
                response = self.client.get(TRANSACTIONS_URL, {'page': page})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()['code'], 'VALIDATION_ERROR')
                self.assertIn('page', response.json()['fields'])

    def test_topup_updates_wallet_and_enforces_daily_limit(self):
        response = self.client.post(
            TOPUP_URL, {'amount_cents': 500_000, 'user_id': self.other.pk}, format='json'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), self.client.get(SUMMARY_URL).json())
        self.assertEqual(response.json()['balance_cents'], 500_000)

        response = self.client.post(TOPUP_URL, {'amount_cents': 100}, format='json')
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()['code'], 'RULE_VIOLATION')
        transaction = WalletTx.objects.get()
        self.assertEqual(transaction.user_id, self.user.pk)
        self.assertEqual(transaction.amount_cents, 500_000)
        self.other.refresh_from_db()
        self.assertEqual(self.other.balance_cents, 0)
        self.assertEqual(wallet_service.reconcile_mismatches(), [])

    def test_topup_rejects_invalid_amounts_and_non_object_bodies(self):
        for payload in (
            {},
            [],
            {'amount_cents': True},
            {'amount_cents': '100'},
            {'amount_cents': 100.0},
            {'amount_cents': 99},
            {'amount_cents': 500_001},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(TOPUP_URL, payload, format='json')
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()['code'], 'VALIDATION_ERROR')

        response = self.client.post(TOPUP_URL, '{', content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'VALIDATION_ERROR')
        self.assertFalse(WalletTx.objects.exists())
