# SyncDesk

A small operations tool that turns GitHub issues into Trello cards and shows
what synced, what is retrying and what needs attention.

Work in progress. This is a personal portfolio project.

## Run it locally

You need Python 3.14 with [uv](https://docs.astral.sh/uv/), and Node 24.

```sh
cp .env.example .env

# Terminal 1: API on http://127.0.0.1:8000
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn syncdesk.main:app --reload

# Terminal 2: dashboard on http://localhost:5173
cd frontend
npm install
npm run dev
```

## Receive GitHub webhooks

1. Make a random secret with `openssl rand -hex 32`. Put it in `.env` as
   `GITHUB_WEBHOOK_SECRET` and restart the API.
2. In the GitHub repo, open **Settings > Webhooks > Add webhook** and enter:
   - **Payload URL:** the API's public address, ending in `/webhooks/github`
   - **Content type:** `application/json`
   - **Secret:** the same secret
   - **Events:** only **Issues**

GitHub cannot reach `127.0.0.1`, so testing with real events needs a tunnel or a
hosted API. Without a secret, the endpoint refuses every request.

| Answer | Meaning |
| --- | --- |
| `202` | `queued`, `duplicate` (already stored) or `ignored` (not needed) |
| `401` | The signature is missing or wrong |
| `413` / `422` | The payload is over 1 MB, or not in the expected shape |
| `503` | `GITHUB_WEBHOOK_SECRET` is not set |

Known limit: GitHub signs the body but not the delivery ID, so someone who captured
a real request could send it again under a new ID. Always serve the API over HTTPS.

## Run the tests

```sh
cd backend && uv run pytest

cd frontend
npx playwright install chromium   # first time only
npm run test:unit -- --run
npx playwright test
```

Backend tests use a temporary SQLite database. Set `TEST_DATABASE_URL` to run
them on PostgreSQL. Use an empty database, because the tests drop its tables.
CI runs both.
