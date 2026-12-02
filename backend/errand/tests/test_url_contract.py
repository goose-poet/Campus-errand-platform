from django.test import SimpleTestCase
from django.urls import resolve


class IntegratedRoutesTests(SimpleTestCase):
    def test_registered_methods_match_development_plan(self):
        routes = [
            ('F01', 'POST', 'auth/register/'), ('F02', 'POST', 'auth/login/'),
            ('F03', 'POST', 'auth/logout/'), ('F04', 'GET', 'auth/me/'),
            ('F08', 'GET', 'tasks/'), ('F09', 'POST', 'tasks/'),
            ('F10', 'GET', 'tasks/1/'), ('F11', 'POST', 'tasks/1/cancel/'),
            ('F12', 'GET', 'tasks/mine/'), ('F15', 'POST', 'tasks/1/bids/'),
            ('F16', 'GET', 'tasks/1/bids/'), ('F17', 'POST', 'bids/1/accept/'),
            ('F23', 'GET', 'wallet/'), ('F24', 'GET', 'wallet/transactions/'),
            ('F25', 'POST', 'wallet/topup/'),
        ]
        for feature, method, route in routes:
            with self.subTest(feature=feature):
                view = resolve('/api/' + route).func.cls()
                self.assertIn(method, view.allowed_methods)
