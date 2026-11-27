# Suvai Organics E-Commerce Platform

A full-stack Flask application for selling organic products, featuring a complete customer shopping experience and a comprehensive admin management dashboard.

## Prerequisites

- Python 3.8+
- pip (Python package manager)
- Virtual Environment (recommended) or Docker Desktop

## Installation and Setup

1. Navigate to the project directory:
   ```powershell
   cd "path/to/suvai-organics"
   ```

2. Create a virtual environment:
   ```powershell
   python -m venv venv
   ```

3. Activate the virtual environment:
   - Windows (PowerShell):
     ```powershell
     .\venv\Scripts\activate
     ```
   - Linux/macOS:
     ```bash
     source venv/bin/activate
     ```
   You should see `(venv)` in your terminal prompt.

4. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

## Production & Docker Setup

Run the application inside a production-hardened Docker container (Python 3.12, unprivileged user, Gunicorn WSGI server, healthcheck):

1. Copy the example environment file and configure secrets:
   ```powershell
   Copy-Item .env.example .env
   ```
   Generate a strong `SECRET_KEY`:
   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
   Set `SECRET_KEY`, `ADMIN_USERNAME`, and `ADMIN_PASSWORD` inside `.env`. For plain HTTP local Docker testing only, set `SESSION_COOKIE_SECURE=false` (keep `true` behind HTTPS in production).

2. Build and start the container:
   ```powershell
   docker-compose up --build
   ```
3. Access the website: [http://localhost:5000](http://localhost:5000) (Healthcheck: `GET /health`)
4. Stop the container: Press `Ctrl + C` or run:
   ```powershell
   docker-compose down
   ```

### Option 2: Render (Web Service) + TiDB Cloud (Database)

1. Create a free Starter database cluster in **TiDB Cloud**, create a database (e.g., `suvai_organics`), and copy your host, port (`4000`), user, and password.
2. Push this repo to GitHub and create a **Blueprint** (using `render.yaml`) or a **Docker Web Service** on Render with:
   - **Health Check Path:** `/health`
   - **Environment Variables:** `TIDB_HOST`, `TIDB_PORT=4000`, `TIDB_USER`, `TIDB_PASSWORD`, `TIDB_DB_NAME=suvai_organics`, `MYSQL_SSL=true`, `TRUST_PROXY_COUNT=1`, `SESSION_COOKIE_SECURE=true`, `SECRET_KEY`, and initial `ADMIN_USERNAME` / `ADMIN_EMAIL` / `ADMIN_PASSWORD`.

## Starting the Application (Local Development)

1. Ensure your virtual environment is active.
2. Initialize the database and create an admin account via CLI (or set `ADMIN_USERNAME` / `ADMIN_PASSWORD` environment variables):
   ```powershell
   flask --app app.py create-admin
   ```
3. Start the Flask application:
   ```powershell
   python app.py
   ```
   (Set `$env:FLASK_DEBUG="true"` only when local debugging is needed; debug mode is disabled by default.)
4. Open your browser and navigate to:
   - [http://localhost:5000](http://localhost:5000)

## Stopping the Application

1. Press `Ctrl + C` in the terminal where Flask is running.
2. Deactivate the virtual environment when finished:
   ```powershell
   deactivate
   ```

## Health Check

Verify the running service and database connectivity:

```powershell
curl http://localhost:5000/health
```

## Application Features

### Customer Features
- Browse and Filter Products: Search by keyword or filter by organic category (Cold-Pressed Oils, Millets & Grains, Honey & Sweeteners, Spices & Masalas, Dairy & Ghee, Pulses & Lentils, Health Foods).
- User Authentication: Secure registration and login with bcrypt password hashing and CSRF protection.
- Shopping Cart: Add and manage product quantities in session cart.
- Checkout & Order Confirmation: Input shipping address, calculate subtotal and taxes, and review invoice details.
- Order History: Authenticated customer profile to track order statuses.
- Contact and Inquiries: Send inquiries directly to the store management.
- Farmer and Business Partner Applications: Register as an organic farming partner or distributor.

### Admin Features
- Admin Dashboard: Access via `/admin-login` to inspect revenue, orders, inventory levels, and customer activity.
- Product Management: Add, edit, upload images, update inventory, and soft-delete products (`/products/upload`, `/product/edit/<id>`).
- Order Management: Filter orders by status (Pending, Processing, Shipped, Delivered, Cancelled) and update delivery progress.
- Partner and Farmer Approvals: Review, approve, or reject vendor and farmer submissions.
- Contact Inquiries: View, triage, and mark inquiries as read or resolved (`/admin/contact-queries`).
- Gallery Management: Upload and categorize real-world organic farm images.

## Project Structure

- `app.py`: Core application routes, SQLAlchemy models, authentication, CSRF validation, and startup migrations.
- `data/`: SQLite database storage (`data/suvai.db`).
- `templates/`: Jinja2 templates for store pages, customer auth, and admin interfaces.
  - `layout.html` / `admin-layout.html`: Base templates.
  - `products.html`, `cart.html`, `checkout.html`, `order-confirmation.html`.
  - `admin-dashboard.html`, `product-edit.html`, `contact-manage.html`.
- `static/`:
  - `uploads/`: Uploaded product images.
  - `uploads/gallery/`: Gallery showcase photos.
  - `images/`: Logo and static image assets.

## Troubleshooting

- Port Conflict (Port 5000 in use): Ensure any previous Flask instances or background tasks are terminated, or change port in `app.run(port=...)`.
- Missing Database Tables: The application runs automatic migrations on startup (`run_db_migrations()`).
- Image Upload Permissions: Ensure the `static/uploads` and `static/uploads/gallery` directories have write permissions.
- CSRF Token Errors: Ensure form submissions include `csrf_token` via the Jinja `{{ csrf_token() }}` helper.
