#!/usr/bin/env bash
# Run the TUI test files N times (default 10) with STRESS_WORKERS workers (default 16) and list every test that
# failed at least once, with its count, or "no failures". Offline: not run in CI (it takes minutes).
#   tests/stress.sh [N]
#   STRESS_WORKERS=4 tests/stress.sh 3   # a shared machine: fewer workers
set -u
N="${1:-10}"
WORKERS="${STRESS_WORKERS:-16}"
cd "$(dirname "$0")/.."
FILES="tests/test_tui.py tests/test_editor.py tests/test_fight.py tests/test_compel.py tests/test_yield.py tests/test_summary.py
tests/test_creatures.py tests/test_scramble.py tests/test_callouts.py tests/test_editor_records.py tests/test_editor_rules.py
tests/test_editor_tilesets.py tests/test_tournament_screens.py tests/test_editor_tournaments.py tests/test_start_menu.py tests/test_ticks.py"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
for i in $(seq 1 "$N"); do
    start=$(date +%s)
    # -rf: one "FAILED <node id> - ..." line per failure (errors too, with -rE).
    uv run pytest -n "$WORKERS" --dist worksteal -q -p no:cacheprovider -rfE $FILES > "$out/run$i.txt" 2>&1
    code=$?
    echo "run $i/$N: exit $code, $(( $(date +%s) - start )) s, $(tail -n 1 "$out/run$i.txt")"
done
fails="$(grep -hE '^(FAILED|ERROR) ' "$out"/run*.txt | awk '{print $2}' | sort | uniq -c | sort -rn)"
if [ -z "$fails" ]; then
    echo "no failures"
else
    echo "failures (count, test):"
    echo "$fails"
    exit 1
fi
