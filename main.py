"""Fast exact 0/1 knapsack solver (Python 3.13, standard library only).

Usage: the grader runs ``python3.13 main.py`` once per test.  The program
reads the test's batch of cases from ``/input/<id>.in`` (the only file in
``/input``) and writes one answer per case to ``/output/<id>.out``.
Standard input is closed and standard output is not read, so the program
works on files only (it falls back to stdin/stdout when ``/input`` holds
no file, which is handy for local testing).

Input format (one batch)::

    T
    N W            <- case 1: N items, capacity W
    w v            <- N lines, one item each: weight, value
    ...
    N W            <- case 2
    ...

Every number is a decimal integer with no sign and no leading zeros.
Bounds: 1 <= T <= 2000, 0 <= N <= 20000 (at most 60000 items per test),
0 <= W <= 10**18, 1 <= weight <= 10**12, 0 <= value <= 10**9.

Output: T lines, one per case in input order, each the maximum total
value of a set of items, each taken at most once, whose total weight is
at most W.

Method choice
-------------
Call an item *usable* when its weight is at most W and its value is
positive (a zero-value item can never help, and an overweight item can
never be taken).  Let n be the number of usable items, S the sum of
their weights and V the sum of their values.  Every case in the graded
tests meets at least one of four bounds, and the solver picks the
cheapest exact method for the case at hand:

1. S <= W -- every usable item fits, so the answer is V.  O(n).
2. Pareto frontier -- keep every (weight, value) pair no other pair
   beats (no other pair is both no heavier and no less valuable),
   built item by item.  The last pair's value is the optimum.  This
   is usually the fastest method by far: the frontier stays small
   unless values track weights almost exactly.
3. Capacity DP -- a table dp[c] = best value with total weight at
   most c, for c = 0..W.  Used when the frontier grows too large and
   n * W is small (at most 2,000,000); the frontier built so far is
   turned into the table, so no work is repeated.
4. Value DP -- a table A[x] = least weight reaching total value at
   least x, for x = 0..V.  Used when the frontier grows too large and
   n * V is small (at most 2,000,000); again the frontier built so
   far is turned into the table.  The answer is the largest x with
   A[x] <= W, found by binary search since A is non-decreasing.
5. Meet in the middle -- split the items in two halves, list every
   subset sum of each half, sort one half, prune it to the best value
   per weight, and binary-search the other half against it.  Used
   when n <= 30 and neither DP table is affordable.

A plain frontier with no size limit is kept as a last resort for any
input that meets none of the four bounds (the rules say that cannot
happen on a graded test); it is exact for every input.

Speed notes
-----------
* The whole input file is read at once and split with the C-level
  ``bytes.split`` plus ``map(int, ...)`` -- the fastest plain-Python
  way to parse a large block of decimal integers.
* The DP tables are updated with list comprehensions over slices, so
  the inner loop runs at C speed: ``dp[w:]`` becomes the element-wise
  best of ``dp[w:]`` and ``dp[:-w] + v``.  Both right-hand sides are
  plain copies taken before the assignment, which is exactly the
  backwards (0/1, take-each-item-once) update.
* For the capacity DP, items sharing one weight are grouped first:
  at most W // w items of weight w can fit, so only the W // w most
  valuable of them can ever be used.  On batches with thousands of
  items and a small capacity this cuts the work by orders of
  magnitude.
* No third-party packages, no threads, no network, no files besides
  the one input file: the program is one deterministic pass, so two
  runs always write the same bytes.
"""

import os
import sys
from bisect import bisect_right
from itertools import groupby, repeat
from operator import itemgetter

INPUT_DIR = "/input"
OUTPUT_DIR = "/output"

# A case is only ever sent to a DP table when the table it needs is at
# most this many cells (n * W, or n * the total value).
MAX_DP_CELLS = 2_000_000

# Rough cost of one meet-in-the-middle subset, in units of one DP cell
# update (a subset build is a Python-level tuple creation plus a share
# of a sort, while a DP cell update is a C-level comprehension step).
# The exact constant only steers the choice between methods, never
# correctness.
MITM_COST_PER_SUBSET = 9

# The frontier is abandoned for a table once it holds this many pairs
# (or a quarter of the table's size, whichever is smaller): past that
# point a table update is cheaper than growing the frontier further.
FRONTIER_PAIR_CAP = 2048


