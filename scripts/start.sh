#!/bin/bash
# Start the API and the dashboard together. If either stops, stop both, so the host
# notices and restarts the container.
set -euo pipefail

export DATABASE_URL="${DATABASE_URL:?Set DATABASE_URL}"
# The dashboard's public address. Render provides RENDER_EXTERNAL_URL.
export ORIGIN="${ORIGIN:-${RENDER_EXTERNAL_URL:?Set ORIGIN to the public address}}"
export API_URL=http://127.0.0.1:8000
export BODY_SIZE_LIMIT=1M # the same limit as the webhook

cd /app/backend
alembic upgrade head

stop() { kill $(jobs -p) 2>/dev/null || true; }
trap stop TERM INT

uvicorn syncdesk.main:app --host 127.0.0.1 --port 8000 &
api=$!
# Open the dashboard only once the API answers.
until python -c "import urllib.request as u; u.urlopen('$API_URL/health', timeout=2)" 2>/dev/null; do
	kill -0 "$api" 2>/dev/null || { echo "The API did not start" >&2; exit 1; }
	sleep 0.5
done

node /app/frontend/build &
code=0
wait -n || code=$?
stop
wait || true
exit "$code"
