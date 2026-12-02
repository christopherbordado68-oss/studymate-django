# Study Mate Docker setup

This folder contains the Docker files for the Study Mate project. The app's source code stays in the parent folder (the folder containing `manage.py`).

## Start the app

1. Install and open Docker Desktop.
2. Open PowerShell in the parent project folder, where `manage.py` is located.
3. If the project does not already have a `.env` file, make one from the example and replace the two secret placeholders with different random values:
   ```powershell
   Copy-Item docker-setup/.env.example .env
   ```
   Keep `.env` private.
4. Build the image and start the app:
   ```powershell
   docker compose -f docker-setup/compose.yaml up --build
   ```
5. Open `http://localhost:8000/login.html` in your browser. Admins and instructors use `http://localhost:8000/admin-login.html`.

To load sample accounts and demo content, open another PowerShell window in the project folder and run:

```powershell
docker compose -f docker-setup/compose.yaml exec web python manage.py seed_demo
```

The demo sign-in details are saved privately in the running container at `/app/demo-accounts.txt`.

Stop the app with `Ctrl+C`. The database and uploaded files are kept in a Docker volume. To remove that saved data too, run:

```powershell
docker compose -f docker-setup/compose.yaml down --volumes
```

This setup is for local development and class demos. It uses Django's development server and is not ready for a public production deployment.

## Files in this folder

- `Dockerfile` - instructions for building the app image.
- `compose.yaml` - instructions for starting the app and saving its data.
- `.dockerignore` - files to keep out of the image build.
- `.env.example` - a private-settings template to copy to the project folder as `.env`.

The project root also has its own `.dockerignore`; Docker uses that one for this build because the build context is the parent project folder.
