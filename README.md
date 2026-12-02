# Suvai Organics

Full-stack Flask e-commerce platform for organic products, farm gallery, partner/farmer onboarding, and admin inventory & order management.

## Stack

- **Backend:** Python, Flask, SQLAlchemy, Gunicorn
- **Database:** SQLite (local) / TiDB Cloud (production)
- **Frontend:** Jinja2 templates, Tailwind CSS

## Local Setup

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
flask --app app.py create-admin
python app.py
```

Open [http://localhost:5000](http://localhost:5000) (health check: `/health`).

## Docker

```powershell
Copy-Item .env.example .env
docker-compose up --build
```

## Render + TiDB Cloud

Deploy via `render.yaml` (or Docker Web Service) with health check `/health` and environment variables:
`SECRET_KEY`, `TIDB_HOST`, `TIDB_PORT=4000`, `TIDB_USER`, `TIDB_PASSWORD`, `TIDB_DB_NAME`, `MYSQL_SSL=true`, `TRUST_PROXY_COUNT=1`, `SESSION_COOKIE_SECURE=true`, `ADMIN_USERNAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`.

## Structure

- `app.py` — Flask routes, SQLAlchemy models, auth, and startup migrations
- `wsgi.py` — Gunicorn WSGI entry point
- `templates/` — Storefront, auth, and admin Jinja2 templates
- `static/` — Compiled CSS (`static/css/app.css`), images, and uploads
