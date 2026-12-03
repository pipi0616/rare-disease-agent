"""S4 of docs/supplement_plan.md, checked again after review (section 6.5 there).

The planned check (scripts/identifier_check.py) searched the written name among one name per
disease, the knowledge base's, and kept the top five matches at WRatio >= 90. A correct
identifier written with a synonym then missed its own disease, and an unrelated short name
could match by WRatio's partial scoring ("N syndrome" scores 90 against any name ending in
"...n syndrome"): such answers were counted as naming another disease.

This check compares the written name with every name of the written identifier and of the
diseases above and below it in Mondo (the knowledge base's name for each identifier of the
same Mondo class, Mondo's label and exact synonyms; an obsolete class stands for the one
that replaced it), and with every name of every other disease in the knowledge base, scored
by WRatio as planned. A different disease counts only when the written name also matches its
name as a whole (token_sort_ratio >= 90), so a short name found inside a longer one does not:

  absent     the identifier is not in the knowledge base (as in the planned check; includes
             a written placeholder such as OMIM:000000)
  agrees     a name of the written identifier (or a disease above or below it) scores >= 90
             and no unrelated disease scores higher
  other      an unrelated disease scores >= 90, matches as a whole, and scores higher
  unclear    neither

No model calls, nothing written to MLflow. Reads docs/identifier_check.tsv.gz (the planned
check, whose "absent" rows are kept), writes docs/identifier_recheck.tsv.gz and prints the
shares at first place and over all answers, next to the planned check's. Then applies the
verdicts of docs/identifier_reading.tsv, where each first answer this rule leaves as "other" or
"unclear", or counts as "agrees" against the planned check, was read against the knowledge
base's name for its identifier ("same" or "another" disease), and prints the first answers
after reading.
Run: .venv/bin/python scripts/identifier_recheck.py"""

import csv
import gzip
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from rapidfuzz import fuzz, process, utils

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raredx.evals.scoring import normalize_disease  # noqa: E402
from raredx.knowledge.diseases import Identity  # noqa: E402

HPOA = ROOT / "data/raw/hpo/v2026-09-01/phenotype.hpoa"
SSSOM = ROOT / "data/raw/mondo/v2026-09-01/mondo.sssom.tsv"
OBO = ROOT / "data/raw/mondo-ontology/v2026-09-01/mondo.obo"
PLANNED = ROOT / "docs/identifier_check.tsv.gz"
OUT = ROOT / "docs/identifier_recheck.tsv.gz"
READING = ROOT / "docs/identifier_reading.tsv"
MATCH = 90
CLASSES = ("agrees", "other", "unclear", "absent")
SYNONYM = re.compile(r'^synonym: "(.*)" EXACT')


def knowledge_names() -> dict[str, str]:
    """The knowledge base's name of each OMIM and ORPHA disease (phenotype.hpoa)."""
    names: dict[str, str] = {}
    with HPOA.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader((x for x in f if not x.startswith("#")), delimiter="\t"):
            d = row["database_id"]
            if d.partition(":")[0] in ("OMIM", "ORPHA"):
                names.setdefault(d, row["disease_name"])
    return names


