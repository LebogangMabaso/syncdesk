#!/bin/bash
# Build the image and check it the way a visitor and GitHub would use it.
set -euo pipefail
cd "$(dirname "$0")/.."

image=syncdesk-check
name=syncdesk-check-$$
port=3999
site=http://127.0.0.1:$port
trap 'docker rm -f $name >/dev/null 2>&1 || true' EXIT

fail() { echo "FAILED: $1" >&2; docker logs --tail 40 $name >&2 || true; exit 1; }

start() {
	docker rm -f $name >/dev/null 2>&1 || true
	docker run -d --name $name -p 127.0.0.1:$port:3000 -e ORIGIN=$site \
		-e DATABASE_URL=sqlite:////tmp/check.db "$@" $image >/dev/null
	for _ in $(seq 60); do
		curl -fs -o /dev/null $site/login && return
		sleep 0.5
	done
	fail "the site did not start"
}

send() { # signature, delivery ID
	curl -s -o /dev/null -w '%{http_code}' $site/webhooks/github --data-binary "$body" \
		-H 'Content-Type: application/json' -H 'X-GitHub-Event: issues' \
		-H "X-GitHub-Delivery: $2" -H "X-Hub-Signature-256: sha256=$1"
}

docker build -q -t $image . >/dev/null
[ "$(docker run --rm $image id -un)" = syncdesk ] || fail "it must not run as root"
docker run --rm $image sh -c '! find /app -name ".env*" -o -name "*.db" | grep -q .' ||
	fail "a secret or database file is in the image"

start -e DEMO_MODE=true
curl -fs $site/login | grep -q 'Open the demo' || fail "the demo does not open"
echo "ok: the demo opens"

secret=made-up-secret
body='{"action":"opened","issue":{"id":1,"number":1,"title":"Made up","html_url":"https://example.com","state":"open","updated_at":"2026-01-01T00:00:00Z"},"repository":{"full_name":"made-up/shop"}}'
signature=$(printf %s "$body" | openssl dgst -sha256 -hmac "$secret" | sed 's/.* //')
start -e GITHUB_WEBHOOK_SECRET=$secret
[ "$(send "$signature" one)" = 202 ] || fail "a signed delivery was refused"
[ "$(send wrong two)" = 401 ] || fail "a wrong signature was accepted"
echo "ok: signed deliveries get through, others are refused"

docker stop -t 10 $name >/dev/null
[ "$(docker inspect -f '{{.State.ExitCode}}' $name)" != 137 ] || fail "it had to be killed"
echo "ok: it stops cleanly"
