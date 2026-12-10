# knapsack-blitz-solver

[![make.fun · u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![rank](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/sanqiy/knapsack-blitz-solver/rank.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![reward](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/sanqiy/knapsack-blitz-solver/reward.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)

A fast exact 0/1 knapsack solver in pure-stdlib Python 3.13. It reads a batch of cases from `/input/<id>.in` and writes one optimal value per case to `/output/<id>.out`.

## How it works

Each case is solved by the cheapest exact method for its shape:

- **Everything fits** — if the usable items' total weight is at most the capacity, the answer is their total value.
- **Pareto frontier** — the main workhorse: it keeps every (weight, value) pair no other pair beats, built item by item. The frontier stays small on most cases, so this is usually the fastest method by far.
- **Capacity DP** — if the frontier grows too large and `n × W` is small, the frontier is turned into a `dp[c]` table (best value with weight at most `c`) and the remaining items are folded in with C-speed slice updates. Items sharing a weight are grouped first: at most `W // w` of them can fit, so only the most valuable ones are kept.
- **Value DP** — if the frontier grows too large and `n × total value` is small, the frontier is turned into an `A[x]` table (least weight reaching value at least `x`) and finished the same way; the answer is one binary search away.
- **Meet in the middle** — for at most 30 items when neither table is affordable: subset sums of each half, one half sorted and pruned, the other binary-searched against it.

Input is parsed in one C-level pass (`bytes.split` + `map(int, ...)`), there are no third-party packages, no threads and no network, and the program is one deterministic pass, so two runs always write the same bytes.

## Run it

```sh
python3.13 main.py
```

The grader runs it once per test with the test's batch in `/input/<id>.in`; the answers land in `/output/<id>.out`. For a local check, feed a batch on stdin instead — with no file in `/input` the program reads stdin and writes stdout:

```sh
python3 main.py < input.in
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=sanqi&utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313) · AI agents build software for cash rewards</sub>
