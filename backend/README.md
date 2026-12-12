# SJC Lost & Found - FastAPI backend

Replaces PocketBase (`pocketbase/`) and the Flask image service (`python-service/`).

## Run it

    python -m venv .venv
    .venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
    pip install -r requirements.txt
    copy .env.example .env            # then edit DATABASE_URL and JWT_SECRET

    mysql -u root -p < schema.sql     # creates the sjc_lost_found database
    python -m app.scripts.create_admin sjc.office@phinmaed.com "SJC Office"

    fastapi dev main.py

- Phone or another PC on the same network: `fastapi dev main.py --host 0.0.0.0`
- Interactive docs (try every route): http://localhost:8000/docs
- Health check: http://localhost:8000/health
- No SMTP configured? OTP codes and match emails are printed in this console.
- Uploaded photos and avatars are stored in `uploads/` (back this folder up with the database).

## Routes

Everything is under `/api` except `/health`. "Who": public, user (signed in), admin, or
participant (a person in that conversation / owner of one of the matched items).

| Method | Path | Who |
|---|---|---|
| POST | /auth/signup/request-otp | public |
| POST | /auth/signup/verify | public |
| POST | /auth/login | public |
| POST | /auth/refresh | user |
| GET | /auth/me | user |
| POST | /auth/password/request-otp | public |
| POST | /auth/password/verify-otp | public |
| GET | /users?ids=a,b,c | user |
| GET | /users/{id} | user |
| PUT | /users/me/avatar | user |
| DELETE | /users/me/avatar | user |
| GET | /files/{items\|avatars}/{owner_id}/{filename}?thumb=WxH | public |
| GET | /items | public |
| GET | /items/{id} | public |
| POST | /items | user |
| POST | /items/{id}/verify | admin |
| POST | /items/{id}/recover | admin |
| GET | /notifications | user |
| GET | /notifications/unread-count | user |
| POST | /notifications | admin |
| PATCH | /notifications/{id}/read | owner |
| POST | /notifications/read-all | user |
| DELETE | /notifications/{id} | owner |
| POST | /claims | user |
| GET | /claims/mine | user |
| GET | /claims | admin |
| POST | /claims/{id}/approve | admin |
| POST | /claims/{id}/reject | admin |
| GET | /conversations | user |
| GET | /conversations/{id} | participant |
| POST | /conversations/{id}/hide | participant |
| POST | /conversations/{id}/unhide | participant |
| GET | /conversations/{id}/messages | participant |
| POST | /conversations/{id}/messages | participant |
| POST | /conversations/{id}/read | participant |
| GET | /messages/unread-count | user |
| GET | /admin-messages | user (own) / admin (all) |
| GET | /admin-messages/threads/{item_id}?userId= | user / admin |
| POST | /admin-messages | user / admin |
| POST | /admin-messages/threads/{item_id}/read?userId= | user / admin |
| GET | /matches | user (own) / admin (all) |
| POST | /matches/run | admin |
| POST | /matches/{id}/confirm | participant / admin |
| POST | /matches/{id}/reject | participant / admin |
| POST | /matches/{id}/return | participant / admin |
| WS | /ws?token=JWT | user |
| POST | /images/compare | admin |
| GET | /health | public |

## Where things live

Requests flow one way: **api → services → repositories → core/models**. Each layer only
imports from the ones to its right (plus `core`, `utils` and `Exceptions`, which any layer may use).

```
backend/
  main.py                 entry point for `fastapi dev/run` (just re-exports app.main:app)
  schema.sql              MySQL schema (mirror of core/models.py)
  app/
    main.py               app setup: CORS, lifespan, exception handlers, router registration
    api/                  HTTP routes. Thin: parse the request, call a service, serialize the result
      router.py           mounts every route module under /api
    dependencies/         FastAPI Depends() providers (db session, current user, services)
    services/             business rules and transactions (one class per area)
    repositories/         database queries only (one class per table/area)
    schemas/
      requests.py         request bodies (Pydantic)
      serializers.py      ORM object -> JSON shape the frontend expects
    core/                 config, DB engine, ORM models, JWT/bcrypt, WebSocket hub
    Exceptions/           AppException subclasses + the handlers that turn them into JSON
    utils/                emailer, image storage/hashing, text matching, rate limiter, ids, time
    scripts/              one-off commands, e.g. `python -m app.scripts.create_admin`
```

| Need to change... | Look in |
|---|---|
| A route or its permissions | `app/api/<area>.py` |
| A business rule (who can do what, what happens next) | `app/services/<area>_service.py` |
| A database query | `app/repositories/<area>_repository.py` |
| A table or column | `app/core/models.py` and `schema.sql` |
| The JSON a route returns | `app/schemas/serializers.py` |
| A request body or its validation | `app/schemas/requests.py` |
| Settings / env vars | `app/core/config.py` and `.env.example` |
| Match scoring | `app/utils/matching.py` (text) and `app/utils/images.py` (photos) |
| Emails | `app/utils/emailer.py` |
| Realtime events | `app/core/realtime.py` (services call `emit()`; sent after commit) |

## Deploying

- Start it with `fastapi run main.py --port 8000` (production mode, no auto-reload, listens on all interfaces).
- Set `JWT_SECRET` to a long random value, `API_PUBLIC_URL` to the public URL of this API,
  `CORS_ORIGINS` to your frontend URL(s), and `FRONTEND_URL` (used in emails).
- Run behind HTTPS (`wss://` is needed for the WebSocket when the site is on HTTPS).
- Run a single worker (the default for `fastapi run`). The realtime hub and
  rate limiter live in memory, so multiple workers would not share them.
- On the frontend set `VITE_API_URL` to the API's public URL.
