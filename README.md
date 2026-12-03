# Study Mate — Django version

This is a straight port of the Node/Express version to Django + Django REST
Framework. **The frontend files are untouched** — every HTML/CSS/JS page
works exactly as before, because the API endpoints (`/api/login`,
`/api/students`, etc.) return the exact same JSON shapes as the Node
version did.

## Structure
```
studymate-django/
├── manage.py
├── requirements.txt
├── .env.example
├── studymate/            ← Django project settings & URL routing
│   ├── settings.py
│   └── urls.py
├── portal/                ← the Django "app" — all the actual logic
│   ├── models.py          ← User, Note, Assignment, Announcement, ScheduleItem
│   ├── views.py            ← every /api/... endpoint
│   ├── permissions.py      ← IsAdmin permission check
│   ├── admin.py             ← registers models with Django's built-in admin panel
│   └── management/commands/create_admin.py
└── frontend/               ← the same HTML/CSS/JS files from the Node version, unchanged
```

## What's different from the Node version (and why)

- **Database**: SQLite via Django's ORM instead of raw SQL with `better-sqlite3`. Functionally identical.
- **Password hashing**: Django's built-in PBKDF2 hasher instead of bcrypt. Both are secure; this just uses Django's default rather than adding a dependency to match bcrypt exactly.
- **Auth tokens**: JWTs via `djangorestframework-simplejwt` instead of the `jsonwebtoken` package. Same `Authorization: Bearer <token>` header format, so the frontend needed **zero changes**.
- **Admin roles are enforced for real** (not deferred) — every admin-only endpoint requires `role == 'admin'`, checked server-side via a custom `IsAdmin` permission class. A student calling an admin endpoint gets a real `403`.
- **Bonus**: Django ships a built-in admin panel. Every model (users, notes, assignments, announcements, schedule) is registered there too, at `/django-admin/` — a second way to manage data beyond the custom-styled pages, useful for quick debugging.

## Setup

1. **Install dependencies** (a virtual environment is recommended):
   ```bash
   python -m venv venv
   source venv/bin/activate        # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Set your secrets**:
   ```bash
   cp .env.example .env
   ```
   Open `.env` and set `DJANGO_SECRET_KEY` and `JWT_SECRET` to two different long random strings.

   To send password-reset emails, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, and `SMTP_FROM` in `.env` with your mail provider's SMTP settings. Set `SMTP_SECURE=false` for STARTTLS (commonly port 587), or `true` for implicit TLS (commonly port 465). `SMTP_USER` and `SMTP_PASS` are the sender credentials; the reset message is addressed to the email entered on the form, and that email must belong to an existing account. Keep `.env` private. Without SMTP, the development server displays a one-time reset link in the app and terminal instead of sending email.

3. **Run migrations** (creates `users.db`):
   ```bash
   python manage.py migrate
   ```

4. **Create your first admin account** (there's no self-service way to become admin — intentional):
   ```bash
   python manage.py create_admin admin@example.com yourpassword "Admin Name"
   ```
   Running this again on an existing email promotes that account to admin instead of erroring.

5. **Start the server**:
   ```bash
   python manage.py runserver
   ```
   By default this runs on port 8000 (not 3000, like the Node version) — open `http://localhost:8000/login.html`.

   To match the old port: `python manage.py runserver 3000`

6. **(Optional) Load demo data** for presenting the system:
   ```bash
   python manage.py seed_demo
   ```
   This creates a demo admin, two instructors, four students, two class sections, and sample assignments, announcements, and schedule items. All demo accounts share one password, saved in `demo-accounts.txt` (excluded from git). Running it again reuses the same records and password.

## Run with Docker (local demo)

Docker packages the app and its Python dependencies into an image, then runs that image in a container. Install Docker Desktop first, then open a terminal in this folder (the one containing `manage.py`).

1. If you have not created `.env` yet, copy `.env.example` to `.env` and replace the two secret placeholders with different random values. Keep `.env` private.
2. Build the image and start the app:
   ```bash
   docker compose up --build
   ```
   The first start creates or updates the database automatically. Leave this terminal open while using the app.
3. Open `http://localhost:8000/login.html` in your browser. Admins and instructors use `http://localhost:8000/admin-login.html`.
4. To load sample accounts and school data, open a second terminal in this folder and run:
   ```bash
   docker compose exec web python manage.py seed_demo
   ```
   The sign-in details are written inside the running container to `/app/demo-accounts.txt`. Keep them private. To read them in the terminal, run `docker compose exec web cat /app/demo-accounts.txt`.
5. Stop the app with `Ctrl+C`. Start it again later with `docker compose up`.

The database and uploaded files are kept in the Docker volume named `studymate_data`. To remove that data as well as stop the app, run `docker compose down --volumes`.

This Docker setup is for local development and class demos. It uses Django's development server and serves frontend files with Django's development static file handler, so it is not ready for a public production deployment.

## Everything else

Notes, Assignments, Announcements, Class Schedule, password reset (emails the link when SMTP is configured; in development, the reset link is also shown in the app and printed to the server terminal), search + pagination on the student list — all work identically to the Node version. See the endpoints in `portal/views.py` and `portal/urls.py` if you want to see exactly how each one is implemented.

### Assignment class sections

Assignments posted by instructors are sent only to students enrolled in the selected class sections. Admins create and manage sections from **Manage class sections** on the Study Mate admin dashboard. Each section can have a department, program/course, section, subject, academic year, instructor, and student roster. Instructors can select one or more sections assigned to them. Existing assignments are preserved as school-wide during the class-section migration.

