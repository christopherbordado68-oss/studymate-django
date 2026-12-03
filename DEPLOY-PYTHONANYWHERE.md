# Put Study Mate online with PythonAnywhere

These steps put Study Mate on a public address like
`https://USERNAME.pythonanywhere.com`. Students can then open it from any
network, and calendar apps can subscribe to the calendar sync link.

Everywhere below, replace **USERNAME** with your PythonAnywhere username.
The free plan is enough to start. Its limits are listed at the end.

## 1. Get the code ready on your PC

PythonAnywhere copies the code from GitHub, so first commit and push your
latest work. `.env`, `users.db`, `media/` and `demo-accounts.txt` are
deliberately left out of git.

```powershell
git add -A
git commit -m "Prepare for PythonAnywhere"
git push
```

## 2. Create the account and copy the code

1. Sign up at https://www.pythonanywhere.com. The free "Beginner" plan is
   fine. Your username becomes part of the site address.
2. Open **Consoles → Bash** and run:

   ```bash
   git clone https://github.com/christopherbordado68-oss/studymate-django.git
   cd studymate-django
   ```

   If the repository is private, git asks for a username and password. Use
   your GitHub username and a GitHub personal access token as the password.
   Your GitHub password won't work here.

## 3. Install the Python packages

Still in the Bash console:

```bash
mkvirtualenv --python=/usr/bin/python3.13 studymate
pip install -r requirements.txt
```

Django 6.1 needs Python 3.12 or newer. If `python3.13` isn't found, use
the newest Python 3 version that `ls /usr/bin/python3*` shows.

## 4. Create the `.env` file

Run `nano .env` in the Bash console, or create the file from the
**Files** tab inside `/home/USERNAME/studymate-django/`. Paste this in and
fill in your values:

```ini
DEBUG=False
DJANGO_SECRET_KEY=paste-a-long-random-value
JWT_SECRET=paste-a-different-long-random-value
ALLOWED_HOSTS=USERNAME.pythonanywhere.com
CSRF_TRUSTED_ORIGINS=https://USERNAME.pythonanywhere.com
HTTPS=True

SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURE=false
SMTP_USER=your-gmail-address
SMTP_PASS=your-gmail-app-password
SMTP_FROM=Study Mate <your-gmail-address>

SITE_URL=https://USERNAME.pythonanywhere.com
SCHOOL_TIME_ZONE=Asia/Manila
EMAIL_NOTIFICATIONS_ASYNC=False
```

- **Secrets:** make two different random values by running this command
  twice:
  `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
  With `DEBUG=False` the site won't start while either secret is missing,
  still the example text, or shorter than 32 characters.
- **Email setting:** `EMAIL_NOTIFICATIONS_ASYNC=False` is required here.
  PythonAnywhere doesn't run background threads in web apps, so the emails
  are sent while the post is saved instead.
- **Keep `.env` private.** Never commit it.

## 5. Set up the database

Choose one option.

**Start fresh:**

```bash
python manage.py migrate
python manage.py create_admin admin@example.com "a-strong-password" "Admin Name"
```

Run `python manage.py seed_demo` as well if you want the demo accounts.

**Keep your current accounts and data:**

1. On your PC, stop the server.
2. In the **Files** tab, upload `users.db` into
   `/home/USERNAME/studymate-django/`.
3. If you have submitted files, also upload the `media` folder.
4. Run `python manage.py migrate`.

Then collect Django Admin's CSS:

```bash
python manage.py collectstatic --noinput
```

## 6. Create the web app

1. Open the **Web** tab and click **Add a new web app**.
2. Click **Next**, then choose **Manual configuration**. Don't choose
   "Django", which would create a new, empty project.
3. Pick the same Python version as in step 3.
4. On the web app page, set:
   - **Source code:** `/home/USERNAME/studymate-django`
   - **Virtualenv:** `/home/USERNAME/.virtualenvs/studymate`
5. Click the **WSGI configuration file** link. Delete everything in it and
   paste:

   ```python
   import os
   import sys

   path = '/home/USERNAME/studymate-django'
   if path not in sys.path:
       sys.path.insert(0, path)

   os.environ['DJANGO_SETTINGS_MODULE'] = 'studymate.settings'

   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```

   Save the file. `.env` is read automatically by the settings.
6. Under **Static files**, add these rows so the server sends them
   directly, which is faster than going through Django:

   | URL       | Directory                                       |
   |-----------|-------------------------------------------------|
   | `/static/` | `/home/USERNAME/studymate-django/staticfiles` |
   | `/css/`    | `/home/USERNAME/studymate-django/frontend/css` |
   | `/js/`     | `/home/USERNAME/studymate-django/frontend/js`  |
   | `/img/`    | `/home/USERNAME/studymate-django/frontend/img` |

   Don't add a row for `/media/`. Submitted files are only given to people
   allowed to see them, through the app itself.
7. Under **Security**, turn on **Force HTTPS**.
8. Click the green **Reload** button at the top.

Open `https://USERNAME.pythonanywhere.com`. You should get the student
sign-in page. Staff sign in at `/admin-login.html`.

## 7. Check email

In the Bash console (run `workon studymate` first if it's a new console):

```bash
cd ~/studymate-django
python manage.py sendtestemail your-own-address@example.com
```

If the email arrives, password reset and notifications work too.

## 8. Due-date reminders

The free plan allows one scheduled task, which runs once a day.

1. Open the **Tasks** tab.
2. Create a daily task. Times there are in UTC; **00:00 UTC is 8:00 AM** in
   the Philippines.
3. Use this command:

   ```bash
   /home/USERNAME/.virtualenvs/studymate/bin/python /home/USERNAME/studymate-django/manage.py send_due_reminders --hours 48
   ```

With a daily run, `--hours 48` means every student is reminded at least a
day before the due date. Each student still gets only one reminder per
assignment. Paid plans can run the task hourly with the default 24 hours.

## Updating the site later

After pushing new changes from your PC, run this in a PythonAnywhere Bash
console:

```bash
workon studymate
cd ~/studymate-django
git pull
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
```

Then click **Reload** on the Web tab.

## If something goes wrong

- **Errors:** the **Web** tab links to an **error log**. The last lines
  usually say what's wrong.
- **"Something went wrong" page or error 500:** check that `.env` exists,
  has both secrets, and that `ALLOWED_HOSTS` matches your address exactly.
- **"Too many redirects":** set `HTTPS=False` in `.env`, keep **Force
  HTTPS** on, and reload.
- **Django Admin has no styling:** run `collectstatic` again, then check
  the `/static/` row in step 6.
- **Pages look old after an update:** you probably forgot to click
  **Reload**.

## Free plan limits

- The site stops after 3 months unless you log in and click **Run until 3
  months from today** on the Web tab. PythonAnywhere emails a reminder
  first.
- One scheduled task a day, 512 MB of disk space (uploads included), and a
  limited amount of processing time per day. This is enough for a class
  demo or a small group of users.
- Free accounts can only reach approved internet services. Gmail's mail
  server is one of them; step 7 confirms it works.
- The free plan uses only the `pythonanywhere.com` address. A custom
  domain needs a paid plan.
