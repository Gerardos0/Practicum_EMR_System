# Practicum EMR System

Teaching EMR for UTEP health-professions courses, built as our practicum project. All patients are synthetic.

## Tech Stack

The stack as built. The original proposal PDF differs; [docs/adr/0001-architecture.md](docs/adr/0001-architecture.md) records what was chosen and why.

**Frontend**
- React 19 + TypeScript 6, Vite 8 (Rolldown), React Router 7
- Material UI 9
- Pages load on demand; React and MUI ship as separate cached chunks
- SheetJS (`xlsx` 0.20.3) for roster spreadsheets, vendored in `frontend/vendor/` so `npm ci` needs only the npm registry

**Backend**
- Python 3.11 + FastAPI, REST under `/api/v1`
- SQLAlchemy 2 (async) with asyncpg, Pydantic 2
- Alembic migrations

**Database**
- PostgreSQL 16. The `audit_events` table is append-only (a trigger rejects updates and deletes).

**Testing and CI**
- Pytest (backend), Vitest (frontend units), Playwright + axe-core (end-to-end and accessibility, in `e2e/`)
- GitHub Actions: backend tests, frontend lint/tests/build, then the end-to-end suite against a freshly seeded stack

**Deployment**
- API and database on Render (`render.yaml`), frontend on Vercel

## Features

- Students and instructors can use patient charts, write notes, create referrals, and review notes.
- Courses move from `planned` to `active`, from `active` to `ended`, and from `ended` to `archived`. Ended courses can return to `active`. Archived courses cannot reopen. Ended and archived courses reject changes to patients, notes, referrals and roster imports. Roster removal stays available so access can be removed after a course ends. Archived courses are hidden from non-admin course lists.
- The same course code can be used for different terms. Each code and term pair must be unique.
- The roster page has an Add people card with a single-person form and spreadsheet upload. Admins import students and course coordinators. Course coordinators add instructors. A course keeps at least one instructor, and nobody can remove their own instructor seat.
- Admins can create courses, manage course status and roster access, deactivate and reactivate accounts, review audit activity, and view course reports with CSV export.
- Each chart has a guided visit page (`/patients/<id>/visit`) that walks through check-in, rooming, the clinical steps, the note, sign-off and checkout.
- Courses have a clinical track that shapes the chart and the visit. **Pharmacy** (PHAR courses): medication history with per-medication reconciliation, lab orders and monitoring, fill verification. **Physical therapy** (PHYT courses): intake, tests and measures, goals and plan of care, treatment minutes. Other courses use the general office visit.

## Roles

| Role | Capabilities |
| --- | --- |
| Student | Advance encounters, write and sign notes, update unlocked chart sections, and create referrals. |
| Instructor | Create patients and cases, update patient status, reset practice charts, co-sign or return notes, grade with an uploaded rubric, export grades and chart time, and view audit activity. Instructors do not create or import student accounts. |
| Course coordinator | Instructor permissions, plus adding and removing instructors on their own courses. |
| Admin | Student accounts (create, enroll, reset access, archive, purge), course status, coordinator access, teaching exports, and audit activity. Creating patients and cases stays with instructors. Admins need an instructor membership to author cases. |
| Patient | View-only portal: labs, last signed visit, prescribed medications, and the active medication list. |

## API additions

All paths below are under `/api/v1`.

- `POST /courses` creates a course. Admin permission is required.
- `POST /courses/{course_id}/status` changes course status. Admin permission is required.
- `POST /courses/{course_id}/roster/import` imports rows with `role=student` or `role=instructor`. Only admins can add instructors.
- `DELETE /courses/{course_id}/roster/{user_id}?role=student|instructor` removes a course membership. Staff need roster-import permission. Instructor removal also needs instructor-remove permission. The endpoint blocks self-removal and removal of the last instructor.
- `PATCH /users/{user_id}/active` changes a user's active state. Admin permission is required.
- `GET /reports/courses/{course_id}?format=csv` returns a course report as CSV. Without `format=csv`, it returns JSON. Admin permission is required for both formats.

## Project Structure

```text
Practicum_EMR_System/
├── frontend/
├── backend/
├── docker-compose.yml
├── .env.example
└── README.md
```

## First-Time Setup

Clone the repository and enter the project:

```bash
git clone https://github.com/Gerardos0/Practicum_EMR_System.git
cd Practicum_EMR_System
```

### Frontend

```bash
cd frontend
npm install
cd ..
```

### Backend

```bash
cd backend

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

cd ..
```

> Windows users can activate the virtual environment with:
>
> `.venv\Scripts\activate`

## Run the Project

### 1. Start the Database

From the repository folder:

```bash
docker compose up -d
```

### 2. Start the Backend

Open a terminal:

```bash
cd backend
source .venv/bin/activate
alembic upgrade head
python -m app.scripts.seed
uvicorn app.main:app --reload
```

