#!/usr/bin/env bash
# The agent runs of docs/supplement_plan.md (S2, S3), one after another, in a store of
# their own, under the memory guard — the same way as scripts/run_exam.sh.
#
#   scripts/run_supplement.sh LOG_DIR
#
# A run that already has a line in the table is skipped: the script can be started again
# after an interruption without asking any system twice.
set -uo pipefail

logs="$1"
export RAREDX_MLFLOW_TRACKING_URI="sqlite:///data/mlflow-supplement-2026-12.db"
export MLFLOW_GENAI_EVAL_MAX_WORKERS=4
mkdir -p "$logs"
lock="$logs/.lock"
if [ -f "$lock" ] && kill -0 "$(cat "$lock")" 2>/dev/null; then
  echo "another run_supplement.sh (pid $(cat "$lock")) is using $logs" >&2; exit 3
fi
echo $$ > "$lock"; trap 'rm -f "$lock"' EXIT
table="$logs/runs.tsv"
[ -f "$table" ] || printf 'split\tname\trun_id\n' > "$table"

. "$(dirname "$0")/memory_guard.sh"

balance_cny() {  # the DeepSeek account's balance, in yuan
  set -a; . ./.env; set +a
  curl -s -m 20 https://api.deepseek.com/user/balance -H "Authorization: Bearer $DEEPSEEK_API_KEY" \
    | python3 -c "import sys, json; d = json.load(sys.stdin); print(next(b['total_balance'] for b in d['balance_infos'] if b['currency'] == 'CNY'))"
}

run() {  # run NAME SPLIT NEEDED_CNY ARGS...
  local name="$1" split="$2" needed="$3"; shift 3
  if grep -q "^${split}	${name}	" "$table"; then
    echo "skip  $split  $name  (already run)"; return 0
  fi
  local balance
  balance=$(balance_cny)
  if ! python3 -c "import sys; sys.exit(0 if float('$balance') >= $needed else 1)"; then
    echo "not started  $split  $name: balance ¥$balance < ¥$needed needed (supplement_plan.md, 4)"
    return 0
  fi
  local log="$logs/${split}__${name}.log"
  wait_for_memory || exit 4
  echo "start $split  $name  $(date '+%H:%M:%S')  (balance ¥$balance)"
  uv run --offline --no-sync raredx eval run --split "$split" --final "$@" > "$log" 2>&1 &
  local pid=$!
  watch_memory "$pid" &
  local watcher=$!
  wait "$pid"
  local status=$?
  kill "$watcher" 2>/dev/null; wait "$watcher" 2>/dev/null
  local run_id
  run_id=$(grep -a -o 'MLflow: experiment [^ ]*, run [0-9a-f]\{32\}' "$log" | tail -1 | grep -a -o '[0-9a-f]\{32\}$')
  if [ -n "$run_id" ]; then printf '%s\t%s\t%s\n' "$split" "$name" "$run_id" >> "$table"; fi
  tr '\r' '\n' < "$log" | grep -a -v 'Evaluating\|Warning\|query_points' | tail -6
  echo "done  $split  $name  exit $status  (balance ¥$(balance_cny))"
}

run agent-v2 mygene2 6 --system agent-v2
run agent-v1.1-repeat mygene2 5 --system hypothesis-agent
