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

## Everything else

Notes, Assignments, Announcements, Class Schedule, password reset (emails the link when SMTP is configured; in development, the reset link is also shown in the app and printed to the server terminal), search + pagination on the student list — all work identically to the Node version. See the endpoints in `portal/views.py` and `portal/urls.py` if you want to see exactly how each one is implemented.

### In-system documentation

Students, instructors, and administrators can open **System documentation** from their dashboard footer. It describes the implemented features, expected results, project scope, and known limitations.

### Assignment class sections

Assignments posted by instructors are sent only to students enrolled in the selected class sections. Admins create and manage sections from **Manage class sections** on the Study Mate admin dashboard. Each section can have a department, program/course, section, subject, academic year, instructor, and student roster. Instructors can select one or more sections assigned to them. Existing assignments are preserved as school-wide during the class-section migration.

### Django's built-in admin panel (bonus)

The Study Mate admin dashboard links to the custom section manager. Django's built-in admin remains available as a separate developer tool at:
```
http://localhost:8000/django-admin/
```
The `create_admin` command sets both `is_staff=True` and `is_superuser=True`, so admin accounts can use Django Admin and manage models directly. Re-run it with an existing account's email (password is optional) to promote that account and keep its current password.

## Production notes

- The frontend files are served via Django's `django.views.static.serve`, which **explicitly warns it's not for production use**. For real deployment, serve the `frontend/` folder via Nginx, Whitenoise, or a CDN instead, and point `DEBUG=False` with real `ALLOWED_HOSTS`.
- Set `DEBUG=False` and a real `DJANGO_SECRET_KEY`/`JWT_SECRET` before deploying anywhere public.
- SQLite is fine for development; move to PostgreSQL for production traffic (Django's ORM makes this a one-line settings change, no query rewrites needed).