The migration command applies all database migrations. The seed command creates demo accounts, courses, charts and the sample cases (Maya Chen for pharmacy, Andre Brooks for physical therapy); it is safe to run again. In development, the seed password defaults to `practicum-demo`. Set `SEED_DEMO_PASSWORD` to use another value. The seeded sign-ins are:

- Pharmacy students (PHAR 5320): `maria.gonzalez@miners.utep.edu`, `daniel.reyes@miners.utep.edu`
- Physical therapy students (PHYT 6310): `bucky.barnes@miners.utep.edu` (fresh Andre Brooks case), `luis.ortega@miners.utep.edu`
- Instructor: `joe.mota@utep.edu`
- Administrator: `clarissa.dominguez@utep.edu`
- Administrator who also teaches: `gerardo.sillas@utep.edu`
- Patient demo: `patient.demo@example.com`

Use the configured seed demo password for each account.

The seed builds a clean demo set: three courses, a realistic student roster, practice and assigned (homework) charts, three case masters, and three live simulation patients. Only simulation patients use the clinic flow. `SIM-1003` waits in the waiting room, `SIM-1001` is checked in for Daniel Reyes, and `SIM-1002` is roomed in Exam 2. Practice and assigned charts are always `In progress` or `Checked out`, never Scheduled, Checked in or Roomed.

To wipe a messy database and rebuild the clean demo, run:

```bash
python -m app.scripts.seed --reset
```

It lists how many rows it will delete per table and asks you to type `RESET`. It deletes every account, course, chart, note, sign-in token and audit row, and keeps permissions, roles, disciplines and the sim lab rooms. This cannot be undone. `SEED_DEMO_PASSWORD` must be set. Add `--yes` to skip the prompt.

Backend:

```text
http://localhost:8000
```

API documentation:

```text
http://localhost:8000/docs
```

### 3. Start the Frontend

Open a second terminal:

```bash
cd frontend
npm run dev
```

Frontend:

```text
http://localhost:5173
```

## Daily Start

Once you've completed the first-time setup, you only need:

**Terminal 1**

```bash
docker compose up -d

cd backend
source .venv/bin/activate
alembic upgrade head
uvicorn app.main:app --reload
```

**Terminal 2**

```bash
cd frontend
npm run dev
```

The default `docker compose up -d` starts the database. To run the API in Docker, use this command from the project folder:

```bash
docker compose --profile api up -d --build
docker compose exec api python -m app.scripts.seed
```

API:

```text
http://localhost:8000
```

The API container runs `alembic upgrade head` at startup. It does not seed demo data. Run the seed command separately when needed.

If `alembic` or `uvicorn` is "command not found", the virtual environment isn't active: run `source .venv/bin/activate` in that terminal first.

## Testing and CI

Backend tests use Pytest and a separate `emr_test` PostgreSQL database. The test setup creates that database when needed, applies migrations, and seeds demo data. Start the Compose database, then run:

```bash
cd backend
pytest -v
```

Frontend checks:

```bash
cd frontend
npm run lint
npm test        # Vitest
npm run build
```

End-to-end and accessibility tests (Playwright + axe) run against a running stack. Start the API and frontend, then:

```bash
cd e2e
npm install
npx playwright install chromium
E2E_API_URL=http://localhost:8000 npm test
```

GitHub Actions runs on pull requests and pushes to `master`: backend `pytest` with PostgreSQL; frontend `npm ci`, lint, Vitest and build; then the end-to-end suite against a freshly migrated and seeded stack. `alembic check` should report no drift after model changes.

## Known Limitations

- Courses cannot be deleted. Archive a course instead. Archived courses cannot reopen.
- Admin permissions do not grant instructor membership. To use Instructor mode for a course, an admin must also be rostered there as an instructor.
- The roster form, spreadsheet upload, and student account API require a 9-digit 800 number.
- Passwords need at least 10 characters and can't be a common choice or contain the email name (NIST SP 800-63B style, no forced symbols).
- Protected and psychiatry notes are hidden from students, including notes they wrote themselves (a team decision).
- Simulation charts are a separate shared handoff. Assessment copies stay private to the student they were assigned to. Encounter statuses are Scheduled, Checked in, Roomed, In progress, Checked out, and Closed.

## Deploy

### API on Render

In Render, New → Blueprint, and pick this repo. Set `SEED_DEMO_PASSWORD` when it asks.

After the first deploy, open the service shell and run:

```bash
python -m app.scripts.seed
```

On every start the service runs `alembic upgrade head` and `python -m app.scripts.ensure_live_demo` (see `backend/start.sh`), so new migrations and the sample cases apply on deploy.

Copy the service URL. The database is the smallest paid Postgres plan. The free web service sleeps when idle.

### Frontend on Vercel

Import the repo. Root directory is `frontend`. Add `VITE_API_URL` and set it to the Render URL, with no trailing slash.

`https://*.vercel.app` is allowed. For another domain, set `CORS_ORIGINS` on the Render service.

## Important

Do not commit `.env` files, passwords, API keys, or real patient information to the repository.