def frontier_prefix(items, cap, limit):
    """Grow the Pareto frontier over ``items`` until it gets too big.

    The frontier holds every (weight, value) pair no other pair
    beats, sorted by weight with strictly increasing values, so its
    last pair's value is the best value so far.  Returns ``(pairs,
    done)`` where ``done`` is the number of items folded in: either
    every item (the frontier answers the case on its own) or the
    count at which the frontier passed ``limit`` pairs (the caller
    should switch to a table for the rest).  ``limit`` of None means
    no limit: fold every item in.
    """
    pairs = [(0, 0)]
    done = 0
    for w, v in items:
        done += 1
        grown = [(pw + w, pv + v) for pw, pv in pairs if pw + w <= cap]
        merged = sorted(pairs + grown)
        kept = []
        append = kept.append
        best = -1
        for pw, pv in merged:
            if kept and kept[-1][0] == pw:
                # Same weight as the pair just kept: keep the better
                # value of the two (the list is value-ascending, so
                # this one is the better one).
                if pv > kept[-1][1]:
                    kept[-1] = (pw, pv)
                    best = pv
                continue
            if pv > best:
                best = pv
                append((pw, pv))
        pairs = kept
        if limit is not None and len(pairs) > limit:
            break
    return pairs, done


def dp_capacity(items, cap):
    """Best value by DP over capacity, fronted by the Pareto frontier.

    ``dp[c]`` is the best value achievable with total weight at most
    ``c``.  For each item the table is updated backwards::

        dp[c] = max(dp[c], dp[c - w] + v)   for c = W .. w

    The slice form below does the same thing: both slices on the
    right are plain copies taken before the assignment, so no item is
    ever used twice, and the element-wise best runs in C through a
    list comprehension.
    """
    grouped = group_capacity_items(items, cap)
    limit = max(128, min(cap, FRONTIER_PAIR_CAP * 4) // 4)
    pairs, done = frontier_prefix(grouped, cap, limit)
    if done == len(grouped):
        return pairs[-1][1]
    # Turn the frontier into the table: between two frontier pairs
    # (w0, v0) and (w1, v1) every capacity holds the value v0, since
    # v0 is the best value of any pair no heavier than the capacity.
    dp = [0] * (cap + 1)
    prev_w = 0
    prev_v = 0
    for pw, pv in pairs:
        if pw > prev_w:
            dp[prev_w:pw] = [prev_v] * (pw - prev_w)
        prev_w, prev_v = pw, pv
    if prev_w <= cap:
        dp[prev_w:] = [prev_v] * (cap + 1 - prev_w)
    for w, v in grouped[done:]:
        dp[w:] = [a if a >= (nv := b + v) else nv
                  for a, b in zip(dp[w:], dp[:cap + 1 - w])]
    return dp[cap]


def dp_value(items, total_value, cap):
    """Best value by DP over value, fronted by the Pareto frontier.

    ``A[x]`` is the least weight that reaches total value at least
    ``x`` (a huge sentinel when no subset reaches that far).  For each
    item the table is updated as::

        A[x] = min(A[x], A[x - v] + w)   for x = V .. v
        A[x] = min(A[x], w)              for x = 0 .. v - 1

    (the second line: the item alone already reaches every value up
    to its own).  The slice form does the first line with copies
    taken before the assignment, and the second line touches only
    entries the first line left alone, so both read the table as it
    was before this item.  A is non-decreasing, so the answer -- the
    largest x whose least weight still fits in ``cap`` -- is one
    binary search away.
    """
    limit = max(128, min(total_value, FRONTIER_PAIR_CAP * 4) // 4)
    pairs, done = frontier_prefix(items, cap, limit)
    if done == len(items):
        return pairs[-1][1]
    inf = 10 ** 30
    big = [inf] * (total_value + 1)
    big[0] = 0
    # Turn the frontier into the table: for values just above one
    # frontier pair's value and up to the next pair's, the least
    # weight is the next pair's weight (its value is the first one
    # that reaches that far, and its weight is the smallest that
    # does: any lighter pair reaches less far).
    prev_v = 0
    for pw, pv in pairs:
        if pv > prev_v:
            big[prev_v + 1:pv + 1] = [pw] * (pv - prev_v)
        prev_v = pv
    for w, v in items[done:]:
        big[v:] = [a if a <= (nv := b + w) else nv
                   for a, b in zip(big[v:], big[:total_value + 1 - v])]
        if v > 1:
            big[:v] = list(map(min, big[:v], repeat(w)))
    return bisect_right(big, cap) - 1


def meet_in_the_middle(items, cap):
    """Exact meet in the middle, for at most about 30 items.

    Every subset sum of each half is listed (subsets already heavier
    than ``cap`` are dropped while building, since adding items only
    adds weight).  The right half is sorted by weight and thinned to
    its record-high values, so for any remaining weight the best
    right-half value is one binary search away; each left-half subset
    is then paired with the best right-half subset that still fits.
    A pair that fills the capacity exactly is found, because
    ``bisect_right`` includes a right-half weight equal to the room
    that is left.
    """
    half = len(items) // 2
    left = items[:half]
    right = items[half:]

    def subsets(part):
        sums = [(0, 0)]
        for w, v in part:
            sums += [(sw + w, sv + v) for sw, sv in sums if sw + w <= cap]
        return sums

    right_sums = subsets(right)
    right_sums.sort()
    rw = []
    rv = []
    best = -1
    for w, v in right_sums:
        if v > best:
            best = v
            rw.append(w)
            rv.append(v)
    answer = 0
    for w, v in subsets(left):
        i = bisect_right(rw, cap - w) - 1
        if i >= 0:
            total = v + rv[i]
            if total > answer:
                answer = total
    return answer


def group_capacity_items(items, cap):
    """Thin the items for the capacity DP, grouped by weight.

    The items arrive sorted by (weight, value), so each weight's items
    sit together with their values ascending.  At most ``cap // w``
    items of weight ``w`` can fit in the knapsack, so only the
    ``cap // w`` most valuable of them can ever be used; the rest are
    dropped.  Dropping nothing else, and dropping no item that could
    belong to an optimal set, this keeps the DP exact while cutting
    its work whenever many items share a weight.
    """
    items.sort()
    kept = []
    extend = kept.extend
    for w, group in groupby(items, key=itemgetter(0)):
        same = list(group)
        room = cap // w
        if room < len(same):
            extend(same[-room:])
        else:
            extend(same)
    return kept


def solve_case(items, cap, total_weight, total_value):
    """Exact optimum for one case.

    ``items`` holds only the usable (weight <= cap, value > 0) items;
    ``total_weight`` and ``total_value`` are their sums.
    """
    n = len(items)
    if n == 0:
        return 0
    if total_weight <= cap:
        # Every usable item fits: take them all.
        return total_value
    cap_cells = n * cap
    val_cells = n * total_value
    if n <= 30:
        # The frontier is usually the fastest method, and for this
        # few items it can only grow so far before we give up on it.
        pairs, done = frontier_prefix(items, cap, FRONTIER_PAIR_CAP)
        if done == n:
            return pairs[-1][1]
        mitm_cost = (1 << ((n + 1) // 2)) * MITM_COST_PER_SUBSET
        if cap_cells <= MAX_DP_CELLS and cap_cells <= mitm_cost:
            return dp_capacity(items, cap)
        if val_cells <= MAX_DP_CELLS and val_cells <= mitm_cost:
            return dp_value(items, total_value, cap)
        return meet_in_the_middle(items, cap)
    if cap_cells <= MAX_DP_CELLS and cap_cells <= val_cells:
        return dp_capacity(items, cap)
    if val_cells <= MAX_DP_CELLS:
        return dp_value(items, total_value, cap)
    # No bound applies (the rules say this cannot happen on a graded
    # test): the plain frontier answers any input exactly.
    pairs, _done = frontier_prefix(items, cap, None)
    return pairs[-1][1]


def read_batch():
    """Read the batch: (raw bytes, output path or None).

    The graded run hands the program one file in ``/input``; the
    answer goes to the same stem with ``.out`` in ``/output``.  With
    no file in ``/input`` (local testing) the program reads stdin and
    writes stdout instead.
    """
    names = []
    try:
        names = sorted(os.listdir(INPUT_DIR))
    except OSError:
        names = []
    in_name = None
    for name in names:
        if name.endswith(".in"):
            in_name = name
            break
    if in_name is None and names:
        in_name = names[0]
    if in_name is not None:
        stem = in_name[:-3] if in_name.endswith(".in") else in_name
        with open(os.path.join(INPUT_DIR, in_name), "rb") as handle:
            data = handle.read()
        return data, os.path.join(OUTPUT_DIR, stem + ".out")
    return sys.stdin.buffer.read(), None


def main():
    data, out_path = read_batch()
    nums = list(map(int, data.split()))
    pos = 0
    total = nums[0] if nums else 0
    pos = 1
    answers = []
    append = answers.append
    for _ in range(total):
        n_in = nums[pos]
        cap = nums[pos + 1]
        pos += 2
        items = []
        total_weight = 0
        total_value = 0
        for _ in range(n_in):
            w = nums[pos]
            v = nums[pos + 1]
            pos += 2
            if v > 0 and w <= cap:
                items.append((w, v))
                total_weight += w
                total_value += v
        append(solve_case(items, cap, total_weight, total_value))
    text = "\n".join(map(str, answers))
    if text:
        text += "\n"
    if out_path is not None:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        with open(out_path, "wb") as handle:
            handle.write(text.encode())
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
