"""S4 of docs/supplement_plan.md, no model calls: does the identifier a system wrote name
the disease it wrote? Each answer of the model asked directly (three tests), of GPT-6.1
asked directly (MyGene2) and of each test's agent is put in one of four classes, against
the merged knowledge (OMIM and Orphanet), unmasked:

  absent     the identifier is not in the knowledge (or none was written)
  agrees     the written name finds this disease (find_disease, WRatio >= 90, top 5)
  other      the written name finds only other diseases at WRatio >= 90
  unclear    the written name finds nothing at WRatio >= 90

Writes docs/identifier_check.tsv (one row per answer; kept in git gzipped, .tsv.gz)
and prints the shares, at first place and over all answers."""

import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raredx import cli  # noqa: E402
from raredx.config import settings  # noqa: E402
from raredx.evals import splits  # noqa: E402
from raredx.evals.harness import candidates_of  # noqa: E402
from raredx.evals.scoring import normalize_disease  # noqa: E402
from raredx.tools.find_disease import NAME_MATCH, FindDisease  # noqa: E402

RUNS = [
    ("mygene2", "llm-direct", "9dbbb071be304c5ea31ef8788958e44b"),
    ("mygene2", "gpt-6.1", "bff028bee47b48e7b5af933cd4ba9b0c+bf613567ded34ad5b814b36cfc360eb1"),
    ("mygene2", "agent-v1.1", "50d84411ca5f4f33b834da213e25d0de"),
    ("cada-test", "llm-direct", "ee81cf3c457047fd97d2f62b9dfd9b69"),
    ("cada-test", "agent-v1.1", "9ec071cb0c1b482bb4a938e09f36ce13"),
    ("casereports-exam", "llm-direct", "b80d3dfc7618464689ded610b77142c6"),
    ("casereports-exam", "agent-v2", "43bc42f774b34e809ac7127b1843b63b"),
]
CLASSES = ("agrees", "other", "unclear", "absent")


def classify(written_id: str | None, name: str, find: FindDisease) -> str:
    hpo = find.hpo
    written = normalize_disease(written_id) if written_id else None
    here = hpo.canonical(written) if written else None
    if here is None:
        return "absent"
    name = name.strip()
    close = [
        m
        for m in (find(name, limit=5).matches if len(name) >= 3 else [])
        if m.similarity >= NAME_MATCH
    ]
    if not close:
        return "unclear"
    if any(hpo.canonical(m.disease_id) == here for m in close):
        return "agrees"
    return "other"


def main() -> None:
    data_dir, evals_dir = settings.data_dir, settings.evals_dir
    find = FindDisease(cli._knowledge(evals_dir, data_dir, orphanet=True))
    harness = cli._harness()
    rows = []
    for split, system, chain in RUNS:
        cases = {i for i, _ in splits.read(cli._manifest(evals_dir, split))}
        answers = {}
        for run_id in chain.split("+"):  # a fill-in run's answers replace the lost ones
            for t in harness.answers(run_id):
                case_id = t.data.spans[0].inputs["question"]["case_id"]
                if case_id in cases:
                    answers[case_id] = candidates_of(t.data.spans[0].outputs)
        for case_id in sorted(answers):
            for place, c in enumerate(answers[case_id], 1):
                rows.append(
                    {
                        "split": split,
                        "system": system,
                        "case_id": case_id,
                        "place": place,
                        "disease_id": c.disease_id or "",
                        "disease_name": c.disease_name,
                        "class": classify(c.disease_id, c.disease_name, find),
                    }
                )
        for label, keep in (("first", lambda r: r["place"] == 1), ("all", lambda r: True)):
            mine = [r for r in rows if r["split"] == split and r["system"] == system and keep(r)]
            n = Counter(r["class"] for r in mine)
            shares = "  ".join(f"{k} {n[k]} ({100 * n[k] / len(mine):.1f}%)" for k in CLASSES)
            print(f"{split:<17} {system:<11} {label:<5} n={len(mine):<5} {shares}", flush=True)
    out = ROOT / "docs" / "identifier_check.tsv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t")
        w.writeheader()
        w.writerows(rows)
    print("ok", out)


if __name__ == "__main__":
    main()
