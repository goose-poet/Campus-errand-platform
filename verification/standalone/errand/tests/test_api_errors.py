import unittest

from errand.api_errors import error_response, rule_error_response
from errand.services.bid_rules import BidRuleViolation
from errand.services.rules import ActionForbidden, InvalidTransition


class ApiErrorTests(unittest.TestCase):
    def test_contract_status_codes_and_optional_fields(self):
        for code, expected in {"VALIDATION_ERROR": 400, "UNAUTHENTICATED": 401,
                               "FORBIDDEN": 403, "NOT_FOUND": 404, "INVALID_STATE": 409,
                               "DUPLICATE": 409, "INSUFFICIENT_BALANCE": 422,
                               "RULE_VIOLATION": 422}.items():
            with self.subTest(code=code):
                self.assertEqual(error_response(code, "提示"), (expected, {"code": code, "message": "提示"}))
        self.assertEqual(error_response("VALIDATION_ERROR", "必填", fields={"eta_minutes": "必填"})[1]
                         ["fields"], {"eta_minutes": "必填"})

    def test_known_domain_reasons_use_distinct_codes(self):
        for reason, code in (("duplicate_bid", "DUPLICATE"), ("task_not_open", "INVALID_STATE"),
                             ("bid_not_pending", "INVALID_STATE"), ("invalid_eta", "VALIDATION_ERROR"),
                             ("invalid_quote", "VALIDATION_ERROR"), ("invalid_message", "VALIDATION_ERROR"),
                             ("not_requester", "FORBIDDEN"), ("self_bid", "FORBIDDEN"),
                             ("quote_above_reward", "RULE_VIOLATION"), ("low_credit", "RULE_VIOLATION"),
                             ("runner_not_approved", "RULE_VIOLATION"), ("deadline_passed", "RULE_VIOLATION")):
            with self.subTest(reason=reason):
                self.assertEqual(rule_error_response(BidRuleViolation(reason))[1]["code"], code)
        self.assertEqual(rule_error_response(InvalidTransition("不可跳步"))[1]["code"], "INVALID_STATE")

    def test_only_domain_permission_denials_map_to_forbidden(self):
        self.assertEqual(rule_error_response(ActionForbidden("不允许"))[0], 403)
        self.assertIsNone(rule_error_response(PermissionError("filesystem")))

    def test_unknown_errors_have_no_mapping(self):
        for err in (BidRuleViolation("unknown"), RuntimeError()):
            self.assertIsNone(rule_error_response(err))
