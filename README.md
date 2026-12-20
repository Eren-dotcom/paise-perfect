# PaisePerfect — exact-paise money splitting

**Discipline: Precision** (Code Olympics Winter Championship 2026)

Split a bill three ways and the shares should add up to the bill.
With floats they often don't: `100.00 / 3` rounds to `33.33` three times
and a paise vanishes. PaisePerfect never uses floating point. Every amount
is an integer of minor units (paise, cents, fils, yen), and every split
uses the largest-remainder method, so shares reconcile **exactly, to the
last paise** — proven by property tests, not claimed.

## Run it

Requires Python 3.10+. No dependencies, nothing to install.

```bash
python3 cli.py split 100.00 Asha Bina Cyrus
# Asha: 33.34 INR (3334 minor)
# Bina: 33.33 INR (3333 minor)
# Cyrus: 33.33 INR (3333 minor)
# total: 100.00 INR (exact, 10000 minor)

python3 cli.py split 999.99 --weights 2,1,1 Asha Bina Cyrus
python3 cli.py split 100.00 --percent 50,30,20 Asha Bina Cyrus
python3 cli.py split 500 --currency JPY Asha Bina
python3 cli.py demo     # group ledger + exact settlement plan
python3 cli.py verify   # 20,000 seeded random splits, all reconcile exactly
```

## Run the tests (one command)

```bash
python3 -m unittest discover -s tests -v
```

29 tests, including 5,000 seeded property cases. Bad CLI input exits with
code 2 and a clear message — never a traceback.

## How it works

- **Integer minor units only.** `parse_amount("12.34", "INR") == 1234`.
  Currency exponents follow ISO 4217: JPY/KRW 0, INR/USD/EUR/GBP/AED/SGD 2,
  KWD/BHD/OMR 3. Amounts with more decimals than the currency allows are
  **rejected, not rounded** — silently rounding money is how paise vanish.
- **Largest-remainder allocation.** Each share starts at
  `floor(total * weight / total_weight)` in exact integer arithmetic; the
  leftover units go one each to the largest fractional remainders, ties
  broken by lowest index. Deterministic: same input, same output, always.
- **Refunds are sign-symmetric:** `allocate(-t, w) == [-s for s in allocate(t, w)]`.
- **Zero weight means exactly zero** — leftover units provably never reach
  a zero-weight participant (leftover < count of non-zero remainders).
- **Percentages are basis points** and must sum to exactly 10000.
- **Ledger + settlement:** record who paid for whom; balances always sum
  to zero; `settle()` emits transfers that zero everyone exactly.

## Edge cases named and covered by tests

1 paise among 10 people · zero total · negative/refund splits · amounts
beyond float53 exactness (10³⁰) · zero weights · all-zero weights ·
negative/float/bool/string weights · percentages summing to 9999/10001 ·
excess decimal places per currency · malformed amounts (`1e3`, `1,000.00`,
`.5`, empty) · duplicate participant names · empty ledger settlement ·
hostile CLI input (exit 2, no traceback) · property invariants: exact sum,
each share within 1 minor unit of its exact rational quota, determinism,
sign symmetry.

**Not handled, honestly:** currencies outside the supported list above
(unknown codes are rejected, not guessed); foreign-exchange conversion
(splitting happens within one currency); amounts typed with thousands
separators or currency symbols (rejected as malformed).

## Decisions

- Python standard library only, two files (`paise.py`, `cli.py`), so a
  judge can read the whole program and run it from a clean checkout.
- Reject-don't-round at every boundary: if input is ambiguous, the error
  says why instead of the program guessing with someone's money.
- Largest-remainder over "first person absorbs the rounding": the extra
  paise goes to whoever's exact quota was closest to the next whole unit,
  which is the fairest deterministic rule and keeps every share within
  1 minor unit of exact.

## AI tool use disclosure

Built with AI assistance (Muse, an AI coding agent) under the direction
of the entrant, who chose the concept and lane, reviewed the algorithm
and edge-case list, and can explain every part of the code. The AI wrote
the implementation and tests; all correctness claims above are backed by
the shipped test suite, which judges are invited to run and to break.
