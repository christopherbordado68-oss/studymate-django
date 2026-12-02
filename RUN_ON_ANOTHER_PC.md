# Run Study Mate on another PC

This guide is for a Windows PC. The easiest option is Docker Desktop; a Python-only option is included too. These steps run Study Mate for local use or a classroom demo. They do not set it up for public internet hosting.

## 1. Copy the project to the other PC

On the original PC, copy the whole `studymate-django` project folder using a USB drive, a private file share, or your usual source-control workflow. The folder to copy is the one containing `manage.py` and `requirements.txt`.

If you want the other PC to have the same accounts, notes, assignments, and uploads, also copy `users.db` and the `media` folder (if it exists). Stop the app before copying so the database is not being updated. This database-file copy applies to the Python option below; Docker keeps data in its own volume, so copying `users.db` alone does not move data into Docker. Keep `.env` private; it contains secret keys. For a private transfer, copy it too so existing login tokens continue to work. If you do not transfer it, create a new one as described below. Do not post `.env` or `users.db` publicly.

## 2. Create the environment file

In the project folder on the other PC, open PowerShell. If `.env` was not copied, run:

```powershell
Copy-Item .env.example .env
```

Open `.env` in Notepad. Replace `DJANGO_SECRET_KEY` and `JWT_SECRET` with two different long random values. To generate each value, run this command in PowerShell and copy the output:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Run it twice. Keep `.env` private. Email settings are optional; without them password-reset links appear in the app and server output during development.

## Option A: Run with Docker Desktop (recommended)

1. Install and start Docker Desktop for Windows. If prompted, allow it to use its normal WSL 2 setup.
2. In PowerShell, change to the project folder (the one containing `manage.py`):

   ```powershell
   cd "C:\path\to\studymate-django"
   ```

3. Build and start Study Mate:

   ```powershell
   docker compose up --build
   ```

   Wait for startup to finish, then keep this PowerShell window open while using the app. The container applies database migrations automatically.
4. On that PC, open [http://localhost:8000/login.html](http://localhost:8000/login.html). Admin and instructor sign-in is at [http://localhost:8000/admin-login.html](http://localhost:8000/admin-login.html).
5. To start with demo accounts and sample content, open a second PowerShell window in the project folder and run:

   ```powershell
   docker compose exec web python manage.py seed_demo
   ```

   The command prints where it saved the demo sign-in details inside the container. Keep those details private.
6. To stop the app, press `Ctrl+C` in the first PowerShell window. To start it again later, run `docker compose up` from the project folder.

Docker stores its database and uploads in a named volume. `docker compose down --volumes` removes that saved data, so do not run it if you need to keep the Docker data.

## Option B: Run with Python

1. Install Python 3.12 on the other PC. During setup, select **Add Python to PATH**.
2. Open PowerShell in the project folder, then create and activate a virtual environment:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation, use Command Prompt and run `.venv\Scripts\activate.bat` instead.
3. Install the project packages:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. Set up the database:

   ```powershell
   python manage.py migrate
   ```

   This creates `users.db` if it is not already present.
5. If there is no admin account yet, create one (replace the example values):

   ```powershell
   python manage.py create_admin admin@example.com "ChooseAStrongPassword" "Admin Name"
   ```

6. Start the app:

   ```powershell
   python manage.py runserver
   ```

7. Open [http://localhost:8000/login.html](http://localhost:8000/login.html). Admin and instructor sign-in is at [http://localhost:8000/admin-login.html](http://localhost:8000/admin-login.html).
8. When finished, press `Ctrl+C` in PowerShell. To use it again, open PowerShell in the project folder, activate `.venv`, and run `python manage.py runserver`.

To create demo accounts and sample content instead, run `python manage.py seed_demo` before starting the server. Keep the sign-in details it outputs private.

## Open it from another PC on the same Wi-Fi (optional)

The steps above make the site available on the PC running the server. To open it from another PC on the same trusted local network:

1. Start the app with Docker as above, or for Python run `python manage.py runserver 0.0.0.0:8000` instead of the default command.
2. On the server PC, open PowerShell and find its local IPv4 address:

   ```powershell
   ipconfig
   ```

   Find the IPv4 address under the active Wi-Fi adapter, for example `192.168.1.25`.
3. On the other PC, open `http://192.168.1.25:8000/login.html`, replacing the sample address with the server PC's address.
4. If Windows Firewall asks, allow Python or Docker on **Private networks** only. If the page does not load, check that both PCs are on the same Wi-Fi and that the server is still running.

Only use this network-sharing option on a trusted private network. The built-in Django development server in this project is for development and demos, not for hosting the app publicly on the internet.
