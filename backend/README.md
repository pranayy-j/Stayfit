# StayFit Backend

FastAPI service. Managed with [uv](https://docs.astral.sh/uv/), Python 3.12.

## Develop

```bash
# from the repo root, once: links the Neon project and writes DATABASE_URL(_UNPOOLED) to .env.local
neon deploy                   # or: neon env pull
cp .env.example .env          # optional overrides (GOOGLE_CLIENT_IDS, JWT_SECRET…)
uv sync
uv run alembic upgrade head   # apply DB migrations (uses the direct, unpooled Neon URL)
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

## Layout

Requests flow `controllers → services → repositories`; each layer only calls the one below it.

- `app/controllers/` — FastAPI routers and dependencies. HTTP only: parse requests, call a
  service, map results and domain errors to responses/status codes.
- `app/services/` — business logic and external integrations (Google, JWT). Owns transactions
  (`commit`/`rollback`); knows nothing about HTTP.
- `app/workflows/` — LangGraph pipelines for multi-step AI flows (e.g. voice update: classify →
  store). Nodes call services/repositories; the calling service owns the transaction.
- `app/repositories/` — database access (queries, `add`/`flush`). No business rules, no commits.
- `app/models/` — SQLAlchemy ORM tables. `app/schemas/` — Pydantic request/response models.

## Endpoints

| Route | What it does |
| --- | --- |
| `GET /health` | Health check |
| `GET /`, `GET /privacy` | Public homepage and privacy policy (HTML, from `app/pages/`; contact from `SUPPORT_EMAIL`) |
| `POST /auth/google` | Exchange a Google ID token for our tokens; creates the user on first login |
| `POST /auth/refresh` | Get a new access token (and a new refresh token) |
| `POST /auth/logout` | Revoke the session |
| `GET /auth/me` | The signed-in user |
| `POST /v1/voice-update` | Classify a transcript and, for an eating update, log its foods |
| `GET /v1/days/{YYYY-MM-DD}` | The foods logged on that day, one entry per food, earliest first |
| `GET /v1/days?month=YYYY-MM` | The days of that month with at least one food logged |
| `GET /v1/usage` | Today's voice updates against the daily limit, in the user's timezone |
| `POST /v1/admin/premium` | Make a user premium (body `{"user_id": ...}`); admin only |

## Auth

The app signs in with Google, then sends the Google ID token to `POST /auth/google`. The API
verifies it against `GOOGLE_CLIENT_IDS`, creates the user on first login, and returns two tokens:

- An **access token**: a JWT signed with `JWT_SECRET`, valid for `ACCESS_TOKEN_EXPIRE_MINUTES` (15).
- A **refresh token**, stored hashed in `auth_sessions`. Each `POST /auth/refresh` swaps it for a
  new one. A session ends after `REFRESH_TOKEN_INACTIVITY_DAYS` (30) without a refresh.

Native apps get the tokens in the response body and send `Authorization: Bearer <access token>`.
The web app sends `X-Client: web` on every request; for those requests the tokens are set as
httpOnly cookies instead and never appear in the body. Cookies are honoured only with that header,
which also guards against cross-site request forgery. Web origins must be listed in
`CORS_ORIGINS`.

## Voice updates

`POST /v1/voice-update` runs the LangGraph pipeline in `app/workflows/voice_update_graph.py`:

1. **Classify** (JEV via `langchain-typesafe`): is this about eating? If not, the run stops,
   nothing is stored, and the API responds `422` with `{"detail": "Not an eating update"}`; the app
   shows a message asking the user to mention what they ate or drank.
2. **Extract** (Claude Sonnet): each food's name, its amount exactly as said ("2 badi katori",
   "168 g") and its time. Claude doesn't guess grams. Every eating update is accepted:
   an unclear time is taken as the time of recording, an unclear quantity as one serving, and a
   word that isn't a food is dropped. If no food is left, the update is stored with nothing to log.
3. **Save and respond.** The voice update is committed with `food_logging_status = pending`, and
   the API responds `200` with `eating_status: "accepted"`.
4. **Log in the background.** The paused run resumes: look the foods up in `calorie_chart` by
   exact name, find any that aren't there by meaning or have Claude estimate them (below), work
   out each amount in grams or ml (below), then write one `eating_tracker` row per food.
   `food_logging_status` ends as `done` or `failed`.

### Foods by meaning

The same food must always log the same nutrition, whatever it is called. A name not in
`calorie_chart` (say "fulka") is embedded with Voyage (`voyage-4`), and the 5 chart foods with
the closest names are taken from `food_names` (pgvector, cosine). Claude Haiku decides whether
one is exactly the same food, differing only in language, spelling, singular or plural, or a
synonym. If so, the name is added to the chart as a copy of that food (`copied_from_id`): same
nutrition, and its portions copied once. If not, Claude Sonnet estimates the food, with its other
names in English and Hindi, singular and plural. Those names, and every copied name, are stored
in `food_names` with their embeddings. Either way the next mention is found by exact name, with
no Voyage or Claude call.

The chart is seeded with about 620 foods commonly eaten in India (`scripts/common_foods.py`):
`uv run python -m scripts.seed_calorie_chart`. It asks Claude for 20 foods at a time, the same
way a new food is estimated, commits each batch, and skips foods already in the chart, so a run
that stops can be run again. An estimate whose numbers can't be right (over 100 g of nutrients
per 100, or calories far from 4 x protein + 4 x carbs + 9 x fats + 7 x alcohol) is asked for
once more, and fails if it is still wrong.

Voyage is called with its SDK, not `langchain-voyageai`: the wrapper blocks the event loop on a
synchronous tokenizer and has no retries or timeout. Set `VOYAGE_API_KEY`; without a payment
method Voyage allows only 3 requests a minute.

### Amounts

The amount is stored and shown exactly as the user said it. Said in grams, ml, kg, litres,
ounces or pounds, it is used as is (converted to g or ml), with no everyday unit. Said in an
everyday unit, it comes from tables, so the same words always give the same amount:

- `everyday_unit_aliases` maps a phrase to a standard unit in `everyday_units`: "badi katori",
  "big bowl" and "bada bowl" are all `large katori`. A phrase nobody has said before is matched
  by Claude, to an existing unit or a new one, and the alias is kept.
- A **utensil** (katori, spoon, glass, cup) holds a fixed amount: its `ml_per_unit` for a liquid,
  its `grams_per_unit` for a solid. Whether a food is a liquid comes from its chart unit.
- A **count** unit (piece, slice, scoop) holds an amount that depends on the food. It is kept in
  `food_unit_portions`; Claude estimates a missing one once.
- A **plate** varies too much to keep: Claude estimates it every time.

The seeded units and aliases are in the `everyday_units` migration.

The paused run is held in memory, so a restart between steps 3 and 4 leaves that update `pending`.

## Daily limit and premium

Users without premium may store **6 voice updates a day** (`DAILY_UPDATE_LIMIT`). A day runs from
midnight to midnight in the user's IANA timezone (`users.timezone`), turned into UTC bounds with
`zoneinfo` from calendar dates, so DST days are 23 or 25 hours long. Updates count by the server's
`created_at`, not the phone's clock. Transcripts rejected as not about eating aren't stored and
don't count. Over the limit, `POST /v1/voice-update` answers `429` with a `Retry-After` header (the
seconds to the user's midnight).

The limit is checked twice: once before the AI calls, so a full day costs none, and again after
the new row is staged, with the user's row locked (`SELECT … FOR NO KEY UPDATE`) until commit. Two
requests from one user therefore can't both take the last update.

New users aren't premium. Premium users have no limit. Only the admin (`ADMIN_USER_ID`, by
default the owner's user id) may make a user premium, signed in as usual. For curl, mint a
short-lived admin access token with the server's `JWT_SECRET`:

```bash
TOKEN=$(uv run python -m scripts.admin_token)
curl -X POST http://localhost:8000/v1/admin/premium \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"user_id": "<user uuid>"}'
```

## Migrations

```bash
uv run alembic revision --autogenerate -m "describe change"   # after editing app/models
uv run alembic upgrade head
```

## Deploy

The API runs on Render's free plan as a Docker web service, defined in the repo-root
[`render.yaml`](../render.yaml) Blueprint and [`Dockerfile`](Dockerfile). It runs in Singapore, next to the
Neon database.

- **First time:** in Render, choose New > Blueprint, pick this repo, and fill in the secrets the
  Blueprint asks for (`DATABASE_URL`, `GOOGLE_CLIENT_IDS`, the API keys). `JWT_SECRET` is generated.
- **Later deploys:** every push to `main` deploys. A deploy restarts the server, so a voice update
  waiting for confirmation at that moment is lost (the paused state lives in memory).
- **One worker on purpose:** the paused state lives in that process's memory, so don't scale out
  or add workers before moving it to a Postgres checkpointer.
- **Migrations are not run on deploy.** Run `uv run alembic upgrade head` against the production
  database yourself before merging code that needs the new schema.
- **Sleep:** free services sleep after about 15 minutes without requests, and the next request
  waits for a cold start. An uptime monitor calling `GET /health` every 10 minutes keeps it awake;
  the free plan's 750 hours a month cover one service running all month.
- **Check a build locally:**
  ```bash
  docker build -t stayfit-api .
  docker run --rm -p 8000:8000 -e DATABASE_URL=... -e JWT_SECRET=... stayfit-api
  ```

## Test & lint

Tests run against a local Postgres (`docker compose up -d`), never Neon: `tests/conftest.py`
pins both database URLs to a `stayfit_test` database (override with `TEST_DATABASE_URL`).

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

