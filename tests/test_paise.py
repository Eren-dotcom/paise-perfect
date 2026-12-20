"""PaisePerfect test suite. One command: python3 -m unittest discover -s tests -v

Named edge cases covered:
  - 1 paise split among many people; zero total; refund (negative) splits
  - huge amounts beyond float53 exactness (10**30)
  - zero weights, all-zero weights, negative weights, bool/float/str weights
  - percentages not summing to 10000 basis points
  - currency exponents: JPY (0), INR (2), KWD (3); excess decimals rejected
  - malformed amounts: exponent notation, separators, empty, float input
  - ledger balances sum to zero; settlement zeroes everyone exactly
  - property tests: seeded random splits always reconcile exactly,
    each share within 1 minor unit of its exact rational quota,
    deterministic, sign-symmetric
"""

import random
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from paise import (Ledger, SplitError, allocate, format_amount, parse_amount,
                   split_equal, split_percent)

ROOT = Path(__file__).resolve().parent.parent


class TestParseFormat(unittest.TestCase):
    def test_round_trip(self):
        for text, cur in [("0.00", "INR"), ("123.45", "INR"), ("-7.50", "USD"),
                          ("100", "JPY"), ("1.234", "KWD"), ("0.001", "KWD")]:
            self.assertEqual(format_amount(parse_amount(text, cur), cur),
                             text if "." in text or cur == "JPY" else text)

    def test_parse_values(self):
        self.assertEqual(parse_amount("100.00"), 10000)
        self.assertEqual(parse_amount("0.01"), 1)
        self.assertEqual(parse_amount("-0.01"), -1)
        self.assertEqual(parse_amount("500", "JPY"), 500)
        self.assertEqual(parse_amount("1.234", "KWD"), 1234)
        self.assertEqual(parse_amount(" 12.3 "), 1230)

    def test_excess_decimals_rejected_not_rounded(self):
        for text, cur in [("1.234", "INR"), ("100.5", "JPY"), ("1.2345", "KWD")]:
            with self.assertRaises(SplitError):
                parse_amount(text, cur)

    def test_malformed_amounts_rejected(self):
        for bad in ["", "abc", "1e3", "1,000.00", "12.34.56", ".5", "12.", "--5", "₹100"]:
            with self.assertRaises(SplitError, msg=bad):
                parse_amount(bad)

    def test_non_string_amount_rejected(self):
        for bad in [12.34, 100, None, True]:
            with self.assertRaises(SplitError):
                parse_amount(bad)

    def test_unknown_currency_rejected(self):
        with self.assertRaises(SplitError):
            parse_amount("1.00", "XXX")
        with self.assertRaises(SplitError):
            format_amount(100, None)

    def test_format_rejects_float_and_bool(self):
        for bad in [1.5, True, "100"]:
            with self.assertRaises(SplitError):
                format_amount(bad)


