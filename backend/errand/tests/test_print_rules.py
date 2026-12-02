import unittest

from errand.services.rules import (
    estimate_print_price,
    validate_print_field_scope,
)


class PrintRulesTests(unittest.TestCase):
    def quote(self, **changes):
        spec = dict(pages=3, copies=2, color_mode="bw", duplex=0, paper_size="A4")
        return estimate_print_price(**(spec | changes))

    def test_page_and_copy_limits_are_inclusive(self):
        for pages in (1, 1000):
            for copies in (1, 50):
                with self.subTest(pages=pages, copies=copies):
                    self.assertEqual(self.quote(pages=pages, copies=copies), pages * copies * 20)

    def test_invalid_counts_are_rejected_before_pricing(self):
        for field, values in (("pages", (0, 1001, 1.5, True)),
                              ("copies", (0, 51, 1.5, False))):
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                    self.quote(**{field: value})

    def test_each_sheet_is_charged_at_its_paper_and_color_rate(self):
        for paper, color, rate in (("A4", "bw", 20), ("A4", "color", 80),
                                   ("A3", "bw", 40), ("A3", "color", 160)):
            with self.subTest(paper=paper, color=color):
                self.assertEqual(self.quote(paper_size=paper, color_mode=color), 6 * rate)
                self.assertEqual(self.quote(paper_size=paper, color_mode=color, duplex=1), 4 * rate)

    def test_duplex_rounds_each_copy_independently(self):
        for pages, copies, sheets in ((1, 2, 2), (3, 2, 4), (4, 2, 4), (999, 50, 25000)):
            with self.subTest(pages=pages, copies=copies):
                self.assertEqual(self.quote(pages=pages, copies=copies, duplex=1), sheets * 20)

    def test_invalid_specifications_are_rejected(self):
        for field, value in (("paper_size", "A5"), ("color_mode", "sepia"),
                             ("duplex", 2), ("duplex", -1), ("duplex", 0.5)):
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                self.quote(**{field: value})

    def test_non_print_orders_have_no_valued_print_fields(self):
        fields = dict(print_pages=1, print_copies=1, print_color="bw", print_duplex=0,
                      print_paper="A4", print_price_cents=0)
        validate_print_field_scope("food", {"reward_cents": 500})
        validate_print_field_scope("food", dict.fromkeys(fields))
        validate_print_field_scope("print", fields)
        for field, value in fields.items():
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                validate_print_field_scope("food", {field: value})