def mondo() -> tuple[dict[str, list[str]], dict[str, set[str]], dict[str, str]]:
    """Mondo's label and exact synonyms of each live class, each live class's parents, and
    the class that replaced each obsolete one."""
    names: dict[str, list[str]] = defaultdict(list)
    parents: dict[str, set[str]] = defaultdict(set)
    replaced: dict[str, str] = {}
    term, own, obsolete = None, [], False

    def close() -> None:
        if term and not obsolete:
            names[term].extend(own)

    with OBO.open(encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("["):
                close()
                term, own, obsolete = None, [], False
            elif line.startswith("id: MONDO:"):
                term = line[4:]
            elif term is None:
                continue
            elif line.startswith("name: "):
                own.append(line[6:])
            elif m := SYNONYM.match(line):
                own.append(m.group(1))
            elif line.startswith("is_a: MONDO:"):
                parents[term].add(line[6:].split()[0])
            elif line == "is_obsolete: true":
                obsolete = True
                parents.pop(term, None)
            elif line.startswith("replaced_by: MONDO:"):
                replaced[term] = line[13:].split()[0]
        close()
    return names, parents, replaced


def main() -> None:
    here = knowledge_names()
    ident = Identity(SSSOM)
    labels, parents, replaced = mondo()

    def key(disease: str) -> str:  # one key per disease: its live Mondo class, else itself
        k = ident.mondo(disease) or disease
        return replaced.get(k, k)

    names_of: dict[str, set[str]] = defaultdict(set)
    for d, name in here.items():
        names_of[key(d)].add(name)
    for k in list(names_of):
        names_of[k].update(labels.get(k, ()))
    children: dict[str, set[str]] = defaultdict(set)
    for c, ps in parents.items():
        for p in ps:
            children[p].add(c)

    def reach(k: str, step: dict[str, set[str]]) -> set[str]:
        seen, todo = set(), [k]
        while todo:
            for n in step.get(todo.pop(), ()):
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
        return seen

    related_cache: dict[str, set[str]] = {}

    def related(k: str) -> set[str]:  # the disease, and those above and below it, here
        if k not in related_cache:
            up_down = reach(k, parents) | reach(k, children)
            related_cache[k] = {k} | {r for r in up_down if r in names_of}
        return related_cache[k]

    choices = [(k, n) for k, ns in names_of.items() for n in sorted(ns)]
    texts = [utils.default_process(n) for _, n in choices]
    print(f"{len(names_of)} diseases, {len(choices)} names", flush=True)

    scored: dict[str, list[tuple[str, float]]] = {}

    def best_by_disease(name: str) -> list[tuple[str, float]]:
        """Diseases whose name matches the written one as a whole, best WRatio first."""
        if name not in scored:
            p = utils.default_process(name)
            hits = process.extract(
                p, texts, scorer=fuzz.WRatio, processor=None, score_cutoff=MATCH, limit=None
            )
            best: dict[str, float] = {}
            for _, s, i in hits:
                if fuzz.token_sort_ratio(p, texts[i], processor=None) >= MATCH:
                    k = choices[i][0]
                    best[k] = max(best.get(k, 0.0), s)
            scored[name] = sorted(best.items(), key=lambda x: -x[1])
        return scored[name]

    def own_score(name: str, k: str) -> float:
        p = utils.default_process(name)
        return max(
            (
                fuzz.WRatio(p, utils.default_process(n), processor=None)
                for r in related(k)
                for n in names_of.get(r, ())
            ),
            default=0.0,
        )

    with gzip.open(PLANNED, "rt", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    out = []
    for r in rows:
        planned = r["class"]
        own = other = 0.0
        other_key = ""
        if planned == "absent":
            cls = "absent"
        else:
            written = normalize_disease(r["disease_id"])
            k = key(written) if written else ""
            own = own_score(r["disease_name"], k)
            family = related(k) if k else set()
            rivals = [(o, s) for o, s in best_by_disease(r["disease_name"]) if o not in family]
            if rivals:
                other_key, other = rivals[0]
            if own >= MATCH and own >= other:
                cls = "agrees"
            elif other >= MATCH and other > own:
                cls = "other"
            else:
                cls = "unclear"
        out.append(
            {
                **r,
                "class": cls,
                "class_planned": planned,
                "own_score": round(own),
                "other_score": round(other),
                "other_disease": other_key,
                "other_name": sorted(names_of.get(other_key, {""}))[0] if other_key else "",
            }
        )

    with gzip.open(OUT, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]), delimiter="\t")
        w.writeheader()
        w.writerows(out)

    systems = list(dict.fromkeys((r["split"], r["system"]) for r in out))
    for label, keep in (("first", lambda r: r["place"] == "1"), ("all", lambda r: True)):
        for split, system in systems:
            mine = [r for r in out if (r["split"], r["system"]) == (split, system) and keep(r)]
            n, p = Counter(r["class"] for r in mine), Counter(r["class_planned"] for r in mine)
            shares = "  ".join(f"{c} {n[c]} ({100 * n[c] / len(mine):.1f}%)" for c in CLASSES)
            wrong, wrong_p = n["other"] + n["absent"], p["other"] + p["absent"]
            print(
                f"{split:<17} {system:<11} {label:<5} n={len(mine):<5} {shares}  "
                f"other+absent {wrong} ({100 * wrong / len(mine):.1f}%; "
                f"planned {wrong_p}, {100 * wrong_p / len(mine):.1f}%)",
                flush=True,
            )
    print("ok", OUT)

    # First answers read one by one: every one this rule left as "other" or "unclear", and
    # every one it counts as "agrees" where the planned check did not (docs/identifier_reading.tsv).
    if not READING.exists():
        return
    with READING.open(newline="", encoding="utf-8") as f:
        verdict = {
            (x["disease_id"], x["disease_name"]): x["reading"]
            for x in csv.DictReader(f, delimiter="\t")
        }
    print("first answers, after reading:")
    for split, system in systems:
        mine = [
            r for r in out if (r["split"], r["system"]) == (split, system) and r["place"] == "1"
        ]
        n = Counter()
        for r in mine:
            v = verdict.get((r["disease_id"], r["disease_name"]))
            n[
                "absent"
                if r["class"] == "absent"
                else {"same": "agrees", "another": "other"}.get(v or "", r["class"])
            ] += 1
        wrong = n["other"] + n["absent"]
        print(
            f"{split:<17} {system:<11} n={len(mine):<5} "
            + "  ".join(f"{c} {n[c]}" for c in CLASSES)
            + f"  other+absent {wrong} ({100 * wrong / len(mine):.1f}%)",
            flush=True,
        )


if __name__ == "__main__":
    main()
