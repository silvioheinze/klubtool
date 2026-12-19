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

5. For **UI, URL, or template** changes, also verify the flow at http://localhost. Sign in first with the browser user below.

## Browser login

The homepage login form only asks for an email and sends a one-time code. For browser checks, use the password form at http://localhost/user/login/ so you do not need mail from the container logs.

The stack must be running. Create or reset a local superuser (safe to re-run; local development only):

```bash
docker compose exec app python manage.py shell -c "
from django.contrib.auth import get_user_model
from allauth.account.models import EmailAddress
User = get_user_model()
email, password = 'agent@localhost', 'agent-browser-test'
user, _ = User.objects.get_or_create(username='agent', defaults={'email': email})
user.email = email
user.is_active = user.is_staff = user.is_superuser = True
user.set_password(password)
user.save()
EmailAddress.objects.update_or_create(
    user=user, email=email,
    defaults={'primary': True, 'verified': True},
)
print('browser user ready', email)
"
```

Then open http://localhost/user/login/. The UI is German: fill **E-Mail-Adresse** with `agent@localhost`, **Passwort** with `agent-browser-test`, and submit **Anmelden**. From the homepage, the same form is behind **Mit Passwort anmelden**. Success is the authenticated home page, with the login card gone.

Reuse this user for later checks. It is a superuser, so permission-gated pages are reachable. For a non-admin flow, create a second user the same way with `is_superuser=False`.

## Definition of done

- Full test suite passes via Docker Compose.
- New migrations committed when models changed.
- `compilemessages` run when `.po` files were edited.
- Do not create git commits unless the user explicitly asks.