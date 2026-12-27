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
