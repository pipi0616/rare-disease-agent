"""Judge recorded answers by name with another provider's model (docs/supplement_plan.md,
S1): DeepRare's prompt word for word (raredx.evals.lenient), temperature 0, reasoning
off — the lowest setting both judges offer. src/ is left as it was for the tests; only
the call's reasoning option differs from `raredx eval lenient --judge`, whose "minimal"
effort made Claude Haiku 5.5 think for about 190 tokens per call.

    scripts/judge_others.py --split SPLIT --judge PROVIDER/MODEL --out FILE --budget USD \\
        NAME=RUN_ID[+FILL_ID] ...

The store is RAREDX_MLFLOW_TRACKING_URI (MLFLOW_TRACKING_URI must name the same one).
Judged answers are saved as they come and read back, as in `raredx eval lenient`."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raredx import cli, llm  # noqa: E402
from raredx.config import settings  # noqa: E402
from raredx.evals import lenient, splits  # noqa: E402
from raredx.evals.harness import candidates_of  # noqa: E402


class NoReasoningJudge(lenient.Judge):
    def rank(self, names: list[str], confirmed: str) -> int | None:
        if not names:
            return None
        if self.budget is not None:
            self.budget.check()
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": lenient.SYSTEM},
                {"role": "user", "content": lenient.question(names, confirmed)},
            ],
            temperature=0.0,
            extra_body={"reasoning": {"enabled": False}, "usage": {"include": True}},
        )
        if self.budget is not None:
            self.budget.charge(response)
        return lenient.parse(response.choices[0].message.content or "")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--split", required=True)
    p.add_argument("--judge", required=True, help="OpenRouter model id, provider/model")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--budget", required=True, type=float)
    p.add_argument("runs", nargs="+", help="NAME=RUN_ID or NAME=RUN_ID+FILL_ID")
    a = p.parse_args()

    data_dir, evals_dir = settings.data_dir, settings.evals_dir
    _, pool = cli._processed(data_dir, evals_dir, splits.dataset_of(a.split, cli.DATASET))
    by_id = {c.id: c for c in pool}
    cases = [by_id[i] for i, _ in splits.read(cli._manifest(evals_dir, a.split))]
    harness = cli._harness()
    names: dict[str, dict[str, list[str]]] = {c.id: {} for c in cases}
    for item in a.runs:
        system, _, chain = item.partition("=")
        for run_id in chain.split("+"):
            for trace in harness.answers(run_id):
                case_id = trace.data.spans[0].inputs["question"]["case_id"]
                if case_id in names:
                    found = candidates_of(trace.data.spans[0].outputs)
                    names[case_id][system] = [c.disease_name for c in found]
        missing = [c.id for c in cases if system not in names[c.id]]
        if missing:
            sys.exit(f"{system}: no recorded answer to {len(missing)} of the cases")
    budget = llm.Budget(a.budget)
    judge = NoReasoningJudge(llm.openrouter_client(settings), a.judge, budget, "openrouter")
    rows = lenient.judge_all(judge, names, {c.id: c.disease_label for c in cases}, a.out)
    for item in a.runs:
        system = item.partition("=")[0]
        ranks = [row[system] for row in rows]
        top = {k: sum(isinstance(r, int) and r <= k for r in ranks) for k in (1, 5)}
        print(f"{system:<16} top-1 {top[1] / len(rows):6.1%}   top-5 {top[5] / len(rows):6.1%}")
    print(f"ok  {a.out}  ({len(rows)} cases; about ${budget.spent:.4f} spent on the judge)")


if __name__ == "__main__":
    main()
