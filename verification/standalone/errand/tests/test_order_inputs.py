import sqlite3
import unittest

from errand.services.order_inputs import (
    QueryPolicyPending, board_filters, mine_filters, ordinary_order_escrow,
    page_result,
)


class OrdinaryOrderTests(unittest.TestCase):
    def payload(self, **changes):
        return dict(title="  午餐  ", category="food", pickup_location="食堂",
                    dropoff_location="宿舍", reward_cents=500, deadline="2026-11-23T12:00:00+08:00") | changes

    def test_example_and_budget_default(self):
        item = {"item_name": "饭盒", "quantity": 2, "unit_price_cents": 700}
        self.assertEqual(ordinary_order_escrow(self.payload(est_cost_cents=3000, items=[item])), 3500)
        self.assertEqual(ordinary_order_escrow(self.payload()), 500)

    def test_amount_and_title_limits(self):
        for title, reward, budget in (("午餐", 100, 0), ("字"*120, 50000, 200000)):
            self.assertEqual(ordinary_order_escrow(self.payload(title=title, reward_cents=reward,
                                                                est_cost_cents=budget)), reward + budget)
        for key, invalid in {"title": [" 字 ", "字"*121], "reward_cents": [99, 50001, 101.5, True],
                             "est_cost_cents": [-1, 200001, False]}.items():
            for value in invalid:
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    ordinary_order_escrow(self.payload(**{key: value}))

    def test_required_fields_and_invalid_values(self):
        for key in self.payload():
            order = self.payload()
            del order[key]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                ordinary_order_escrow(order)
        for key, value in (("deadline", "2026-02-30T12:00:00Z"), ("pickup_location", " "),
                           ("category", "unknown"), ("urgency", "fast"), ("print_duplex", 0)):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                ordinary_order_escrow(self.payload(**{key: value}))

    def test_ordinary_categories_and_print_routing(self):
        for category in ("food", "medicine", "document", "other"):
            ordinary_order_escrow(self.payload(category=category, urgency="urgent"))
        with self.assertRaisesRegex(ValueError, "S19"):
            ordinary_order_escrow(self.payload(category="print"))

    def test_optional_text_and_datetime_types(self):
        ordinary_order_escrow(self.payload(description="食堂取餐", contact_phone=None))
        for key, value in (("description", []), ("contact_phone", 123), ("deadline", "2026-11-23")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                ordinary_order_escrow(self.payload(**{key: value}))

    def test_item_types_and_boundaries(self):
        item = {"item_name": "信封", "quantity": 1, "unit_price_cents": 0}
        for quantity in (1, 99):
            ordinary_order_escrow(self.payload(items=[item | {"quantity": quantity}]))
        for items in ({}, [None], [item | {"quantity": 0}], [item | {"quantity": 100}],
                      [item | {"unit_price_cents": -1}], [item | {"unit_price_cents": True}],
                      [{"item_name": "信封", "quantity": 1}]):
            with self.subTest(items=items), self.assertRaisesRegex(ValueError, "items"):
                ordinary_order_escrow(self.payload(items=items))


class QueryTests(unittest.TestCase):
    def test_known_board_enums_and_numeric_query_strings(self):
        self.assertEqual(board_filters({}), {})
        for category in ("food", "medicine", "print", "document", "other"):
            self.assertEqual(board_filters({"category": category, "status": "open", "urgency": "urgent",
                                            "page": "2", "page_size": "20"}),
                             dict(category=category, status="open", urgency="urgent", page=2, page_size=20))
        for field in ("category", "status", "urgency"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                board_filters({field: "bogus"})

    def test_keyword_matches_literal_sqlite_wildcards_and_backslash(self):
        keyword = r"50%_A\B"
        filters = board_filters({"q": keyword})
        with sqlite3.connect(":memory:") as db:
            for title, expected in ((keyword, 1), (r"500XA\B", 0), ("50%_AB", 0)):
                result = db.execute(r"SELECT ? LIKE ? ESCAPE '\'", (title, "%"+filters["q_like"]+"%"))
                self.assertEqual(result.fetchone()[0], expected)

    def test_mine_roles_and_status(self):
        for role in ("requester", "runner"):
            self.assertEqual(mine_filters({"role": role, "page": "1", "status": "completed"}),
                             dict(role=role, page=1, status="completed"))
        for fields in ({}, {"role": "admin"}, {"role": "runner", "status": "closed"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                mine_filters(fields)

    def test_all_declared_statuses_pass_without_assuming_default_filters(self):
        for status in ("open", "matched", "purchasing", "delivering", "completed",
                       "cancelled", "expired", "disputed"):
            with self.subTest(status=status):
                self.assertEqual(board_filters({"status": status}), {"status": status})
                self.assertEqual(mine_filters({"role": "runner", "status": status}),
                                 {"role": "runner", "status": status})

    def test_normal_page_response(self):
        self.assertEqual(page_result(3, 2, 2, [{"id": 101}]),
                         {"count": 3, "page": 2, "page_size": 2, "results": [{"id": 101}]})

    def test_unresolved_query_policy_not_applied(self):
        for fields in ({"sort": "latest"}, {"page": "0"}, {"page_size": "-1"}):
            with self.subTest(fields=fields), self.assertRaises(QueryPolicyPending):
                board_filters(fields)
        with self.assertRaisesRegex(ValueError, "page"):
            mine_filters({"role": "runner", "page": "1.5"})
