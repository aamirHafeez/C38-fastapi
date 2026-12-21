# Acme Events

A FastAPI and PostgreSQL application for Acme Corp employees. Browse the event board, search by title and date, and reserve a seat with a work email. Organizers can sign in to schedule events, change capacity, review attendees and cancel registrations.

The frontend is plain HTML, CSS and JavaScript. FastAPI serves the frontend and Swagger assets locally. No JavaScript build or separate frontend server is needed.

## Run locally

Use Python 3.12 and a running PostgreSQL 16 server with the `psql` client. Run the commands from the repository root. If you already extracted the source ZIP, start at the virtual environment step in the folder containing `main.py`.

### 1. Install the application

```sh
git clone https://github.com/aamirHafeez/C38-fastapi.git
cd C38-fastapi
python -m venv .venv
```

Activate with `source .venv/bin/activate` on macOS or Linux, or `.\.venv\Scripts\Activate.ps1` in Windows PowerShell. On systems where the Python executable is called `python3`, use that name to create the environment.

```sh
python -m pip install -r requirements.txt
```

### 2. Set up PostgreSQL

Open `psql -U postgres -h 127.0.0.1 -d postgres` using your local PostgreSQL administrator account. For a new installation, run these commands in psql. Set a unique password when prompted by `\password`.

```sql
CREATE ROLE acme LOGIN;
\password acme
CREATE DATABASE acme OWNER acme;
CREATE DATABASE acme_test OWNER acme;
\q
```

If these databases already exist, use the existing owner credentials or choose new names. The application role needs permission to create tables and the test role needs permission to create schemas in the test database. No superuser privileges are required by the app.

### 3. Configure the app

Copy `.env.example` to `.env`. Use `cp .env.example .env` on macOS or Linux, or `Copy-Item .env.example .env` in PowerShell. Generate a private signing key with this command.

```sh
python -c "import secrets; print(secrets.token_hex(32))"
```

Edit the four entries in `.env`. Replace both occurrences of `change-me` with the database password and paste the generated key after `JWT_SECRET=`.

```dotenv
DATABASE_URL=postgresql+asyncpg://acme:change-me@127.0.0.1:5432/acme
TEST_DATABASE_URL=postgresql+asyncpg://acme:change-me@127.0.0.1:5432/acme_test
JWT_SECRET=
ACCESS_TOKEN_MINUTES=30
```

Use a URL-encoded password if it contains reserved characters such as `@`, `/` or `#`. The server checks for a key of at least 32 characters. Keep `.env` private and out of Git. Environment variables take precedence over the file.

#### Using Neon from Windows

For a hosted setup, use two databases on the same Neon branch, for example `neondb` and `acme_events_test`. In **Connect**, turn off connection pooling and copy each direct URL. Keep your own credentials and hostname. Use the `postgresql+asyncpg://` prefix and replace the default query string with `?ssl=verify-full` for this driver.

If asyncpg reports a missing `root.crt`, run the following in each activated PowerShell terminal before running the app or tests. This points the driver to the CA certificates installed with the project and keeps hostname verification enabled.

```powershell
$env:PGSSLROOTCERT = (python -m certifi).Trim()
Test-Path $env:PGSSLROOTCERT
```

Check that the result is `True`. Use the Neon SQL Editor on the application database to run the contents of `attendance.sql` if you do not have psql installed.

### 4. Create an organizer and start the server

```sh
python create_user.py
python seed.py
python -m uvicorn main:app --reload
```

- Choose an organizer username and a password of at least 12 characters. Password input is hidden. This account is separate from the PostgreSQL role.
- The optional `seed.py` command adds six events and fictional attendees only when the events table is empty. Omit it to start with an empty calendar.
- Startup creates missing tables. It does not migrate existing columns. Use a fresh database when trying this project for the first time.

