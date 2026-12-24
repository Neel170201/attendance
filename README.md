# Bright Attendance — Professional edition

A mobile-responsive attendance-only Streamlit app for office staff. No payroll, salary menus, GPS, camera, or microphone access. The deployment ZIP contains only application files and setup instructions, no sample records or test screens.

## Upgrade your current Streamlit deployment

1. Back up your existing Neon database or local persistent SQLite file before upgrading.
2. Extract this ZIP. In your existing GitHub repository replace **app.py**, **core.py**, and **.streamlit/config.toml** from the new package. Keep your existing requirements.txt (the package contains the same pinned dependencies).
3. Do **not** change your existing DATABASE_URL or ADMIN_PASSWORD in Streamlit Secrets. Keep your actual secrets out of GitHub.
4. Commit the three files together, then allow Streamlit to update, or reboot the app from its dashboard.
5. Sign in as owner, check the existing employee list, open attendance history, and verify one employee's punch-in and punch-out from a phone before enabling the entire team.

The new version reuses the previous database schema and does not delete existing employees or attendance records. It creates only non-destructive attendance indexes. If the original salary-enabled database is in use, legacy financial columns and tables remain untouched for data safety; the app has no payroll routes and only exposes attendance data. A **fresh** installation has no financial tables or columns. The legacy SQLite upgrade is automated-test verified; your live Neon/PostgreSQL deployment still needs a pilot test.

## Mobile use

Open your deployed Streamlit HTTPS link in a mobile browser. Employees can sign in with their ID and PIN. The employee page uses responsive cards, stacked full-width touch-friendly punch controls on narrow screens, and a mobile-friendly recent attendance list instead of a wide table. Admin has a wrapping top menu and optional roster card/table views. A mobile browser may create a home-screen shortcut; this is a web app, not a native Android/iOS application.

Leave "Shared office computer" checked on common office devices: each successful punch signs the user out so another employee can sign in. On an individual phone, uncheck it to stay signed in for up to one hour, subject to browser session availability. After expiry, sign in again. Admin sessions expire after four hours.

## Accuracy and workflow

- Timestamps are created on the server and displayed in India Standard Time.
- One attendance entry per employee per shift starting date; no duplicate punch-in or punch-out. Concurrent writes are serialized per employee in PostgreSQL and through SQLite write transactions.
- Overnight punch-out works within 24 hours of punch-in. An open shift older than 24 hours requires an owner correction to prevent inflated work hours.
- Admin can correct missing or mistaken times with a required reason and audit trail; future, reversed, overlapping and longer-than-24-hour corrected shifts are rejected.
- The active-staff dashboard shows checked in, open today, completed, and not checked in, with previous-date open shifts highlighted separately.
- Daily and monthly reports include employee filtering, monthly attendance totals, completed working hours, late-arrival counts and CSV downloads.
- The office start minute is configurable. Late labels are computed from the currently configured start time, so changing it also changes historical late labels. Original timestamps do not change.
- Work duration measures actual elapsed time between completed punches. No automatic break deduction. Open shifts are not included in completed-hour reports. Checked-in days include open shifts. Not checked in does not independently establish absence or approved leave.

## New installation

Use Python 3.12. From this extracted folder:

```bash
python -m pip install -r requirements.txt
```

Copy .streamlit/secrets.example.toml to .streamlit/secrets.toml. Choose a strong unique admin password (12+ characters). For a local persistent SQLite database:

```toml
ADMIN_PASSWORD = "YOUR_OWN_STRONG_RANDOM_PASSWORD"
DATABASE_PATH = "data/attendance.db"
```

For an external Neon PostgreSQL database:

```toml
ADMIN_PASSWORD = "YOUR_OWN_STRONG_RANDOM_PASSWORD"
DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
```

Replace placeholders with actual credentials and never commit them to GitHub. Real secrets belong in Streamlit's deployment settings, or the server's private environment variables.

Start locally:

```bash
python -m streamlit run app.py
```

On Streamlit Cloud choose app.py as the entrypoint; use a durable database (Neon PostgreSQL or a server with persistent storage). The app initializes the schema automatically. For Docker deployments use the supplied Dockerfile and configure persistent storage and HTTPS.

## Verification

14 automated tests have passed on temporary SQLite databases and Streamlit's UI test harness, including: owner and employee login, workflow navigation, employee creation, shared-device auto sign-out, consecutive daily shifts, overnight shifts, duplicate prevention under simultaneous requests, 20 concurrent employee workflows, employee deactivation, bad-PIN rate limit, admin corrections, overlapping/future/overlong shifts, and an upgrade from the original schema. These tests did not use live employee records.

The responsive CSS and user interface have been designed for different screen sizes; physical mobile browser rendering and production PostgreSQL have not been independently verified. Pilot-test the actual deployed app on your phone and with one employee before rollout. The source is a small-office solution, not a formally audited security product. Maintain database backups and HTTPS, and do not reuse employee PINs. No GPS means remote or proxy punching cannot be prevented solely by the app.
