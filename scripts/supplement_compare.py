"""S2 and S3 of docs/supplement_plan.md, from recorded answers, no model calls.

S2: v2 on MyGene2 against the runs recorded in the tests (the model asked directly, v1.1,
GPT-6.1), at first place and in the top ten, from the two hits tables.
S3: v1.1's repeat run against its run of 21 November: the 2x2 tables of first place and
of the top ten, the share of cases whose first answer names the same disease, and the
share whose top ten holds the same diseases.

    scripts/supplement_compare.py NEW_HITS_TSV REPEAT_RUN
"""

import csv
import os
import sys
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def sign_p(a: int, b: int) -> float:
    n = a + b
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(min(a, b) + 1)) / 2**n)


def read(path: Path) -> dict[str, dict[str, str]]:
    with path.open() as f:
        return {r["case_id"]: r for r in csv.DictReader(f, delimiter="\t")}


def main() -> None:
    new_hits, repeat_run = Path(sys.argv[1]), sys.argv[2]
    old = read(ROOT / "docs" / "exam_mygene2_hits.tsv")
    new = read(new_hits)
    cases = sorted(old)
    assert set(new) == set(old), "the two tables hold different cases"
    n = len(cases)

    def col(table, name, k):
        return [table[c][f"{name}@{k}"] == "1" for c in cases]

    print(f"MyGene2, {n} cases")
    for k in (1, 10):
        v2 = col(new, "agent-v2", k)
        rate = 100 * sum(v2) / n
        parts = []
        for other in ("llm-direct", "agent-v1.1", "gpt-6.1"):
            o = col(old, other, k)
            a = sum(x and not y for x, y in zip(v2, o, strict=True))
            b = sum(y and not x for x, y in zip(v2, o, strict=True))
            parts.append(f"vs {other} ({100 * sum(o) / n:.1f}%) {a} : {b} (p = {sign_p(a, b):.3g})")
        print(f"  v2 top-{k} {rate:.1f}%  " + "; ".join(parts))

    for k in (1, 10):
        first = col(old, "agent-v1.1", k)
        again = col(new, "agent-v1.1-repeat", k)
        both = sum(x and y for x, y in zip(first, again, strict=True))
        only1 = sum(x and not y for x, y in zip(first, again, strict=True))
        only2 = sum(y and not x for x, y in zip(first, again, strict=True))
        neither = n - both - only1 - only2
        print(
            f"  v1.1 repeat, top-{k}: 21 Nov {100 * sum(first) / n:.1f}%, repeat "
            f"{100 * sum(again) / n:.1f}%; both {both}, only 21 Nov {only1}, "
            f"only repeat {only2}, neither {neither}; "
            f"agree {100 * (both + neither) / n:.1f}% (p = {sign_p(only1, only2):.3g})"
        )

    # same disease at first place / same diseases in the top ten
    from raredx import cli
    from raredx.config import settings
    from raredx.evals.harness import Harness, candidates_of

    knowledge = cli._knowledge(settings.evals_dir, settings.data_dir, orphanet=False)

    def answers(uri: str, run_id: str) -> dict[str, list[str]]:
        os.environ["MLFLOW_TRACKING_URI"] = uri
        import mlflow

        mlflow.set_tracking_uri(uri)
        h = Harness(uri, settings.mlflow_artifact_root)
        out = {}
        for t in h.answers(run_id):
            ids = [
                knowledge.canonical(c.disease_id) or c.disease_id
                for c in candidates_of(t.data.spans[0].outputs)
                if c.disease_id
            ]
            out[t.data.spans[0].inputs["question"]["case_id"]] = ids
        return out

    a = answers("sqlite:///data/mlflow-exam-2026-11.db", "50d84411ca5f4f33b834da213e25d0de")
    b = answers("sqlite:///data/mlflow-supplement-2026-12.db", repeat_run)
    same1 = sum(bool(a[c]) and bool(b.get(c)) and a[c][0] == b[c][0] for c in cases)
    same10 = sum(set(a[c][:10]) == set(b.get(c, [])[:10]) for c in cases)
    overlap = sum(len(set(a[c][:10]) & set(b.get(c, [])[:10])) for c in cases) / n
    print(
        f"  v1.1 repeat: same disease first {same1} of {n} ({100 * same1 / n:.1f}%); "
        f"same ten diseases {same10} ({100 * same10 / n:.1f}%); "
        f"mean overlap of the top ten {overlap:.1f}"
    )


if __name__ == "__main__":
    main()
