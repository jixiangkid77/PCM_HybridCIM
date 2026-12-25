#!/usr/bin/env python3
"""bank_rule.py   How many single-port banks let every placement of protected weights fit into the conversion time.

The protected weights of a step have consecutive addresses, address p in bank p mod M at row floor(p / M). A step has K
lanes and its crossbar result comes T cycles after its start. A bank read takes two cycles; the first row is read before
the start, the words of row r (from 0) are taken 2 r + 1 cycles after the start and their products are in the sum 2 r + 3
cycles after it (rtl/e38/e38_exact.v). R rows therefore need 2 R + 1 cycles. n consecutive addresses touch at most
ceil((M + n - 1) / M) rows. Every number of weights from 0 to K at every first address fits if and only if
2 ceil((M + K - 1) / M) + 1 <= T, and the fewest banks are M = ceil((K - 1) / (floor((T - 1) / 2) - 1)) for K >= 2, T >= 5.
Without the read before the start every row comes two cycles later, 2 R + 3 <= T.

This holds for protected weights stored without gaps, one output per step and steps at least T + 1 cycles apart. An address
is split into bank and row by its bits alone if M is a power of two. I compare the rule with an enumeration of all first
addresses and all numbers of weights.

Usage (from the repository root): python3 scripts/analysis/bank_rule.py
Output: reports/analysis/bank_rule.txt
"""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
LANES, TIMES = (9, 16, 25, 32, 64, 128, 256), range(5, 129)


def rows(first, n, m):
    """rows of m banks that hold n consecutive addresses from `first`"""
    return 0 if n == 0 else (first + n - 1) // m - first // m + 1


def fewest(k, t):
    """the fewest banks by enumeration"""
    return next(m for m in range(1, k + 1) if all(2 * rows(s, n, m) + 1 <= t for s in range(m) for n in (k,) + tuple(range(k))))


def rule(k, t):
    return -(-(k - 1) // ((t - 1) // 2 - 1))


def main():
    log = []

    def say(x):
        log.append(x)
        print(x)
    bad = [(k, t) for k in LANES for t in TIMES if fewest(k, t) != rule(k, t)]
    say(f"{len(LANES) * len(TIMES)} pairs of lanes K and cycles T, K in {LANES}, T from {TIMES[0]} to {TIMES[-1]}: the rule and the enumeration differ in {len(bad)}")
    show = (9, 16, 32, 64, 128)
    say("fewest banks    " + "".join(f"T = {t:<6d}" for t in show))
    for k in LANES:
        say(f"  K = {k:<10d}" + "".join(f"{rule(k, t):<10d}" for t in show))
    say(f"final design, K = 25, T = 9: {rule(25, 9)} banks; most rows of a step {max(rows(s, 25, 8) for s in range(8))} with 8 banks, {max(rows(s, 25, 7) for s in range(7))} with 7; "
        f"{rule(25, 7)} banks without the read before the start")
    os.makedirs(os.path.join(ROOT, "reports", "analysis"), exist_ok=True)
    open(os.path.join(ROOT, "reports", "analysis", "bank_rule.txt"), "w").write("\n".join(log) + "\n")
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
