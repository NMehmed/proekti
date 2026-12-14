# proekti

Project management platform: a Django + Django Ninja API with a React + Material UI frontend.

## Requirements

- Python 3.15 and the packages from `requirements.txt`
- Node.js LTS (for the frontend)

## Backend

```bash
python -m venv venv                              # once
venv/Scripts/pip install -r requirements.txt     # once (Windows)
venv/Scripts/python manage.py migrate
venv/Scripts/python manage.py runserver
```

The API is served at `http://127.0.0.1:8000/api/`, with interactive docs at `/api/docs/`.
The Django admin is at `/admin/`.

`SECRET_KEY` is read from the `DJANGO_SECRET_KEY` environment variable. Without it a development key is used, which is fine locally only.

## Frontend

```bash
cd frontend
npm install                                      # once
npm run dev
```

The app runs at http://localhost:5173 and forwards `/api` and `/admin` to the backend on port 8000, so both servers have to run. Keep port 5173: it is listed in `CSRF_TRUSTED_ORIGINS` and other ports fail the CSRF check.

| Command          | What it does                            |
| ---------------- | --------------------------------------- |
| `npm run dev`    | Starts the development server           |
| `npm run build`  | Type-checks and builds into `dist/`     |
| `npm run lint`   | Runs oxlint                             |

All texts shown in the interface are in `frontend/src/messages.ts`.

## Tests

```bash
venv/Scripts/python manage.py test
```
