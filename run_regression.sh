#!/usr/bin/env bash
# Full web regression (mobile excluded): read-only tests in parallel, then mutating tests one at a time.
#   ./run_regression.sh            both phases
#   ./run_regression.sh readonly   parallel phase only (no DB needed)
#   ./run_regression.sh mutating   serial phase only (needs the DB tunnel)
# Environment: WORKERS (default 4), HEADLESS (default true).
# Tests in realbricks/test/investigations and /scratch are skipped; add INCLUDE_INVESTIGATIONS=1 to run them too.
set -u
cd "$(dirname "$0")"
export HEADLESS="${HEADLESS:-true}"
WORKERS="${WORKERS:-4}"
PHASE="${1:-all}"
mkdir -p reports screenshots
status=0
# Pre-flight: stop early if staging cannot answer a login call, instead of timing out test by test.
API_BASE_URL="${API_BASE_URL:-https://staging-backend.realbricks.com}"
code=$(curl -s -o /dev/null -m 15 -w "%{http_code}" -X POST "$API_BASE_URL/api/v1/login?loginType=Web" \
  -H "Content-Type: application/json" -d '{"email":"preflight@example.com","password":"x"}' || true)
if [ "$code" = "000" ] || [ -z "$code" ] || [ "$code" -ge 500 ] 2>/dev/null; then
  echo "Pre-flight failed: staging login API did not answer (HTTP '$code'). Check your network and staging, then rerun."; exit 2
fi
echo "Pre-flight OK: staging login API answered HTTP $code"
run() {  # name, extra pytest args...
  local name="$1"; shift
  python -m pytest realbricks/test --ignore=realbricks/mobile -o log_cli=false -q -p no:cacheprovider --tb=short -rfEs \
    --junitxml="reports/junit-$name.xml" --html="reports/report-$name.html" --self-contained-html "$@" || status=$?
}
if [ "$PHASE" = "all" ] || [ "$PHASE" = "readonly" ]; then
  run readonly -n "$WORKERS" --dist loadgroup -m "not mutating"
fi
if [ "$PHASE" = "all" ] || [ "$PHASE" = "mutating" ]; then
  run mutating -m "mutating"
fi
echo "Reports: reports/report-*.html  reports/junit-*.xml"
exit $status
