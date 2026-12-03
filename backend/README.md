# UzBridge AI backend

Run `pip install -r requirements.txt`, then `uvicorn app.main:app --reload --port 8000` from this directory. Production must set `DATABASE_URL` to PostgreSQL; SQLite is solely a local fallback. Set `VITE_API_BASE_URL=http://127.0.0.1:8000` for the frontend.
