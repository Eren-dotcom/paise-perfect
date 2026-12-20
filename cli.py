#!/usr/bin/env python3
"""PaisePerfect CLI. Bad input exits 2 with a clear message, never a traceback.

Examples:
  python3 cli.py split 100.00 Asha Bina Cyrus
  python3 cli.py split 999.99 --currency INR --weights 2,1,1 Asha Bina Cyrus
  python3 cli.py split 100.00 --percent 50,30,20 Asha Bina Cyrus
  python3 cli.py demo
  python3 cli.py verify
"""

import random
import sys

from paise import Ledger, SplitError, allocate, format_amount, parse_amount, split_percent


def _parse_int_list(text, what):
    try:
        return [int(part) for part in text.split(",")]
    except ValueError:
        raise SplitError(f"{what} must be comma-separated integers, got {text!r}")


def cmd_split(args):
    currency, weights, percent, rest = "INR", None, None, []
    i = 0
    while i < len(args):
        if args[i] == "--currency" and i + 1 < len(args):
            currency, i = args[i + 1], i + 2
        elif args[i] == "--weights" and i + 1 < len(args):
            weights, i = _parse_int_list(args[i + 1], "weights"), i + 2
        elif args[i] == "--percent" and i + 1 < len(args):
            # Percent strings like 33.33 -> basis points, parsed exactly.
            percent = [parse_amount(p, "USD") for p in args[i + 1].split(",")]
            i += 2
        elif args[i].startswith("--"):
            raise SplitError(f"unknown option {args[i]!r}")
        else:
            rest.append(args[i])
            i += 1
    if len(rest) < 2:
        raise SplitError("usage: split AMOUNT [--currency INR] [--weights 2,1,1 | --percent 50,30,20] NAME...")
    amount_text, names = rest[0], rest[1:]
    total = parse_amount(amount_text, currency)
    if percent is not None:
        if len(percent) != len(names):
            raise SplitError(f"{len(percent)} percentages for {len(names)} people")
        shares = split_percent(total, percent)
    else:
        if weights is not None and len(weights) != len(names):
            raise SplitError(f"{len(weights)} weights for {len(names)} people")
        shares = allocate(total, weights or [1] * len(names))
    for name, share in zip(names, shares):
        print(f"{name}: {format_amount(share, currency)} {currency.upper()} ({share} minor)")
    print(f"total: {format_amount(sum(shares), currency)} {currency.upper()} "
          f"(exact, {sum(shares)} minor)")


def cmd_demo(_args):
    ledger = Ledger("INR")
    print("Goa trip ledger (INR):")
    ledger.add_expense("Asha", parse_amount("1000.00"), ["Asha", "Bina", "Cyrus"])
    print("  Asha paid 1000.00 hotel, split 3 ways")
    ledger.add_expense("Bina", parse_amount("999.99"), ["Asha", "Bina", "Cyrus"], weights=[2, 1, 1])
    print("  Bina paid 999.99 dinner, weighted 2:1:1")
    ledger.add_expense("Cyrus", parse_amount("0.01"), ["Asha", "Bina", "Cyrus"])
    print("  Cyrus paid 0.01 (one paise), split 3 ways")
    for name in sorted(ledger.balances):
        print(f"  balance {name}: {format_amount(ledger.balances[name])}")
    print("Settlement (exact to the paise):")
    for debtor, creditor, minor in ledger.settle():
        print(f"  {debtor} -> {creditor}: {format_amount(minor)} INR ({minor} paise)")


def cmd_verify(_args):
    """Seeded property self-check: random splits must reconcile exactly."""
    rng = random.Random(20261220)
    cases = 20_000
    for _ in range(cases):
        n = rng.randint(1, 12)
        weights = [rng.randint(0, 50) for _ in range(n)]
        if sum(weights) == 0:
            weights[0] = 1
        total = rng.choice([rng.randint(-10**6, 10**6), rng.randint(0, 5), 10**30 + 7])
        shares = allocate(total, weights)
        assert sum(shares) == total, (total, weights, shares)
        assert allocate(-total, weights) == [-s for s in shares]
    print(f"verify: {cases} random splits reconciled exactly, sign-symmetric. OK")


COMMANDS = {"split": cmd_split, "demo": cmd_demo, "verify": cmd_verify}


def main(argv):
    if len(argv) < 2 or argv[1] not in COMMANDS:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        COMMANDS[argv[1]](argv[2:])
    except SplitError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
