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

## Connect Trello

1. Make a test board with two lists, **To do** and **Done**.
2. At <https://trello.com/apps/admin>, create an app and generate an API key, then a
   token. Put them in `.env` as `TRELLO_API_KEY` and `TRELLO_TOKEN`.
3. Run `uv run python -m syncdesk.trello_ids` in `backend`, and copy the board and list
   IDs into `.env`.
4. Restart the API. Until all five values are set, events are saved but not synced.

The token can change everything the Trello account can, so use a personal account and
never commit it.

## How duplicates and failures are handled

- **Saved first, synced later.** The `webhook_events` table is the queue, so a restart
  loses nothing. If SyncDesk stops halfway, the event is picked up again after 2 minutes.
- **One card per issue.** Trello has no documented way to say "create this only once".
  SyncDesk notes that it is about to create a card, and gives each card an ID on its last
  line. If the answer never arrives, it looks for that card and does not create another.
- **Late events.** Each event carries the issue's `updated_at`. Anything older than what
  is already on the card is skipped.
- **Temporary failures** are retried after about 30 seconds, 2, 10 and 30 minutes. After
  5 attempts the event is marked "Needs attention".
- **Permanent failures**, such as a wrong API key, need attention straight away.

Known limits:

- If Trello fails while creating a card and the card cannot be found, a person has to
  check the board and then confirm on the event's page. This also happens when Trello
  answers with a server error, because the card may exist anyway.
- Issue times are exact to the second. If an issue is edited and closed in the same
  second, closing wins.
- Edits made to a card's title, description or list in Trello are overwritten by the next
  change to the issue.

## The dashboard

- **Events** shows how many need attention, are retrying or are synced. Click a count to
  see only those, or search by title, repository or issue number.
- **An event's page** shows every attempt, what went wrong in plain language, what to do,
  and a Retry button.

### Sign in

Choose a password. It asks you to type it, and saves only a hash of it in `.env`:

```sh
cd backend
uv run python -m syncdesk.set_password
```

Restart the API afterwards. A sign-in lasts 12 hours. After 10 wrong passwords in a
minute, sign-in is refused until a minute has passed. That applies to everyone, so
someone guessing can also keep you out for a while.

### Demo mode

Demo mode has made-up events, a pretend Trello and no password. It refuses webhooks and
never uses your Trello keys. It needs its own database, and refuses to start on one that
holds real events.

```sh
cd backend
export DEMO_MODE=true DATABASE_URL=sqlite:///./demo.db
uv run alembic upgrade head
uv run uvicorn syncdesk.main:app
```

## Run the tests

```sh
cd backend && uv run pytest

cd frontend
npx playwright install chromium   # first time only
npm run test:unit -- --run
npm run test:e2e
```

Backend tests use a temporary SQLite database. Set `TEST_DATABASE_URL` to run
them on PostgreSQL. Use an empty database, because the tests drop its tables.
CI runs both.

The browser tests start the real API with made-up data, on desktop and phone sizes. They
include automatic accessibility checks, which find many problems but not all of them.
