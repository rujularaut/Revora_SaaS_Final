# Revora SaaS Final 

Revora has two database-backed authentication journeys:

1. **User signup**: open `/#/signup`, enter the user and business details, and submit. The backend validates the email, password, required names, and duplicate email in PostgreSQL. A user and primary business are created in one transaction, then a JWT session is returned and the user is sent to `/#/app`.
2. **User login**: open `/#/login` and use the registered email and password. The backend checks the stored bcrypt hash and active status, then returns a JWT. Invalid credentials do not create a session.
3. **Admin login**: open `/#/admin/login`. In development, the backend seeds this test administrator on startup:

	- Email: `admin@revora.ai`
	- Password: `RevoraAdmin123!`

	Admin routes require a database user whose role is `admin`. User accounts receive `403 Forbidden` for admin APIs, and unauthenticated users are redirected to the appropriate login page.

## Local Run

Terminal 1:

```powershell
cd E:\Revora_SaaS_Final\backend
docker compose up -d
alembic upgrade head
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Terminal 2:

```powershell
cd E:\Revora_SaaS_Final
npm run dev -- --host 0.0.0.0
```

Open `http://localhost:8080/Revora_SaaS_Final/`.

For production, set `ENVIRONMENT=production`, replace `SECRET_KEY` and `ADMIN_PASSWORD`, and provide the real database and CORS settings through environment variables. The backend refuses to start with the development secrets in production mode.
