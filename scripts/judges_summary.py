"""S1 of docs/supplement_plan.md: the three judges side by side. For each test and judge,
each system's first-place and top-five rates by name; the agent against each other system
(cases only the agent solved : only the other did, two-sided exact sign test); each other
judge's agreement with deepseek-flash on "named at first place" (share and Cohen's kappa,
over every case and system judged by both); and the majority of the three judges (named at
first place, or in the top five, by at least two). No model calls.

  scripts/judges_summary.py                       the three tests
  scripts/judges_summary.py mygene2-v2+mygene2:agent-v2:llm-direct,gpt-6.1,agent-v1.1
                                                  and v2 on MyGene2 (S2), its judgments
                                                  (docs/judges/mygene2-v2__*.json) joined by
                                                  case to the other systems' on MyGene2"""

import json
import sys
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
J = ROOT / "docs" / "judges"
JUDGES = ("deepseek-flash", "claude-haiku-5.5", "gpt-6-luna")
TESTS = {
    "mygene2": ("agent-v1.1", ["llm-direct", "gpt-6.1", "rank-then-check"]),
    "cada-test": ("agent-v1.1", ["llm-direct", "rank-then-check"]),
    "casereports-exam": ("agent-v2", ["llm-direct", "one-way-merged"]),
}


def load(split: str, judge: str) -> dict[str, dict]:
    path = J / f"{split}__{judge}.json"
    if judge == "deepseek-flash" and not path.exists():
        path = ROOT / "docs" / f"exam_lenient_{split}.json"
    return {r["case_id"]: r for r in json.loads(path.read_text())}


def load_joined(split: str, base: str | None, judge: str) -> dict[str, dict]:
    """One judge's judgments of a test; with a base, joined by case to the base's."""
    rows = load(split, judge)
    if base is None:
        return rows
    joined = load(base, judge)
    if set(joined) != set(rows):
        raise SystemExit(f"{split} and {base} judged by {judge} cover different cases")
    return {c: {**joined[c], **rows[c]} for c in rows}


def sign_p(a: int, b: int) -> float:
    n = a + b
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(a, b) + 1)) / 2**n)


def kappa(x: list[bool], y: list[bool]) -> float:
    n = len(x)
    agree = sum(a == b for a, b in zip(x, y, strict=True)) / n
    px, py = sum(x) / n, sum(y) / n
    chance = px * py + (1 - px) * (1 - py)
    return (agree - chance) / (1 - chance) if chance < 1 else 1.0


def hit(rank, k: int) -> bool:
    return isinstance(rank, int) and rank <= k


def main(extra: list[str]) -> None:
    tests: dict[str, tuple[str | None, str, list[str]]] = {
        split: (None, agent, others) for split, (agent, others) in TESTS.items()
    }
    for item in extra:  # SPLIT[+BASE]:AGENT:OTHER,OTHER — e.g. v2 on MyGene2 (S2)
        name, agent, others = item.split(":")
        split, _, base = name.partition("+")
        tests[split] = (base or None, agent, others.split(","))
    for split, (base, agent, others) in tests.items():
        rows = {j: load_joined(split, base, j) for j in JUDGES}
        cases = sorted(rows["deepseek-flash"])
        systems = [agent, *others]
        for j in JUDGES:  # every judge judged every case of every system
            if sorted(rows[j]) != cases:
                raise SystemExit(f"{split}: {j} judged other cases than deepseek-flash")
            missing = [s for s in systems for c in cases if s not in rows[j][c]]
            if missing:
                raise SystemExit(f"{split}: {j} has no judgment for {sorted(set(missing))}")
        print(f"\n== {split} ({len(cases)} cases)")
        votes = {}
        for j in (*JUDGES, "majority"):
            if j == "majority":

                def r(c, s, k, rows=rows):
                    return sum(hit(rows[x][c].get(s), k) for x in JUDGES) >= 2
            else:

                def r(c, s, k, j=j, rows=rows):
                    return hit(rows[j][c].get(s), k)

            line = []
            for s in systems:
                t1 = sum(r(c, s, 1) for c in cases)
                t5 = sum(r(c, s, 5) for c in cases)
                line.append(f"{s} {100 * t1 / len(cases):.1f}%/{100 * t5 / len(cases):.1f}%")
                votes[(j, s)] = [r(c, s, 1) for c in cases]
            pairs = []
            for o in others:
                if (j, o) not in votes or (j, agent) not in votes:
                    continue
                a = sum(x and not y for x, y in zip(votes[(j, agent)], votes[(j, o)], strict=True))
                b = sum(y and not x for x, y in zip(votes[(j, agent)], votes[(j, o)], strict=True))
                pairs.append(f"vs {o} {a} : {b} (p = {sign_p(a, b):.3g})")
            print(f"  {j:<17} top-1/top-5: " + "; ".join(line))
            print(f"  {'':<17} {agent}: " + "; ".join(pairs))
        for j in JUDGES[1:]:
            x, y = [], []
            for s in systems:
                if (j, s) in votes and ("deepseek-flash", s) in votes:
                    x += votes[(j, s)]
                    y += votes[("deepseek-flash", s)]
            if x:
                share = sum(a == b for a, b in zip(x, y, strict=True)) / len(x)
                print(
                    f"  {j} vs deepseek-flash at first place: agree {100 * share:.1f}% "
                    f"of {len(x)}, kappa {kappa(x, y):.2f}"
                )
        x, y = [], []
        for s in systems:
            if ("claude-haiku-5.5", s) in votes and ("gpt-6-luna", s) in votes:
                x += votes[("claude-haiku-5.5", s)]
                y += votes[("gpt-6-luna", s)]
        if x:
            share = sum(a == b for a, b in zip(x, y, strict=True)) / len(x)
            print(
                f"  claude-haiku-5.5 vs gpt-6-luna at first place: agree {100 * share:.1f}% "
                f"of {len(x)}, kappa {kappa(x, y):.2f}"
            )


if __name__ == "__main__":
    main(sys.argv[1:])
