# ADR 0001: Architecture as built

- Status: accepted
- Date: 2026-12-01
- Supersedes: the stack in the original proposal PDF, which no longer matches the code

## Context

The system is a teaching EMR for UTEP health-professions courses. Every patient is synthetic, so
production HIPAA controls are out of scope, but the habits a real EMR teaches (audit trails, entered-in-error
instead of delete, co-signature, role-scoped access) are in scope. The team lost access to the client in
late November 2026; open questions are settled from the answered client questions and recorded in the
project audit.

## Decisions

**1. Web app: React SPA + FastAPI REST API + PostgreSQL.**
React 19, TypeScript, Vite and MUI on the front end; FastAPI with async SQLAlchemy 2 and asyncpg on the back
end; PostgreSQL 16 with Alembic migrations. Hosted on Render (API and database) and Vercel (front end).
One language per tier keeps a student team productive, and the free or cheap hosting tiers fit a course.

**2. The server owns every rule.**
Permissions live in one place, `backend/app/services/access.py` (`ROLE_PERMISSIONS`). The seed writes the
database's role table from it, and the API sends each role's permissions with the signed-in user; the
front end only reads them. The acting role travels in the JWT. A test fails if the database copy drifts.

**3. Chart modes.** A case is an instructor's master. Assessment copies are one per student and private.
Practice charts are shared and resettable. Simulation charts are a shared live handoff between stations.
Snapshot, reset and copy logic walk one list of chart collections (`CHART_COLLECTIONS`), so a new
collection is added in one place.

**4. Nothing clinical is deleted.** Vitals, lung sounds, immunizations, allergies, flowsheet rows and
medications are marked entered in error and stay in the record. Signed notes are corrected by addendum.
`audit_events` is append-only at the database level (a trigger rejects UPDATE, DELETE and TRUNCATE) and
pages by event id.

**5. Course tracks shape the chart.** A course's track (`pharmacy`, `physical_therapy`, or none) decides the
visit steps and chart sections. Pharmacy gets medication history with reconciliation, lab orders and
monitoring, and fill verification. Physical therapy gets intake, tests and measures, goals and plan of care,
and treatment minutes (timed units by the 8-minute rule, never dollar amounts). PT data is one flowsheet
table (`therapy_records`) typed by kind, the way EHR flowsheets work. Nursing, OT and SLP exist as
disciplines and use the general office visit until a course needs its own track.

**6. The guided visit is derived, not stored.** The visit page's steps and their states are computed from
the chart (visit status, vitals since check-in, review marks, orders, notes, flowsheet), so the rail and
the chart can't disagree. Only facts that can't be derived are stored, such as the rooming review marks.

**7. Outside references are link-outs.** Lexicomp is opened through the UTEP library; the in-app interaction
list is a small, labeled teaching set. ICD-10 and RxNorm come from NLM services, with plain fallbacks
when they're down. CPT is limited to E/M codes with no amounts.

**8. Testing.** Pytest against a real PostgreSQL test database (savepoint per test, same session settings
as production), Vitest for front-end logic, and Playwright with axe-core for end-to-end flows and WCAG 2.1
AA checks. CI runs all three, the end-to-end suite against a freshly migrated and seeded stack.

**9. Dependencies install from the npm registry only.** SheetJS publishes outside npm, so its 0.20.3
tarball is vendored in `frontend/vendor/` and referenced as a `file:` dependency.

## Consequences

- Adding a permission means editing `ROLE_PERMISSIONS` and re-running the seed; nothing in the front end
  changes.
- Adding a discipline-specific workflow means adding a track, its visit steps in
  `frontend/src/features/visit/officeVisit.ts`, and its panels; the general visit keeps working.
- Note templates are still defined on both sides (`backend/app/services/templates.py` and
  `frontend/src/features/encounters/noteTemplates.ts`). Serving them from the API is the next step if they
  start to drift.
- Students can't reopen a protected or psychiatry note, even one they wrote. Revisit this if students should
  write such notes at all.