class TestAllocate(unittest.TestCase):
    def test_equal_split_exact(self):
        self.assertEqual(split_equal(10000, 3), [3334, 3333, 3333])
        self.assertEqual(split_equal(99999, 3), [33333, 33333, 33333])

    def test_one_paise_among_many(self):
        shares = split_equal(1, 10)
        self.assertEqual(shares, [1] + [0] * 9)
        self.assertEqual(sum(shares), 1)

    def test_zero_total(self):
        self.assertEqual(split_equal(0, 5), [0] * 5)
        self.assertEqual(allocate(0, [3, 1]), [0, 0])

    def test_refund_negative_sign_symmetric(self):
        self.assertEqual(split_equal(-10000, 3), [-3334, -3333, -3333])
        self.assertEqual(allocate(-7, [2, 1]), [-5, -2])

    def test_weighted_largest_remainder(self):
        # quotas 500.0 / 250.0 / 250.0 -> exact
        self.assertEqual(allocate(1000, [2, 1, 1]), [500, 250, 250])
        # quotas 33.33/33.33/33.33 of 100 -> leftover to lowest index on tie
        self.assertEqual(allocate(100, [1, 1, 1]), [34, 33, 33])
        # quotas 0.5/1.5 of 2 -> remainders tie, lowest index wins
        self.assertEqual(allocate(2, [1, 3]), [1, 1])

    def test_zero_weight_gets_exactly_zero(self):
        self.assertEqual(allocate(101, [1, 0, 1]), [51, 0, 50])
        self.assertEqual(allocate(1, [0, 1]), [0, 1])

    def test_huge_amount_beyond_float53(self):
        total = 10**30 + 7
        shares = allocate(total, [1, 1, 1])
        self.assertEqual(sum(shares), total)
        # total % 3 == 2, so two leftover units go to the first two indices
        self.assertEqual(shares, [total // 3 + 1, total // 3 + 1, total // 3])

    def test_single_participant_gets_all(self):
        self.assertEqual(allocate(12345, [7]), [12345])
        self.assertEqual(split_equal(-99, 1), [-99])

    def test_hostile_weights_rejected(self):
        for bad in [[], [0, 0], [1, -1], [1.5, 1], [True, 1], ["2", 1], None, "12"]:
            with self.assertRaises(SplitError, msg=repr(bad)):
                allocate(100, bad)

    def test_hostile_total_rejected(self):
        for bad in [100.0, True, "100", None]:
            with self.assertRaises(SplitError):
                allocate(bad, [1, 1])

    def test_participant_count_rejected(self):
        for bad in [0, -3, 2.5, True]:
            with self.assertRaises(SplitError):
                split_equal(100, bad)

    def test_percent_split(self):
        self.assertEqual(split_percent(10000, [5000, 3000, 2000]), [5000, 3000, 2000])
        self.assertEqual(split_percent(101, [3333, 3333, 3334]), [34, 33, 34])

    def test_percent_must_sum_to_10000(self):
        for bad in [[5000, 4999], [5000, 5001], [], [10001]]:
            with self.assertRaises(SplitError, msg=repr(bad)):
                split_percent(10000, bad)


class TestProperties(unittest.TestCase):
    def test_random_splits_reconcile_and_stay_within_one_of_quota(self):
        rng = random.Random(42)
        for _ in range(5000):
            n = rng.randint(1, 15)
            weights = [rng.randint(0, 100) for _ in range(n)]
            if sum(weights) == 0:
                weights[rng.randrange(n)] = 1
            total = rng.choice([rng.randint(-10**7, 10**7), rng.randint(-3, 3),
                                rng.randint(0, 10**25)])
            shares = allocate(total, weights)
            self.assertEqual(sum(shares), total)
            self.assertEqual(shares, allocate(total, weights))  # deterministic
            self.assertEqual(allocate(-total, weights), [-s for s in shares])
            W = sum(weights)
            for w, s in zip(weights, shares):
                quota = Fraction(abs(total) * w, W)
                self.assertLessEqual(abs(abs(s) - quota), 1)
                if w == 0:
                    self.assertEqual(s, 0)


class TestLedger(unittest.TestCase):
    def test_balances_sum_zero_and_settle_exact(self):
        ledger = Ledger("INR")
        ledger.add_expense("Asha", 100000, ["Asha", "Bina", "Cyrus"])
        ledger.add_expense("Bina", 99999, ["Asha", "Bina", "Cyrus"], weights=[2, 1, 1])
        ledger.add_expense("Cyrus", 1, ["Asha", "Bina", "Cyrus"])
        self.assertEqual(sum(ledger.balances.values()), 0)
        balances = dict(ledger.balances)
        for debtor, creditor, minor in ledger.settle():
            self.assertGreater(minor, 0)
            balances[debtor] += minor
            balances[creditor] -= minor
        self.assertTrue(all(b == 0 for b in balances.values()))

    def test_refund_expense(self):
        ledger = Ledger()
        ledger.add_expense("Asha", -10001, ["Asha", "Bina"])
        self.assertEqual(sum(ledger.balances.values()), 0)

    def test_duplicate_participants_merged(self):
        ledger = Ledger()
        shares = ledger.add_expense("Asha", 100, ["Bina", "Bina"])
        self.assertEqual(shares, [50, 50])
        self.assertEqual(ledger.balances["Bina"], -100)

    def test_hostile_ledger_input(self):
        ledger = Ledger()
        for call in [lambda: ledger.add_expense("", 100, ["A"]),
                     lambda: ledger.add_expense("A", 100, []),
                     lambda: ledger.add_expense("A", 100, [""]),
                     lambda: ledger.add_expense("A", 10.5, ["B"]),
                     lambda: Ledger("XXX")]:
            with self.assertRaises(SplitError):
                call()

    def test_settle_empty_ledger(self):
        self.assertEqual(Ledger().settle(), [])


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "cli.py", *args],
                              capture_output=True, text=True, cwd=ROOT)

    def test_split_cli(self):
        r = self.run_cli("split", "100.00", "Asha", "Bina", "Cyrus")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Asha: 33.34", r.stdout)
        self.assertIn("total: 100.00", r.stdout)

    def test_demo_and_verify_cli(self):
        self.assertEqual(self.run_cli("demo").returncode, 0)
        r = self.run_cli("verify")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("OK", r.stdout)

    def test_hostile_cli_input_no_traceback(self):
        for args in [["split", "abc", "A", "B"], ["split", "1.234", "A"],
                     ["split", "100.00"], ["nope"], ["split", "100", "--weights", "x", "A"]]:
            r = self.run_cli(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
