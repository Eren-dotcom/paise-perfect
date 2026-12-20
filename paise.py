"""PaisePerfect: exact money splitting in integer minor units.

No floating point anywhere. Amounts are integers of minor units
(paise, cents, fils, yen). Splits use the largest-remainder method,
so shares always sum to the total exactly, to the last paise.
"""

import re

# ISO 4217 minor-unit exponents for the currencies we support.
CURRENCIES = {
    "INR": 2, "USD": 2, "EUR": 2, "GBP": 2, "AED": 2, "SGD": 2,
    "JPY": 0, "KRW": 0,
    "KWD": 3, "BHD": 3, "OMR": 3,
}

MAX_PARTICIPANTS = 100_000
_AMOUNT_RE = re.compile(r"^([+-]?)(\d+)(?:\.(\d+))?$")


class SplitError(ValueError):
    """Raised for any invalid input. Messages are judge-readable."""


def _check_int(value, what):
    # bool is a subclass of int; True is not an amount of money.
    if isinstance(value, bool) or not isinstance(value, int):
        raise SplitError(f"{what} must be an integer, got {type(value).__name__}: {value!r}")
    return value


def exponent(currency):
    if not isinstance(currency, str) or currency.upper() not in CURRENCIES:
        raise SplitError(f"unsupported currency: {currency!r} (supported: {', '.join(sorted(CURRENCIES))})")
    return CURRENCIES[currency.upper()]


def parse_amount(text, currency="INR"):
    """Parse a decimal string into integer minor units, exactly.

    Rejects floats, exponent notation, thousands separators, and more
    decimal places than the currency allows (no silent rounding).
    """
    exp = exponent(currency)
    if not isinstance(text, str):
        raise SplitError(f"amount must be a string like '123.45', got {type(text).__name__}")
    m = _AMOUNT_RE.match(text.strip())
    if not m:
        raise SplitError(f"malformed amount: {text!r} (expected digits with optional decimal part)")
    sign, whole, frac = m.groups()
    frac = frac or ""
    if len(frac) > exp:
        raise SplitError(
            f"{text!r} has {len(frac)} decimal places but {currency.upper()} allows {exp}; "
            "refusing to round money silently"
        )
    minor = int(whole) * 10 ** exp + int(frac.ljust(exp, "0") or 0)
    return -minor if sign == "-" else minor


def format_amount(minor, currency="INR"):
    """Format integer minor units as a decimal string. Exact inverse of parse_amount."""
    exp = exponent(currency)
    _check_int(minor, "minor units")
    sign = "-" if minor < 0 else ""
    whole, frac = divmod(abs(minor), 10 ** exp)
    if exp == 0:
        return f"{sign}{whole}"
    return f"{sign}{whole}.{frac:0{exp}d}"


def allocate(total, weights):
    """Split `total` minor units proportionally to integer `weights`.

    Largest-remainder method: each share starts at floor(total*w/W);
    the leftover units go one each to the largest fractional remainders,
    ties broken by lowest index. Deterministic, and shares always sum
    to `total` exactly. Negative totals (refunds) are sign-symmetric:
    allocate(-t, w) == [-s for s in allocate(t, w)].
    Zero-weight participants always receive exactly zero.
    """
    _check_int(total, "total")
    if not isinstance(weights, (list, tuple)) or len(weights) == 0:
        raise SplitError("weights must be a non-empty list of integers")
    if len(weights) > MAX_PARTICIPANTS:
        raise SplitError(f"too many participants: {len(weights)} (max {MAX_PARTICIPANTS})")
    for w in weights:
        _check_int(w, "weight")
        if w < 0:
            raise SplitError(f"weights must be non-negative, got {w}")
    total_weight = sum(weights)
    if total_weight == 0:
        raise SplitError("at least one weight must be positive")
    if total < 0:
        return [-s for s in allocate(-total, weights)]

    shares, remainders = [], []
    for w in weights:
        q, r = divmod(total * w, total_weight)  # exact integer arithmetic
        shares.append(q)
        remainders.append(r)
    leftover = total - sum(shares)
    # leftover < number of non-zero remainders, so zero-weight entries
    # (remainder 0) can never receive a leftover unit.
    order = sorted(range(len(weights)), key=lambda i: (-remainders[i], i))
    for i in order[:leftover]:
        shares[i] += 1
    return shares


def split_equal(total, n):
    """Split `total` minor units equally among `n` people."""
    _check_int(n, "participant count")
    if n <= 0:
        raise SplitError(f"participant count must be positive, got {n}")
    return allocate(total, [1] * n)


def split_percent(total, basis_points):
    """Split by percentages given in basis points (10000 = 100.00%).

    The basis points must sum to exactly 10000; anything else is a
    caller bug we refuse to paper over.
    """
    if not isinstance(basis_points, (list, tuple)) or len(basis_points) == 0:
        raise SplitError("basis_points must be a non-empty list of integers")
    for bp in basis_points:
        _check_int(bp, "basis points")
    if sum(basis_points) != 10_000:
        raise SplitError(f"basis points must sum to exactly 10000, got {sum(basis_points)}")
    return allocate(total, list(basis_points))


class Ledger:
    """Group expense ledger: who paid, who owes, exact settlement plan.

    Balances are integer minor units and always sum to zero.
    """

    def __init__(self, currency="INR"):
        exponent(currency)  # validate early
        self.currency = currency.upper()
        self.balances = {}

    def add_expense(self, payer, amount_minor, participants, weights=None):
        """Record `payer` paying `amount_minor` split among `participants`.

        Returns the per-participant shares. Duplicate participant names
        are merged by summing their shares.
        """
        _check_int(amount_minor, "amount")
        if not isinstance(payer, str) or not payer.strip():
            raise SplitError("payer must be a non-empty name")
        if not isinstance(participants, (list, tuple)) or len(participants) == 0:
            raise SplitError("participants must be a non-empty list of names")
        for name in participants:
            if not isinstance(name, str) or not name.strip():
                raise SplitError(f"participant names must be non-empty strings, got {name!r}")
        if weights is None:
            weights = [1] * len(participants)
        shares = allocate(amount_minor, list(weights))
        self.balances[payer] = self.balances.get(payer, 0) + amount_minor
        for name, share in zip(participants, shares):
            self.balances[name] = self.balances.get(name, 0) - share
        return shares

    def settle(self):
        """Greedy settlement: list of (debtor, creditor, minor) transfers.

        Applying every transfer zeroes every balance exactly.
        Deterministic: largest amounts first, name order breaks ties.
        """
        debtors = sorted(([n, -b] for n, b in self.balances.items() if b < 0),
                         key=lambda x: (-x[1], x[0]))
        creditors = sorted(([n, b] for n, b in self.balances.items() if b > 0),
                           key=lambda x: (-x[1], x[0]))
        transfers = []
        i = j = 0
        while i < len(debtors) and j < len(creditors):
            pay = min(debtors[i][1], creditors[j][1])
            transfers.append((debtors[i][0], creditors[j][0], pay))
            debtors[i][1] -= pay
            creditors[j][1] -= pay
            if debtors[i][1] == 0:
                i += 1
            if creditors[j][1] == 0:
                j += 1
        return transfers
