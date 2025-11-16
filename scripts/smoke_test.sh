#!/usr/bin/env bash
# scripts/smoke_test.sh
# End-to-end smoke test for local stack.
# Requirements: curl, jq
# Usage:
#   chmod +x scripts/smoke_test.sh
#   ./scripts/smoke_test.sh

set -euo pipefail

# Config (adjust if you changed ports)
API_URL=${API_URL:-http://localhost:8000}
WORKFLOW_FILE=${WORKFLOW_FILE:-examples/sample_workflow.json}

echo "Running smoke test against ${API_URL} using workflow ${WORKFLOW_FILE}"

# 1) Create demo JWT (optional: can use login). Try the script we added:
if command -v python >/dev/null 2>&1; then
  echo "Generating demo JWT via script..."
  TOKEN=$(python scripts/generate_demo_jwt.py)
else
  echo "Python not available to generate demo token; aborting."
  exit 1
fi

echo "Using token (truncated): ${TOKEN:0:20}..."

# 2) Submit workflow (Idempotency-Key header used to avoid duplicates)
IDEMP_KEY="smoke-$(date +%s)"
SUBMIT_RESP=$(curl -s -w "\n%{http_code}" -X POST "${API_URL}/workflows" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: ${IDEMP_KEY}" \
  --data-binary @"${WORKFLOW_FILE}")

# Split body and status
HTTP_BODY=$(echo "${SUBMIT_RESP}" | sed '$d')
HTTP_CODE=$(echo "${SUBMIT_RESP}" | tail -n1)

echo "Submit HTTP ${HTTP_CODE}"
echo "Response body: ${HTTP_BODY}"

if [ "${HTTP_CODE}" != "202" ]; then
  echo "Failed to enqueue workflow; aborting smoke test."
  exit 2
fi

JOB_ID=$(echo "${HTTP_BODY}" | jq -r '.job_id')
echo "Enqueued job_id=${JOB_ID}"

# 3) Poll job status until completed or timeout
TIMEOUT=${SMOKE_TIMEOUT:-60}   # seconds
INTERVAL=2
ELAPSED=0

echo "Polling for job completion (timeout ${TIMEOUT}s)..."

while [ "${ELAPSED}" -lt "${TIMEOUT}" ]; do
  STATUS_RESP=$(curl -s -X GET "${API_URL}/jobs/${JOB_ID}/status" -H "Authorization: Bearer ${TOKEN}")
  JOB_STATUS=$(echo "${STATUS_RESP}" | jq -r '.status // empty')
  echo "Status: ${JOB_STATUS}"
  if [ "${JOB_STATUS}" = "completed" ]; then
    echo "Job completed. Fetching result..."
    RESULT=$(curl -s -X GET "${API_URL}/jobs/${JOB_ID}/result" -H "Authorization: Bearer ${TOKEN}")
    echo "Result: ${RESULT}"
    echo "Smoke test succeeded."
    exit 0
  fi
  sleep ${INTERVAL}
  ELAPSED=$((ELAPSED + INTERVAL))
done

echo "Smoke test timed out after ${TIMEOUT}s. Last status: ${JOB_STATUS}"
exit 3
