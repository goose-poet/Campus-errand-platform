import unittest

from errand.api_errors import rule_error_response
from errand.services.account_inputs import (
    AccountInputError, InvalidCredentials, authenticate_login, login_inputs, registration_inputs,
)


class AccountInputTests(unittest.TestCase):
    valid = {"username": "student", "email": "test@example.org", "password": " a "}

    def test_registration_fields_only_without_applying_pending_policies(self):
        self.assertEqual(registration_inputs(self.valid), self.valid)
        data = self.valid | {"phone": "+85212345678", "role": "admin"}
        self.assertEqual(registration_inputs(data), self.valid | {"phone": "+85212345678"})

    def test_missing_or_invalid_registration_fields(self):
        for field in self.valid:
            for bad in (None, "", 123):
                with self.subTest(field=field, bad=bad), self.assertRaises(AccountInputError):
                    registration_inputs(self.valid | {field: bad})
            with self.subTest(missing=field), self.assertRaises(AccountInputError):
                registration_inputs({k: v for k, v in self.valid.items() if k != field})
        for email in ("not-an-address", "@example.org", "a@", "a@@b", "a b@example.org"):
            with self.subTest(email=email), self.assertRaises(AccountInputError):
                registration_inputs(self.valid | {"email": email})
        with self.assertRaises(AccountInputError):
            registration_inputs(self.valid | {"phone": 123})

    def test_login_needs_credentials_only_and_preserves_password(self):
        self.assertEqual(login_inputs(self.valid), {"username": "student", "password": " a "})
        for data in (None, [], {}, {"username": "student"}, {"password": "pw"},
                     {"username": "  ", "password": "pw"}, {"username": "student", "password": ""}):
            with self.subTest(data=data), self.assertRaises(AccountInputError) as caught:
                login_inputs(data)
            self.assertEqual(rule_error_response(caught.exception)[0], 400)

    def test_auth_outcomes_do_not_reveal_account_existence(self):
        # Stand-in for Django authenticate: a user object or None. No DB/Token claims.
        def verify(username, password):
            return 11 if (username, password) == ("student", "right") else None

        self.assertEqual(authenticate_login({"username": "student", "password": "right"}, verify), 11)
        failures = []
        for name in ("student", "unknown"):
            with self.assertRaises(InvalidCredentials) as caught:
                authenticate_login({"username": name, "password": "wrong"}, verify)
            failures.append(rule_error_response(caught.exception))
        self.assertEqual(failures[0], failures[1])
        self.assertEqual(failures[0][0], 400)
        self.assertNotIn("wrong", str(failures))