### Django's built-in admin panel (bonus)

The Study Mate admin dashboard links to the custom section manager. Django's built-in admin remains available as a separate developer tool at:
```
http://localhost:8000/django-admin/
```
The `create_admin` command sets both `is_staff=True` and `is_superuser=True`, so admin accounts can use Django Admin and manage models directly. Re-run it with an existing account's email (password is optional) to promote that account and keep its current password.

## Student sign-up and calendar sync

- **Create account**: the student login page links to `register.html`. Students enter their full name, Student ID, email, and password, plus an optional course and department. New accounts are always students; staff accounts are still created only by an admin. After signing up, students can log in with their email or Student ID.
- **Calendar sync (iCalendar)**: the student dashboard has a *Sync to your calendar* card. It gives each student a private `.ics` link (`/api/calendar/<secret>.ics`) containing their weekly class schedule and assignment due dates, with reminders 15 minutes before class and 1 day before a due date. The link works with Google Calendar, Outlook, and Apple/phone calendars. Clicking **Reset link** issues a new secret and turns off the old link. Feeds stop working for inactive accounts. Google and Outlook fetch the feed from their own servers, so subscribing only works when Study Mate runs on a public address. On `localhost`, use **Download .ics** and import the file.

## Email notifications

Students get an email when an instructor posts:

- **A new assignment**: only students on the targeted class sections are emailed. The email shows the instructor, the due date in school time (`SCHOOL_TIME_ZONE`, default `Asia/Manila`), the instructions and a link to the Assignments page.
- **A new announcement**: every active student is emailed, with the announcement text and a link to read it.

The command `send_due_reminders` handles due-date reminders. It emails each student who hasn't handed in an assignment due within the next 24 hours. Each student gets at most one reminder per assignment, so it is safe to run the command often.

- Each email goes to one student, so nobody sees anyone else's address.
- Emails are sent in the background after the post is saved, so posting stays fast. A mail problem never stops an assignment or announcement from being posted.
- Students can turn emails off, and back on, with the **Email notifications** switch on their profile page.
- Emails need the same SMTP settings as password reset (see Setup step 2). Without SMTP, nothing is sent and the server terminal prints one line saying what would have gone out.

### Run the reminders on a schedule

Run the reminder command every hour. Reminders it sends outside a web request use `SITE_URL` from `.env` for their links, so set that to the address students open Study Mate at, for example `SITE_URL=https://studymate.example.edu.ph`.

```bash
python manage.py send_due_reminders            # work due within the next 24 hours
python manage.py send_due_reminders --hours 48 # or a longer window
```

- **Windows:** in Task Scheduler, create a task that repeats every hour. Set its action to run `venv\Scripts\python.exe` with the arguments `manage.py send_due_reminders`, and set "Start in" to the project folder.
- **Docker:** run `docker compose exec web python manage.py send_due_reminders` from an hourly Task Scheduler task or cron job.

## Security features

- **Rate limits** on the sign-in endpoints. Login allows 10 tries per minute for each account from one network address, so a whole class can still sign in from one school network. Sign-up allows 60 per hour per address, and password reset 5 per hour per account. Blocked requests get HTTP 429 with a message saying how long to wait. Change the numbers in `REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']` in `studymate/settings.py`. The counters live in Django's default in-memory cache, so they reset when the server restarts and are not shared between multiple server processes.
- **Password rules** for passwords people choose themselves (sign-up and password reset): at least 8 characters, not a common password, not numbers only, and not too similar to the person's name, email, or Student ID. Passwords an admin sets for an account still only need 8 characters.
- **Changing a password logs out other sessions.** Login tokens include a keyed fingerprint of the current password (never the password itself). After a reset, or when an admin sets a new password, older tokens stop working. Tokens issued before this feature existed don't have the fingerprint, so **everyone has to log in once after updating**.
- **Safe HTML rendering.** Pages escape quotes as well as `< > &` before inserting text into HTML. Without that, a name or title containing `"` could break out of an attribute and run script, for example on the admin's student list. Rich-text notes are cleaned with an allowlist before they are shown or saved. Only bold, italic, underline, lists, line breaks and inline PNG/JPG/GIF/WebP images are kept.
- **Server-side limits**: titles up to 255 characters, assignment and announcement text up to 20,000 characters, notes up to about 5 MB (inserted images up to 2 MB each), and schedule colors must be `#RRGGBB`.
- **CORS is off** by default because the frontend is served by Django on the same address. Set `CORS_ALLOWED_ORIGINS` only if a separate frontend must call the API.

## Production notes

To put Study Mate online for free, follow [DEPLOY-PYTHONANYWHERE.md](DEPLOY-PYTHONANYWHERE.md).

- The frontend files are served via Django's `django.views.static.serve`, which **explicitly warns it's not for production use**. For real deployment, serve the `frontend/` folder via Nginx, Whitenoise, or a CDN instead, and point `DEBUG=False` with real `ALLOWED_HOSTS`.
- Set `DEBUG=False` and a real `DJANGO_SECRET_KEY`/`JWT_SECRET` before deploying anywhere public. With `DEBUG=False`, the app **refuses to start** if either secret is missing, a placeholder, or shorter than 32 characters. Also set `ALLOWED_HOSTS` to your domain, `CSRF_TRUSTED_ORIGINS` to your site's full `https://` address (needed for Django Admin sign-in), and `HTTPS=True` once the site has a certificate.
- SQLite is fine for development; move to PostgreSQL for production traffic (Django's ORM makes this a one-line settings change, no query rewrites needed).
