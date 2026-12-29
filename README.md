# SyncDesk

A small operations tool that turns GitHub issues into Trello cards and shows
what synced, what is retrying and what needs attention.

This is a personal portfolio project. All data in the demo and screenshots is made up.

![The event list, with counts of what needs attention, is retrying and is synced](docs/images/events-desktop.png)

## The problem

A team tracks bugs in GitHub, but the people who plan the work use Trello. Copying issues
by hand is slow and easy to forget. A simple script fixes that until something goes wrong:
Trello is down for a minute, a message arrives twice, or an answer gets lost. Then cards are
missing or doubled, and nobody notices.

SyncDesk makes the copying reliable. When it cannot finish a job, it says so in plain
language and tells you what to do next.

| What went wrong and what to do | On a phone |
| --- | --- |
| ![An event that needs attention, with an explanation and buttons](docs/images/event-detail.png) | <img src="docs/images/events-phone.png" alt="The event list on a phone" width="260"> |

## How it works

```mermaid
flowchart LR
    GH[GitHub] -- signed webhook --> WEB
    P[Person with a browser] -- sign in, view, retry --> WEB
    subgraph SyncDesk
        WEB[Dashboard server<br>SvelteKit] --> API[API<br>FastAPI]
        API -- save event --> DB[(SQLite or<br>PostgreSQL)]
        W[Background worker] -- take next event --> DB
    end
    W -- create or update card --> T[Trello]
```

1. The API checks GitHub's signature on the exact bytes received, saves the event and
   answers straight away.
2. A background worker takes saved events from the database and updates Trello.
3. The dashboard reads the same database through the API. The browser only ever talks to
   the dashboard server, and keeps its session in a cookie that page scripts cannot read.

**Built with:** SvelteKit, TypeScript, Tailwind, Python, FastAPI, SQLAlchemy, Alembic,
pytest, Vitest, Playwright and GitHub Actions.

## One design decision: stop and ask, rather than risk a second card

Sometimes Trello's answer never arrives, so SyncDesk cannot tell whether the card was made.
Simply trying again is easy, but can leave two cards for one issue. Then two people may do
the same work, or one card is updated while someone reads the other.

So SyncDesk looks for the card by the ID it wrote on it. If the card is there, it carries on.
If it still cannot find it after several tries, it stops and asks a person to check the board.

**Why this helps users:** a problem they can see, with one clear thing to do, is better than
a duplicate they find a week later. **The cost:** now and then somebody has to look at the
board and tick a box.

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
   - **Payload URL:** the dashboard's public address, ending in `/webhooks/github`
   - **Content type:** `application/json`
   - **Secret:** the same secret
   - **Events:** only **Issues**

GitHub cannot reach `127.0.0.1`, so testing with real events needs a tunnel or a
hosted copy. Without a secret, the endpoint refuses every request.

| Answer | Meaning |
| --- | --- |
| `202` | `queued`, `duplicate` (already stored) or `ignored` (not needed) |
| `401` | The signature is missing or wrong |
| `413` / `422` | The payload is over 1 MB, or not in the expected shape |
| `502` | The dashboard server could not reach the API |
| `503` | `GITHUB_WEBHOOK_SECRET` is not set, or this is the demo |

GitHub does not send a failed delivery again by itself. After an outage, open the webhook's
**Recent Deliveries** page and press **Redeliver**. Repeats are safe.

Known limit: GitHub signs the body but not the delivery ID, so someone who captured
a real request could send it again under a new ID. Always use HTTPS.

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

## Host it

The `Dockerfile` builds one image with the dashboard and the API. Only the dashboard's port
is open to the outside.

**The demo:** `render.yaml` describes it for [Render's free plan](https://render.com/docs/free).
The free plan sleeps after 15 minutes without visitors, takes about a minute to wake, and
loses its files. That is fine for a demo, which rebuilds its made-up data.

**Real syncing** needs a host that never sleeps, because the worker runs inside the API, and
a PostgreSQL database that is kept. Set these, plus the Trello values from `.env.example`:

| Setting | Value |
| --- | --- |
| `ORIGIN` | The public address, such as `https://syncdesk.example.com` |
| `DATABASE_URL` | `postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE` |
| `GITHUB_WEBHOOK_SECRET` | The secret you gave GitHub |
| `DASHBOARD_PASSWORD_HASH` | The line `set_password` wrote in `.env` |

Build the image and check it with `scripts/check_container.sh`. It needs Docker.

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

### Checked by hand

- Real Trello: a card was created, edited and moved to Done, a late event was skipped, and a
  card whose answer was lost was found again, even when archived.
- Real GitHub: requests that GitHub signed were taken from its delivery log and sent to the
  container. Each was accepted once, recognised as a duplicate the second time, and refused
  after one byte was added.

### Not checked

- GitHub delivering straight to a hosted copy.
- Using the dashboard with a screen reader.

## Other limits

- There is one shared password, with no separate users or roles.
- One GitHub issue goes to one Trello board. Changes in Trello do not go back to GitHub.
- Comments, labels and assignees are not copied.
- Demo visitors share the same made-up data, so they can see each other's retries. It goes
  back to the start when someone opens the demo 10 minutes or more after the last reset.

## How AI was used

I built this with Claude Code. I chose the problem, the stack and the rules it had to follow,
such as never making two cards and never hiding a failure. Claude wrote most of the code,
tests and documentation. I wrote the test for the "API unavailable" message and the icons on
the status labels.

How the output was checked:

- Every phase went through its own pull request, with tests on SQLite and PostgreSQL.
- Claude broke the sync code on purpose in 10 ways to see if the tests noticed. They missed
  one, so a test was added for it, and then all 10 were caught.
- The process was stopped halfway through creating a card, to check that a restart did not
  make a second one.
- It was run against the real Trello, and against requests GitHub really signed.

Tests written by the same AI as the code can share its blind spots. That is why the checks
above also use the real services.