| Page | Local address |
| --- | --- |
| Event board | [http://127.0.0.1:8000/](http://127.0.0.1:8000/) |
| Interactive Swagger UI | [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) |
| OpenAPI JSON | [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json) |
| ReDoc | [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc) |

Open an event to register. Use **Organizer login** to see **New event** and **Manage**. The board holds the token in memory. Reloading the page signs you out.

## Exercise the API

In Swagger, choose **Authorize**, enter the username and password from `create_user.py`, leave the client fields blank, and click **Authorize**. Use **Try it out** and **Execute** on an operation. Executing the token endpoint directly shows the token response. Use the Authorize dialog to attach a token to protected operations.

| Method and path | Access | Success | Purpose |
| --- | --- | --- | --- |
| `POST /auth/token` | Credentials | 200 | Exchange form fields `username` and `password` for a bearer token |
| `POST /events` | Organizer | 201 | Create an event |
| `GET /events` | Public | 200 | List events by date and ID |
| `GET /events/{event_id}` | Public | 200 | View one event and its seat count |
| `PUT /events/{event_id}` | Organizer | 200 | Replace all five editable fields |
| `POST /events/{event_id}/registrations` | Public | 201 | Reserve one seat using employee name and email |
| `GET /events/{event_id}/registrations` | Organizer | 200 | Read the roster in registration order |
| `DELETE /registrations/{registration_id}` | Organizer | 204 | Cancel one registration |
| `DELETE /events/{event_id}` | Organizer | 204 | Delete the event and its registrations |

### Example walkthrough

1. Create an event with the following JSON. Use its returned `id` as `event_id`. For a PUT request, send all five fields again, changing the location or capacity.

```json
{
  "title": "Python service lab",
  "description": "Build a FastAPI service with the platform team.",
  "date": "2027-03-18",
  "location": "Studio 4",
  "max_capacity": 2
}
```

2. Try `GET /events?title=pYThon&date=2027-03-18&skip=0&limit=10`. Title matching is partial, case-insensitive and treats SQL wildcard characters literally. The optional date is an exact calendar day. Both collection endpoints accept `skip` (default 0) and `limit` (default 10, range 1–100). Each returns a JSON array.
3. Register one employee using the following JSON. Save the returned registration `id`, which can be different from the event ID.

```json
{
  "employee_name": "Sam Lee",
  "employee_email": "sam@example.com"
}
```

4. Repeat the same request for a duplicate conflict. Try another email to fill the last seat. View the roster, cancel one reservation using its registration ID, then delete the event.

Errors use `detail`. Invalid or missing authentication returns 401. Missing records return 404. A duplicate, full event or capacity reduction below attendance returns 409. Invalid bodies, IDs, dates or pagination bounds return 422 with field details. Successful deletes have an empty body.

## Run the tests

Use the same activated environment and `.env` in a second terminal. The server does not have to be running.

```sh
python -m pytest -v
```

Tests run against a separate PostgreSQL database. Its name must end in `_test` and differ from the application database. Each API test creates a unique schema. SQLAlchemy includes that schema in table names during setup and requests, even when a proxy ignores the session's `search_path`. Cleanup drops only that test's schema. You can rerun the suite without clearing existing tables.

HTTPX calls the FastAPI app in process with an override for the database session dependency. The suite checks every endpoint, authentication, validation, filtering, pagination, duplicate prevention, competing bookings, cancellation and cascade deletion.

To inspect bookings yourself, connect with `psql -h 127.0.0.1 -U acme -d acme` and run the read-only query in [attendance.sql](attendance.sql). From psql in the project directory, type `\i attendance.sql`.

## How the pieces fit together

| File | Responsibility |
| --- | --- |
| `db.py` | Environment settings, SQLAlchemy 2.0 async engine, session lifecycle and startup DDL |
| `models.py` | Events, organizers, registrations, foreign keys and the computed attendance count |
| `schemas.py` | Pydantic create, update, response and query contracts |
| `services.py` | Queries, authentication checks, capacity checks and transactions |
| `main.py` | HTTP endpoints, dependency wiring, Swagger metadata and static routes |
| `security.py` | Argon2 password verification and short-lived signed JWTs |
| `create_user.py` and `seed.py` | Local organizer provisioning and optional demo data |
| `static/` | Responsive board, original SVG illustrations and the [Inter font license](static/Inter-LICENSE.txt) |
| `tests/` | Pytest unit and PostgreSQL integration tests |

**Preventing overbooking.** A reservation locks its event row with `SELECT ... FOR UPDATE`. A separate count query then sees the previous writer's commit under PostgreSQL's default READ COMMITTED isolation. Concurrent changes for the same event wait for this transaction. Capacity edits use the same lock. A unique constraint on event ID and normalized email provides a second duplicate check. Deleting an event cascades to its registrations.

**Access and privacy.** Employee identity is a normalized email supplied during signup. This demo does not verify mailbox ownership. Only organizers can view other employees' data or cancel bookings. There is no public administrator signup. Passwords are hashed with Argon2 and never returned. Access tokens expire after 30 minutes by default. Use HTTPS for any network deployment and protect the signing key.

**Development.** Feature branches are merged into `main`. Inspect the history with `git log --graph --oneline --all`. OpenAI Codex assisted with implementation, tests and documentation. The assignment submission includes an AI usage record separately.
