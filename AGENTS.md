# Agent instructions

Short guide for AI agents working in this repo. Long setup and production docs live in [README.md](README.md). MCP integration: [docs/MCP.md](docs/MCP.md).

## Project

- **Stack**: Django 6, PostgreSQL 17, Nginx, Docker Compose.
- **Code root**: [`app/`](app/) (Django project and apps).
- **Default locale**: German (`LANGUAGE_CODE = 'de'` in [`app/main/settings.py`](app/main/settings.py)).
- **Auth**: Custom user model `user.CustomUser`.
- **Apps** under `app/`: `main`, `pages`, `user`, `group`, `district`, `motion`, `mcp`.

## Setup

1. Copy environment file if needed: `cp env.example .env` (never commit `.env`).
2. Start the stack: `docker compose up --build -d`.
3. Check services: `docker compose ps`.

`./app` is bind-mounted into the `app` container ([`docker-compose.yml`](docker-compose.yml)), so edits to Python, templates, and static files usually **do not** require a rebuild.

Rebuild when you change [`Dockerfile`](Dockerfile), [`requirements.txt`](requirements.txt), or [`nginx/`](nginx/):

```bash
docker compose up --build -d
```

## Commands

Run Django management commands **inside** the `app` service:

| Task | Command |
|------|---------|
| Migrations | `docker compose exec app python manage.py makemigrations` then `migrate` |
| Shell | `docker compose exec app python manage.py shell` |
| Translations extract | `docker compose exec app python manage.py makemessages -a` |
| Translations compile | `docker compose exec app python manage.py compilemessages` (required after `.po` edits) |
| Logs | `docker compose logs -f app` |
| Local UI | http://localhost (Nginx on port 80) |

## Conventions

- New Django apps live in `app/<name>/`; colocate tests in `tests.py` for that app.
- User-facing strings: gettext / `{% trans %}`; update locale files when adding UI copy.
- Do not commit secrets or `.env`.
- Avoid `docker compose down -v` — it removes the Postgres volume and deletes local data.
- Do not hand-edit migration files except when fixing a broken migration.

## Testing (required after a change)

The Compose stack must be running. Django’s test runner talks to the `db` service and creates its own test database.

1. **Rebuild** if the image or dependencies changed; wait until `docker compose ps` shows `app` and `db` running (and `db` healthy).
2. **Migrate** if models changed: `docker compose exec app python manage.py migrate`.
3. **Run tests** — narrow scope first, then the full suite:

```bash
# Example: tests for one app (replace motion with the app you changed)
docker compose exec app python manage.py test motion --noinput

# Full suite (required before considering the task done)
docker compose exec app python manage.py test --noinput --verbosity=1
```

4. A change is **not complete** until the full-suite command exits with code 0.

CI runs the same test command on the host ([`.github/workflows/test.yml`](.github/workflows/test.yml)); locally always use the `docker compose exec app` form above.

5. For **UI, URL, or template** changes, also verify the flow at http://localhost.

## Definition of done

- Full test suite passes via Docker Compose.
- New migrations committed when models changed.
- `compilemessages` run when `.po` files were edited.
- Do not create git commits unless the user explicitly asks.