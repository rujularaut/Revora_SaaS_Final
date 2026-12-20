# Revora SaaS

Revora has two database-backed authentication journeys:

1. **User signup**: open `/#/signup`, enter the user and business details, and submit. The backend validates the email, password, required names, and duplicate email in PostgreSQL. A user and primary business are created in one transaction, then a JWT session is returned and the user is sent to `/#/app`.
2. **User login**: open `/#/login` and use the registered email and password. The backend checks the stored bcrypt hash and active status, then returns a JWT. Invalid credentials do not create a session.
3. **Admin login**: open `/#/admin/login`. In development, the backend creates one administrator on startup if it does not exist yet:

	- Email: `ADMIN_EMAIL` from `backend/.env`
	- Password: `ADMIN_PASSWORD` from `backend/.env` (no account is created while this is blank)

	Admin routes require a database user whose role is `admin`. User accounts receive `403 Forbidden` for admin APIs, and unauthenticated users are redirected to the appropriate login page.

## Local Run

After pulling changes run `alembic upgrade head` before starting the backend. Only Alembic changes the schema; the backend refuses to start on an outdated one. `alembic check` confirms that database and models agree.

Backup: `docker exec revora_postgres pg_dump -U revora -Fc revora_db -f /tmp/backup.dump`, then `docker cp revora_postgres:/tmp/backup.dump .`. Restore into an empty database with `pg_restore --no-owner`. Keep `GOOGLE_TOKEN_ENCRYPTION_KEY` separately: without it the stored Google tokens cannot be read.

Signup verifies the phone number over WhatsApp, so it needs working Twilio settings. The Google Business Profile page needs the `GOOGLE_*` settings. Backend tests: `pip install -r requirements-dev.txt`, then `python -m pytest` inside `backend` (needs the Docker database; they create and drop their own).

Behind a reverse proxy on another host, start uvicorn with `--forwarded-allow-ips=<proxy address>` (a proxy on the same host is trusted by default). Otherwise all visitors share one rate limit. Never use `*` unless only the proxy can reach the backend, because clients could then choose their own address.

First copy `backend/.env.example` to `backend/.env` (never overwrite an existing one) and fill in the values marked REQUIRED. The backend refuses to start without them.

Terminal 1:

```powershell
cd backend
docker compose up -d
alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
cd <repository root>
npm run dev -- --host 0.0.0.0
```

Open `http://localhost:5173/` (use `localhost`, not `127.0.0.1`: Google only returns to the registered address).

For production, set `ENVIRONMENT=production`, replace `SECRET_KEY` and `ADMIN_PASSWORD`, and provide the real database and CORS settings through environment variables. The backend refuses to start with the development secrets in production mode.
