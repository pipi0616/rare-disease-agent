#!/usr/bin/env bash
# S1 of docs/supplement_plan.md: two other providers' models judge, by name, every answer
# judged before on the three tests, plus GPT-6.1's on MyGene2; then deepseek-flash, the
# original judge, on GPT-6.1's answers, so that all three judges read the same answers.
#
#   scripts/run_judges.sh JUDGE      anthropic/claude-haiku-5.5 or openai/gpt-6-luna
#   scripts/run_judges.sh deepseek   deepseek-flash on GPT-6.1's MyGene2 answers
#   scripts/run_judges.sh v2         all three judges on v2's MyGene2 answers (S2), which are
#                                    in the supplement store; summarised by
#                                    scripts/judges_summary.py mygene2-v2+mygene2:agent-v2:llm-direct,gpt-6.1,agent-v1.1
#
# Each judge's answers are kept as they come and read back: a run started again asks only
# what is new. Two judges may run at once; one judge must not run twice at once.
set -euo pipefail
export RAREDX_MLFLOW_TRACKING_URI="sqlite:///data/mlflow-exam-2026-11.db"
export MLFLOW_TRACKING_URI="$RAREDX_MLFLOW_TRACKING_URI"
py=.venv/bin/python
judge="$1"
if [ "$judge" = v2 ]; then
  export RAREDX_MLFLOW_TRACKING_URI="sqlite:///data/mlflow-supplement-2026-12.db"
  export MLFLOW_TRACKING_URI="$RAREDX_MLFLOW_TRACKING_URI"
  v2=agent-v2=472c8099ebf7410aa7e605609b8773b5
  .venv/bin/raredx eval lenient --split mygene2 --budget-usd 0.02 \
    --out docs/judges/mygene2-v2__deepseek-flash.json --run "$v2"
  for j in anthropic/claude-haiku-5.5 openai/gpt-6-luna; do
    $py scripts/judge_others.py --split mygene2 --judge "$j" --budget 0.02 \
      --out "docs/judges/mygene2-v2__${j#*/}.json" "$v2"
  done
  exit
fi
if [ "$judge" = deepseek ]; then
  out=docs/judges/mygene2__deepseek-flash.json
  [ -f "$out" ] || cp docs/exam_lenient_mygene2.json "$out"
  .venv/bin/raredx eval lenient --split mygene2 --budget-usd 0.02 --out "$out" \
    --run agent-v1.1=50d84411ca5f4f33b834da213e25d0de --run llm-direct=9dbbb071be304c5ea31ef8788958e44b \
    --run rank-then-check=96a434288536412c8148cff657337d5a \
    --run gpt-6.1=bff028bee47b48e7b5af933cd4ba9b0c+bf613567ded34ad5b814b36cfc360eb1
  exit
fi
short=${judge#*/}
$py scripts/judge_others.py --split mygene2 --judge "$judge" --budget 0.05 \
  --out "docs/judges/mygene2__${short}.json" \
  agent-v1.1=50d84411ca5f4f33b834da213e25d0de llm-direct=9dbbb071be304c5ea31ef8788958e44b \
  rank-then-check=96a434288536412c8148cff657337d5a \
  gpt-6.1=bff028bee47b48e7b5af933cd4ba9b0c+bf613567ded34ad5b814b36cfc360eb1
$py scripts/judge_others.py --split casereports-exam --judge "$judge" --budget 0.05 \
  --out "docs/judges/casereports-exam__${short}.json" \
  agent-v2=43bc42f774b34e809ac7127b1843b63b llm-direct=b80d3dfc7618464689ded610b77142c6 \
  one-way-merged=99313bdaac4a487fba3d9686e2a551f1
$py scripts/judge_others.py --split cada-test --judge "$judge" --budget 0.12 \
  --out "docs/judges/cada-test__${short}.json" \
  agent-v1.1=9ec071cb0c1b482bb4a938e09f36ce13 llm-direct=ee81cf3c457047fd97d2f62b9dfd9b69 \
  rank-then-check=08e908ddca284db2a01dee0063f9f580
