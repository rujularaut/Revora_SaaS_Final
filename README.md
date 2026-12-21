# Revora SaaS

Revora has two database-backed authentication journeys:

1. **User signup**: open `/#/signup`, enter the user and business details, and submit. The backend validates the email, password, required names, and duplicate email in PostgreSQL. Outside development, signup stays closed until `TERMS_URL` and `PRIVACY_URL` in `backend/.env` are public https addresses. A user and primary business are created in one transaction, then the browser gets a session cookie and the user is sent to `/#/app`.
2. **User login**: open `/#/login` and use the registered email and password. The backend checks the stored bcrypt hash and active status, then sets a session cookie. Invalid credentials do not create a session.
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

### Requirements for a production server

- **One domain.** The session is an HttpOnly, SameSite=Strict cookie (`backend/app/core/session.py`). Browsers only send it if the website and the API share a domain, such as `app.example.com` and `api.example.com`, both over https. A website on `*.github.io` cannot sign in.
- **Security headers.** The API sends its own. `npm run build` writes those of the website to `dist/_headers`, which Cloudflare Pages and Netlify apply; configure any other host with the same lines. GitHub Pages cannot send headers, so there the website lacks HSTS and protection against framing. Set `VITE_API_BASE_URL` when building: the policy only allows that address.
- **Proxy.** It must send `X-Forwarded-Proto`, otherwise the API does not send HSTS.
- **Email.** `EMAILS_FROM_EMAIL` must be an address that your provider has verified, confirmed with `EMAILS_FROM_VERIFIED=true`.
- **Google encryption key.** To change it follow `backend/app/rotate_google_key.py`. Tokens stored since December 2026 cannot be read by older versions of the backend.
- **Audit log.** Administrator actions are kept in `admin_audit_events`. A trigger refuses changes, but the owner of the table can remove a trigger: run the backend with a database role that does not own the tables.

### Plans and payments

- Customers pay once per period (30 or 365 days) through Razorpay, in rupees. Nothing renews by itself.
- A plan starts only when Razorpay confirms the payment: through the webhook `https://<your API>/api/v1/billing/webhook`, or when the server asks Razorpay. In the Razorpay Dashboard, create this webhook, choose a secret, store it as `RAZORPAY_WEBHOOK_SECRET`, and select `payment.authorized`, `payment.captured`, `payment.failed`, `order.paid`, `refund.processed` and all `payment.dispute.*` events.
- Refunds are made in the Razorpay Dashboard. A full refund or a lost dispute ends the plan that was paid for, and an upgrade that was paid with its credit. After a partial refund the plan goes on until an administrator ends it.
- While the payment for the running plan is disputed, directly or as the credit behind an upgrade, the plan and its paid time are paused. If the dispute is won, the exact paused time is added back. Disputes about periods that are over pause nothing; one about a period that has not begun pauses it when it begins. "Closed" gives nothing back by itself: the server asks Razorpay, and an administrator decides under Payments if the outcome is not clear.
- Upgrades start at once. The unused part of what was really paid for the smaller plan is taken off the price; what is left over becomes extra time. Nothing is paid out. The calculations are kept in `upgrade_credits`, every change of a plan in `billing_history`.
- For a plan with fewer locations, customers choose which ones to keep until it starts. Otherwise the oldest stay. The others pause; nothing is deleted.
- Starter is not sold to new customers. Customers whose latest paid plan is Starter can renew it at the price and limits of its row in `plans`, also after it ended. The row also holds the limits of the trial, so do not change it lightly.
- Coupons work for monthly billing only. FOUNDER100, SCALEFAST and ANNUAL20 are kept as records and cannot be used or deleted.
- After a trial or plan ends, customers can still see and delete everything, but not create, approve, send or synchronize.
- Prices and limits are in the `plans` table. The backend enforces them. They are provisional: only signed-in users see them, and with live Razorpay keys nothing can be bought until `PRICES_CONFIRMED=true`.
- The monthly number of reviews counts those added by hand. Copying reviews from Google is off (`GOOGLE_REVIEW_SYNC_ENABLED`), and production refuses to start with it.
- Payments that do not fit their order wait under Admin > Payments for a decision.
