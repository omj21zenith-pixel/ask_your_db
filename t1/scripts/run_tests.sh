#!/usr/bin/env bash
# Lint, then test against Postgres 16 and 18 in parallel (hosted Supabase and CI use 17).
# Saves everything to test_results/ticket1_test_results.txt.
#   Usage: PYTHON=~/.venvs/askdb-t1/bin/python bash scripts/run_tests.sh
set -uo pipefail
cd "$(dirname "$0")/.."
python="${PYTHON:-python}"
log=test_results/ticket1_test_results.txt
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p test_results

run() { # name, command...
  local name=$1 code
  shift
  "$@" >"$work/$name" 2>&1
  code=$?
  echo "exit code: $code" >>"$work/$name"
  return "$code"
}

pids=()
run ruff-check "$python" -m ruff check . & pids+=($!)
run ruff-format "$python" -m ruff format --check . & pids+=($!)
for version in 16 18; do
  TEST_PG_VERSION=$version run "pytest-postgres-$version" \
    "$python" -m pytest -v -p no:cacheprovider & pids+=($!)
done
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done

{
  echo "Ticket 1 test results"
  echo "Date: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
  echo "Python: $("$python" --version)"
  for name in ruff-check ruff-format pytest-postgres-16 pytest-postgres-18; do
    printf '\n===== %s =====\n' "$name"
    cat "$work/$name"
  done
  printf '\nOVERALL: %s\n' "$([ $status -eq 0 ] && echo PASSED || echo FAILED)"
} >"$log"
tail -n 1 "$log"
exit $status
