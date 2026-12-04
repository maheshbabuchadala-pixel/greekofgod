# SARVASATHI AI

**One Digital World for Every Generation — Learn · Grow · Achieve**

React + Vite + TypeScript web app and a FastAPI + MongoDB backend, built phase by phase from the SARVASATHI AI blueprint.

## Status

| Phase | Status |
|-------|--------|
| 1 Local setup (web + API) | Done |
| 2 MongoDB (connection, indexes, validation, seed, repositories) | Done — needs your Atlas test |
| 3 Auth & roles (register, verify, login, refresh rotation, reset, delete request) | **Code done — needs your test run** |
| 4+ Dashboards per role, learning, AI gateway, jobs feeds, Expo mobile, employer portal, offline/PWA | Not started |

Sample job listings are **demo data only** (`is_demo: true`) — not real vacancies.

## Run the backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1        # Linux/Mac: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
copy .env.example .env            # edit MONGODB_URI and JWT_SECRET
python -m app.db.seed_db          # creates collections, validators, indexes + demo data
python -m uvicorn app.main:app --reload --port 8000
```
Docs: http://localhost:8000/docs · Readiness: http://localhost:8000/api/v1/status

## MongoDB Atlas setup

1. Create a free Atlas project and cluster.
2. **Database Access**: user with **readWrite** on `sarvasathi_ai` only (not Atlas admin).
3. **Network Access**: add your current IP. Never `0.0.0.0/0` in production.
4. **Connect > Drivers**: put the string in `backend/.env` as `MONGODB_URI`.

## Auth (Phase 3)

| Endpoint | Purpose |
|----------|---------|
| `POST /api/v1/auth/register` | Adults only (18+ confirmation). Roles: learner, graduate, guardian, educator, employer. Same answer whether or not the email exists |
| `POST /api/v1/auth/verify-email` | One-time link; account stays `pending` until verified |
| `POST /api/v1/auth/login` | Returns a 15-minute access token; sets an HttpOnly refresh cookie |
| `POST /api/v1/auth/refresh` | Rotates the refresh token. Re-using an old one ends the whole session family |
| `POST /api/v1/auth/logout` | Revokes the session family |
| `POST /api/v1/auth/password-reset/request` and `/confirm` | 30-minute one-time link; confirm signs out all devices |
| `GET/PATCH/DELETE /api/v1/users/me` | Profile (name, language only). DELETE needs the password and marks the account for deletion |
| `GET /api/v1/saved-jobs`, `POST/DELETE /api/v1/jobs/{id}/save` | Reference example of per-user (IDOR-safe) data |

How it is protected: Argon2id password hashes; only SHA-256 hashes of tokens stored; role and status are re-read from the database on every request (never trusted from the token); `extra=forbid` request models so `role`/`status` cannot be injected; failed-login lockout (5 attempts / 15 min per email+IP) plus per-IP rate limits; Origin check on cookie endpoints; the API refuses to start outside `APP_ENV=local` with a weak `JWT_SECRET`; audit log with hashed IPs and no emails, passwords or tokens.

**Local email:** with `EMAIL_BACKEND=console`, the verification and reset links are printed in the API terminal. Open the link (`http://localhost:5173/?verify=...`) in the browser.

### Known limits (not built yet)
- **No real email provider.** Production sign-up cannot send verification mail until SES/SendGrid/etc. is added in `app/services/notify.py`.
- **No MFA, so no admin accounts.** Admin cannot be created through the API on purpose. The blueprint requires MFA for admin and privileged employer accounts.
- **Educator/employer accounts start unverified** (`role_verified=false`). The review workflow comes with the employer portal.
- **Account deletion is a request only.** A retention job that actually erases data is not built; it needs your approved retention period.
- **Child accounts are not possible yet** (Phase 10 guardian flow).
- Rate limiter is in-process (single server). Use Redis when running several instances.
- Two browser tabs refreshing at the exact same moment can trigger the token-reuse protection and sign you out. A short grace window can be added later.
- **Retention rules to approve:** one-time tokens and refresh tokens expire automatically (TTL); login-attempt counters are kept 1 hour. Audit logs and user data have no TTL.

## Tests

```powershell
cd backend
python -m pytest                              # unit tests, no database needed
$env:MONGODB_TEST_URI="mongodb+srv://..."     # throw-away cluster; creates and drops its own database
python -m pytest tests/test_auth_flow.py -v   # end-to-end auth, IDOR, lockout, token reuse
```

## Run the web app

```powershell
cd apps/web
npm install
npm run dev
```
Open http://localhost:5173. The Account section handles sign-up, sign-in and password reset. No-install preview of the design: open `SARVASATHI_AI_Frontend.html` (design only, no login).

Never commit `.env`.
