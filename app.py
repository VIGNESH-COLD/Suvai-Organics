import os
import re
import ssl
import math
import uuid
import time
import hmac
import click
import secrets
import smtplib
import tempfile
import threading
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps

from PIL import Image, UnidentifiedImageError
from flask import (
    Flask, render_template, request, redirect, url_for,
    send_from_directory, session, flash, abort, jsonify
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, login_required, logout_user, current_user
)
from flask_bcrypt import Bcrypt
from sqlalchemy import text, inspect, func, URL, create_engine
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.utils import secure_filename

# ---------------------------- Config ----------------------------

basedir = os.path.abspath(os.path.dirname(__file__))
app = Flask(__name__)


def _env_bool(name, default=False):
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ('1', 'true', 'yes', 'on')


def _utcnow():
    """Return naive UTC datetime without calling deprecated datetime.utcnow()."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


IS_PRODUCTION = os.environ.get('FLASK_ENV', '').strip().lower() == 'production'

secret_key = os.environ.get('SECRET_KEY', '').strip()
if not secret_key:
    if IS_PRODUCTION:
        raise RuntimeError(
            "SECRET_KEY environment variable must be set when FLASK_ENV=production."
        )
    # Ephemeral per-process random secret for non-production local runs/tests
    secret_key = secrets.token_hex(32)
    app.logger.warning("SECRET_KEY not set; using ephemeral key for this process.")

app.secret_key = secret_key

# Reverse-proxy awareness (enable only when deployed behind trusted reverse proxy)
proxy_count = max(0, int(os.environ.get('TRUST_PROXY_COUNT', '0')))
if proxy_count > 0:
    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=proxy_count,
        x_proto=proxy_count,
        x_host=proxy_count,
        x_prefix=proxy_count,
    )

# Cookie & Session Hardening
secure_cookies = _env_bool('SESSION_COOKIE_SECURE', default=IS_PRODUCTION)
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = secure_cookies
app.config['REMEMBER_COOKIE_HTTPONLY'] = True
app.config['REMEMBER_COOKIE_SAMESITE'] = 'Lax'
app.config['REMEMBER_COOKIE_SECURE'] = secure_cookies
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=12)

# Database Config - Test DB, TiDB / MySQL, or SQLite
def _resolve_ca_path():
    ca_pem = (os.environ.get('TIDB_CA_PEM') or os.environ.get('MYSQL_CA_PEM') or '').strip()
    if ca_pem:
        ca_file = os.path.join(tempfile.gettempdir(), 'tidb_ca.pem')
        with open(ca_file, 'w', encoding='utf-8') as f:
            f.write(ca_pem)
        try:
            os.chmod(ca_file, 0o600)
        except OSError:
            pass
        return ca_file
    explicit_path = (os.environ.get('MYSQL_CA_PATH') or os.environ.get('CA_PATH') or '').strip()
    if explicit_path:
        return explicit_path
    for candidate in ('/etc/ssl/certs/ca-certificates.crt', ssl.get_default_verify_paths().cafile):
        if candidate and os.path.exists(candidate):
            return candidate
    return None


TEST_DATABASE_URI = os.environ.get('TEST_DATABASE_URI')
MYSQL_URI = (os.environ.get('MYSQL_URI') or '').strip()
TIDB_HOST = (os.environ.get('TIDB_HOST') or '').strip()

if TEST_DATABASE_URI:
    app.config['SQLALCHEMY_DATABASE_URI'] = TEST_DATABASE_URI
    from sqlalchemy.pool import NullPool
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'poolclass': NullPool}
elif MYSQL_URI or TIDB_HOST:
    if MYSQL_URI:
        if MYSQL_URI.startswith('mysql://'):
            MYSQL_URI = 'mysql+pymysql://' + MYSQL_URI[len('mysql://'):]
        app.config['SQLALCHEMY_DATABASE_URI'] = MYSQL_URI
    else:
        app.config['SQLALCHEMY_DATABASE_URI'] = URL.create(
            drivername='mysql+pymysql',
            username=(os.environ.get('TIDB_USER') or '').strip(),
            password=os.environ.get('TIDB_PASSWORD') or '',
            host=TIDB_HOST,
            port=int(os.environ.get('TIDB_PORT', '4000')),
            database=(os.environ.get('TIDB_DB_NAME') or 'suvai_organics').strip(),
        )

    use_ssl = _env_bool(
        'MYSQL_SSL',
        default=bool(
            TIDB_HOST
            or 'tidbcloud.com' in MYSQL_URI.lower()
            or os.environ.get('TIDB_CA_PEM')
            or os.environ.get('MYSQL_CA_PEM')
            or os.environ.get('MYSQL_CA_PATH')
        ),
    )
    engine_opts = {
        'pool_pre_ping': True,
        'pool_recycle': 300,
    }
    if use_ssl:
        connect_args = {
            'ssl_verify_cert': True,
            'ssl_verify_identity': True,
        }
        ca_path = _resolve_ca_path()
        if ca_path:
            connect_args['ssl_ca'] = ca_path
        engine_opts['connect_args'] = connect_args
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = engine_opts
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'data', 'suvai.db')

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# File Upload Config
app.config['UPLOAD_FOLDER'] = os.path.join(basedir, 'static', 'uploads')
app.config['GALLERY_FOLDER'] = os.path.join(basedir, 'static', 'uploads', 'gallery')
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024  # 2MB
Image.MAX_IMAGE_PIXELS = 20_000_000
ALLOWED_IMAGE_FORMATS = {'PNG', 'JPEG', 'GIF', 'WEBP'}

# Ensure directories exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['GALLERY_FOLDER'], exist_ok=True)
os.makedirs(os.path.join(basedir, 'data'), exist_ok=True)

# Extensions
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'customer_login'
login_manager.login_message_category = 'info'

# ---------------------------- Rate Limiting ----------------------------

_rate_limit_store = defaultdict(deque)
_rate_limit_lock = threading.Lock()


def rate_limit(limit, window_seconds, methods=('POST',)):
    """Simple thread-safe sliding-window rate limiter keyed by client IP and route."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if (
                request.method in methods
                and app.config.get('RATELIMIT_ENABLED', True)
                and not app.testing
            ):
                client_ip = request.remote_addr or 'unknown'
                bucket_key = f"{fn.__name__}:{client_ip}"
                now = time.monotonic()
                cutoff = now - window_seconds
                with _rate_limit_lock:
                    bucket = _rate_limit_store[bucket_key]
                    while bucket and bucket[0] <= cutoff:
                        bucket.popleft()
                    if len(bucket) >= limit:
                        abort(429, description="Too many requests. Please wait and try again.")
                    bucket.append(now)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


# ---------------------------- CSRF Protection ----------------------------

def generate_csrf_token():
    if '_csrf_token' not in session:
        session['_csrf_token'] = secrets.token_hex(32)
    return session['_csrf_token']


app.jinja_env.globals['csrf_token'] = generate_csrf_token


@app.before_request
def check_csrf():
    # Allow testing without CSRF or when CSRF is explicitly disabled
    if not app.config.get('CSRF_ENABLED', True) or app.testing:
        return
    if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
        token = request.form.get('csrf_token') or request.headers.get('X-CSRFToken')
        session_token = session.get('_csrf_token')
        if not session_token or not token or not hmac.compare_digest(token, session_token):
            abort(400, description="Invalid or missing CSRF token.")


# ---------------------------- Models ----------------------------

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='customer')  # 'admin' or 'customer'
    session_token = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, default=_utcnow)

    def get_id(self):
        return f"{self.id}:{self.session_token or ''}"


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    price = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(40), nullable=True, default='pack')
    category = db.Column(db.String(50), nullable=False)
    stock = db.Column(db.Integer, default=0)
    image_filename = db.Column(db.String(200), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=_utcnow)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    customer_name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    shipping_address = db.Column(db.Text, nullable=False)
    city = db.Column(db.String(100), nullable=False)
    pin_code = db.Column(db.String(20), nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    subtotal = db.Column(db.Float, default=0.0)
    tax_amount = db.Column(db.Float, default=0.0)
    total_amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending, processing, shipped, delivered, cancelled
    notes = db.Column(db.Text, nullable=True)
    access_token = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, default=_utcnow)

    items = db.relationship('OrderItem', backref='order', lazy=True, cascade="all, delete-orphan")


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=True)
    product_name = db.Column(db.String(150), nullable=True)
    product_sku = db.Column(db.String(50), nullable=True)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)

    product = db.relationship('Product')

    @property
    def display_name(self):
        if self.product_name:
            return self.product_name
        if self.product:
            return self.product.name
        return f"Product #{self.product_id or 'N/A'}"

    @property
    def display_sku(self):
        if self.product_sku:
            return self.product_sku
        if self.product:
            return self.product.sku
        return "N/A"


class GalleryItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200), nullable=False)
    caption = db.Column(db.String(200), nullable=True)
    category = db.Column(db.String(50), default='Uncategorized')
    created_at = db.Column(db.DateTime, default=_utcnow)


class Farmer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    location = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    crops = db.Column(db.String(200), nullable=True)
    status = db.Column(db.String(20), default='pending')  # pending, approved, rejected
    created_at = db.Column(db.DateTime, default=_utcnow)


class Partner(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_name = db.Column(db.String(150), nullable=False)
    contact_person = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    type = db.Column(db.String(50), nullable=True)
    status = db.Column(db.String(20), default='pending')  # pending, approved, rejected
    created_at = db.Column(db.DateTime, default=_utcnow)


class ContactQuery(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='unread')  # unread, read, resolved
    created_at = db.Column(db.DateTime, default=_utcnow)


class PasswordResetToken(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    token = db.Column(db.String(100), unique=True, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    used = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=_utcnow)

    user = db.relationship('User', backref='reset_tokens')


# ---------------------------- Helpers & Validation ----------------------------

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_PAYMENT_METHODS = {'cod', 'upi'}
VALID_ORDER_STATUSES = {'pending', 'processing', 'shipped', 'delivered', 'completed', 'cancelled'}


@login_manager.user_loader
def load_user(user_id):
    if not user_id:
        return None
    raw_id, _, tok = str(user_id).partition(':')
    try:
        uid = int(raw_id)
    except (ValueError, TypeError):
        return None
    user = db.session.get(User, uid)
    if not user:
        return None
    expected_tok = user.session_token or ''
    if not hmac.compare_digest(expected_tok, tok):
        return None
    return user


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']


def validate_and_save_image(file_storage, upload_dir):
    """Validate extension and actual image content before safely saving to upload_dir."""
    if not file_storage or not file_storage.filename:
        return None

    filename = secure_filename(file_storage.filename)
    if not filename or not allowed_file(filename):
        raise ValueError('Invalid image format. Allowed formats: PNG, JPG, JPEG, GIF, WEBP.')

    try:
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img_format = (img.format or '').upper()
            if img_format not in ALLOWED_IMAGE_FORMATS:
                raise ValueError('Invalid image format. Allowed formats: PNG, JPG, JPEG, GIF, WEBP.')
            img.verify()
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img.load()
    except ValueError:
        raise
    except (UnidentifiedImageError, OSError, Exception) as exc:
        raise ValueError('Uploaded file is not a valid or readable image.') from exc

    file_storage.stream.seek(0)
    unique_filename = f"{uuid.uuid4().hex}_{filename}"
    target_dir = os.path.realpath(upload_dir)
    target_path = os.path.realpath(os.path.join(target_dir, unique_filename))
    if not target_path.startswith(target_dir + os.sep):
        raise ValueError('Invalid destination file path.')

    file_storage.save(target_path)
    return unique_filename


def is_valid_email(email):
    return bool(email and len(email) <= 150 and EMAIL_REGEX.match(email))


def validate_password(password):
    """Validate password meets minimum strength and bcrypt 72-byte ceiling."""
    if not password or len(password) < 8:
        return 'Password must be at least 8 characters long.'
    if len(password.encode('utf-8')) > 72:
        return 'Password must be 72 bytes or fewer.'
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        return 'Password must include at least one letter and one number.'
    return None


def escape_like(value):
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def rotate_login_session(user):
    """Prevent session/CSRF fixation by clearing session and rotating CSRF token on login."""
    saved_cart = session.get('cart')
    saved_guest_tokens = session.get('guest_order_tokens')
    session.clear()
    if saved_cart:
        session['cart'] = saved_cart
    if saved_guest_tokens:
        session['guest_order_tokens'] = saved_guest_tokens
    session['_csrf_token'] = secrets.token_hex(32)
    if not user.session_token:
        user.session_token = secrets.token_urlsafe(24)
        db.session.commit()
    login_user(user)


def parse_product_form(form):
    """Validate and parse shared product upload/edit fields."""
    sku = (form.get('sku') or '').strip()
    name = (form.get('name') or '').strip()
    description = (form.get('description') or '').strip()
    price_str = (form.get('price') or '').strip()
    unit = (form.get('unit') or '').strip() or 'pack'
    category = (form.get('category') or '').strip()
    stock_str = (form.get('stock') or '').strip()

    if not sku or not name or not price_str or not category:
        raise ValueError('SKU, Name, Category, and Price are required.')
    if len(sku) > 50 or len(name) > 150 or len(unit) > 40 or len(category) > 50 or len(description) > 5000:
        raise ValueError('One or more product fields exceed maximum allowed length.')

    try:
        price = float(price_str)
    except ValueError as exc:
        raise ValueError('Price must be a valid number.') from exc
    if not math.isfinite(price) or price <= 0:
        raise ValueError('Price must be a finite number greater than zero.')

    try:
        stock = int(stock_str) if stock_str else 0
    except ValueError as exc:
        raise ValueError('Stock must be a valid integer.') from exc
    if stock < 0:
        raise ValueError('Stock cannot be negative.')

    return {
        'sku': sku,
        'name': name,
        'description': description,
        'price': round(price, 2),
        'unit': unit,
        'category': category,
        'stock': stock,
    }


def send_password_reset_email(recipient_email, reset_link):
    """Send password reset link via configured SMTP server; log only in explicit debug mode."""
    mail_server = os.environ.get('MAIL_SERVER', '').strip()
    if mail_server:
        msg = EmailMessage()
        msg['Subject'] = 'Suvai Organics - Password Reset Request'
        msg['From'] = os.environ.get('MAIL_FROM', 'no-reply@suvaiorganics.com').strip()
        msg['To'] = recipient_email
        msg.set_content(
            "You requested a password reset for your Suvai Organics account.\n\n"
            f"Reset your password using this link (valid for 1 hour):\n{reset_link}\n\n"
            "If you did not request this, please ignore this email."
        )
        port = int(os.environ.get('MAIL_PORT', '587'))
        use_tls = _env_bool('MAIL_USE_TLS', default=True)
        username = os.environ.get('MAIL_USERNAME', '').strip()
        password = os.environ.get('MAIL_PASSWORD', '')
        with smtplib.SMTP(mail_server, port, timeout=10) as smtp:
            if use_tls:
                smtp.starttls()
            if username:
                smtp.login(username, password)
            smtp.send_message(msg)
    elif app.debug and not IS_PRODUCTION:
        app.logger.info("[DEV ONLY] Password reset link generated for %s: %s", recipient_email, reset_link)
    else:
        app.logger.warning("MAIL_SERVER is not configured; password reset email not sent.")


# ---------------------------- Migrations & Bootstrap ----------------------------

def create_admin():
    """Create initial admin from environment variables if no admin exists yet."""
    with app.app_context():
        existing_admin = User.query.filter_by(role='admin').first()
        if existing_admin:
            return

        admin_username = os.environ.get('ADMIN_USERNAME', '').strip()
        admin_email = os.environ.get('ADMIN_EMAIL', 'admin@suvaiorganics.com').strip().lower()
        admin_password = os.environ.get('ADMIN_PASSWORD', '')

        if not (admin_username and admin_password):
            app.logger.warning(
                "No admin user exists. Set ADMIN_USERNAME and ADMIN_PASSWORD env vars "
                "or run 'flask create-admin' to initialize an administrator."
            )
            return

        pw_err = validate_password(admin_password)
        if pw_err:
            raise ValueError(f"Invalid ADMIN_PASSWORD: {pw_err}")
        if not is_valid_email(admin_email):
            raise ValueError("Invalid ADMIN_EMAIL address.")

        hashed_pw = bcrypt.generate_password_hash(admin_password).decode('utf-8')
        new_admin = User(
            username=admin_username,
            email=admin_email,
            password=hashed_pw,
            role='admin',
            session_token=secrets.token_urlsafe(24),
        )
        db.session.add(new_admin)
        db.session.commit()
        app.logger.info("Initial admin account created for username '%s'.", admin_username)


def _ensure_mysql_database():
    """Create the target MySQL/TiDB database if it does not exist yet."""
    if db.engine.dialect.name != 'mysql':
        return
    engine_url = db.engine.url
    db_name = engine_url.database
    if not db_name or not re.fullmatch(r'[A-Za-z0-9_]+', db_name):
        return
    server_url = URL.create(
        drivername=engine_url.drivername,
        username=engine_url.username,
        password=engine_url.password,
        host=engine_url.host,
        port=engine_url.port,
        database=None,
        query=engine_url.query,
    )
    connect_args = app.config.get('SQLALCHEMY_ENGINE_OPTIONS', {}).get('connect_args', {})
    tmp_engine = create_engine(server_url, connect_args=connect_args, isolation_level='AUTOCOMMIT')
    try:
        with tmp_engine.connect() as conn:
            conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{db_name}`"))
    except Exception as exc:
        app.logger.warning("Could not auto-create database '%s': %s", db_name, exc)
    finally:
        tmp_engine.dispose()


def run_db_migrations():
    """Safely check and add any missing columns for backward-compatible evolution."""
    with app.app_context():
        try:
            _ensure_mysql_database()
            db.create_all()
            insp = inspect(db.engine)
            is_mysql = db.engine.dialect.name == 'mysql'
            order_tbl = '`order`' if is_mysql else '"order"'
            user_tbl = '`user`' if is_mysql else '"user"'

            # user table migrations
            if insp.has_table('user'):
                user_cols = [c['name'] for c in insp.get_columns('user')]
                if 'session_token' not in user_cols:
                    db.session.execute(text(f"ALTER TABLE {user_tbl} ADD COLUMN session_token VARCHAR(64)"))

            # product table migrations
            if insp.has_table('product'):
                prod_cols = [c['name'] for c in insp.get_columns('product')]
                if 'is_active' not in prod_cols:
                    db.session.execute(text("ALTER TABLE product ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1"))
                if 'unit' not in prod_cols:
                    db.session.execute(text("ALTER TABLE product ADD COLUMN unit VARCHAR(40) DEFAULT 'pack'"))

            # order_item table migrations
            if insp.has_table('order_item'):
                oi_cols = [c['name'] for c in insp.get_columns('order_item')]
                if 'product_name' not in oi_cols:
                    db.session.execute(text("ALTER TABLE order_item ADD COLUMN product_name VARCHAR(150)"))
                if 'product_sku' not in oi_cols:
                    db.session.execute(text("ALTER TABLE order_item ADD COLUMN product_sku VARCHAR(50)"))

            # order table migrations
            if insp.has_table('order'):
                order_cols = [c['name'] for c in insp.get_columns('order')]
                if 'subtotal' not in order_cols:
                    db.session.execute(text(f"ALTER TABLE {order_tbl} ADD COLUMN subtotal FLOAT DEFAULT 0.0"))
                if 'tax_amount' not in order_cols:
                    db.session.execute(text(f"ALTER TABLE {order_tbl} ADD COLUMN tax_amount FLOAT DEFAULT 0.0"))
                if 'access_token' not in order_cols:
                    db.session.execute(text(f"ALTER TABLE {order_tbl} ADD COLUMN access_token VARCHAR(64)"))

            # contact_query table migrations
            if insp.has_table('contact_query'):
                cq_cols = [c['name'] for c in insp.get_columns('contact_query')]
                if 'status' not in cq_cols:
                    db.session.execute(text("ALTER TABLE contact_query ADD COLUMN status VARCHAR(20) DEFAULT 'unread'"))

            db.session.commit()

            # Backfill legacy records if needed
            for u in User.query.filter(User.session_token == None).all():
                u.session_token = secrets.token_urlsafe(24)

            legacy_orders = Order.query.filter((Order.access_token == None) | (Order.subtotal == None)).all()
            for o in legacy_orders:
                if not o.access_token:
                    o.access_token = secrets.token_urlsafe(32)
                if o.subtotal is None or o.subtotal == 0.0:
                    o.subtotal = o.total_amount
                if o.tax_amount is None:
                    o.tax_amount = 0.0
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            app.logger.warning("Migration note: %s", exc)


DEFAULT_PRODUCTS = [
    {
        'sku': 'SUV-OIL-001',
        'name': 'Marachekku Coconut Oil (Cold-Pressed)',
        'category': 'Cold-Pressed Oils',
        'price': 320.0,
        'unit': '500 ml bottle',
        'stock': 50,
        'image_filename': 'suvai_coconut_oil.jpg',
        'description': 'Traditional wood-pressed (marachekku) virgin coconut oil extracted from sun-dried copra. Unrefined and cold-extracted, ideal for South Indian cooking and hair care.',
    },
    {
        'sku': 'SUV-OIL-002',
        'name': 'Nallennai: Wood-Pressed Sesame Oil',
        'category': 'Cold-Pressed Oils',
        'price': 380.0,
        'unit': '500 ml bottle',
        'stock': 40,
        'image_filename': '6f55f68f9c154099bdf4c31802ad20c4_watermarked_img_10471302348720793906.png',
        'description': 'Authentic Tamil nallennai (gingelly oil) pressed in a wooden chekku with palm jaggery. Rich aroma suited for tempering, pickles, and everyday cooking.',
    },
    {
        'sku': 'SUV-OIL-003',
        'name': 'Kadalai Ennai: Wood-Pressed Groundnut Oil',
        'category': 'Cold-Pressed Oils',
        'price': 280.0,
        'unit': '500 ml bottle',
        'stock': 55,
        'image_filename': 'f847e04e40e64c7ba00c4738a3464d08_watermarked_img_5010077263566739613.png',
        'description': 'Pure cold-pressed oil extracted from native red-skin groundnuts. Unbleached with natural nutty flavor for deep frying, roasting, and daily meals.',
    },
    {
        'sku': 'SUV-MIL-001',
        'name': 'Thinai: Unpolished Foxtail Millet',
        'category': 'Millets & Grains',
        'price': 110.0,
        'unit': '1 kg pack',
        'stock': 80,
        'image_filename': 'suvai_foxtail_millet.jpg',
        'description': 'Naturally grown unpolished foxtail millet (thinai) retaining natural fiber and minerals. Ideal for pongal, dosa batter, upma, and khichdi.',
    },
    {
        'sku': 'SUV-MIL-002',
        'name': 'Kambu: Pearl Millet (Bajra)',
        'category': 'Millets & Grains',
        'price': 95.0,
        'unit': '1 kg pack',
        'stock': 70,
        'image_filename': 'suvai_pearl_millet.jpg',
        'description': 'Rainfed Tamil Nadu pearl millet (kambu) dried naturally on farm yards. Suited for traditional kambu koozh, dosai, and flatbreads.',
    },
    {
        'sku': 'SUV-GRN-001',
        'name': 'Mappillai Samba: Heritage Red Rice',
        'category': 'Millets & Grains',
        'price': 145.0,
        'unit': '1 kg pack',
        'stock': 60,
        'image_filename': 'suvai_mappillai_samba.jpg',
        'description': 'Traditional Tamil heirloom red rice grown without synthetic pesticides. Unpolished grain with hearty texture for sadam, biryani, and pongal.',
    },
    {
        'sku': 'SUV-GRN-002',
        'name': 'Karuppu Kavuni: Heritage Black Rice',
        'category': 'Millets & Grains',
        'price': 180.0,
        'unit': '1 kg pack',
        'stock': 35,
        'image_filename': 'suvai_black_rice.jpg',
        'description': 'Whole-grain heritage black rice prized in Tamil cuisine for sweet payasam, kanji, and steamed rice bowls.',
    },
    {
        'sku': 'SUV-HON-001',
        'name': 'Wild Forest Honey (Raw & Unfiltered)',
        'category': 'Honey & Sweeteners',
        'price': 480.0,
        'unit': '500 g glass jar',
        'stock': 30,
        'image_filename': '7f8887bf2a5541dda4a1f8b9002d7f05_watermarked_img_10510290087628539434.png',
        'description': 'Raw multi-floral honey gathered sustainably from Western Ghats forest flora. Unheated and unfiltered with natural floral aroma.',
    },
    {
        'sku': 'SUV-SWT-001',
        'name': 'Karupatti: Traditional Palm Jaggery',
        'category': 'Honey & Sweeteners',
        'price': 220.0,
        'unit': '500 g block',
        'stock': 45,
        'image_filename': '3433512b3465499ab058683097944ef1_KArupatti-2.webp',
        'description': 'Slow-simmered palmyra palm jaggery (karupatti) crafted in small rural batches with zero chemical clarifiers. Rich flavor for coffee and sweets.',
    },
    {
        'sku': 'SUV-SWT-002',
        'name': 'Nattu Sakkarai: Country Cane Sugar',
        'category': 'Honey & Sweeteners',
        'price': 90.0,
        'unit': '1 kg pack',
        'stock': 65,
        'image_filename': 'eb5db2450a60434394ef6a9a7a331f32_watermarked_img_9475368164268811452.png',
        'description': 'Unrefined brown country sugar made from naturally grown sugarcane juice with no sulphur or bleaching agents.',
    },
    {
        'sku': 'SUV-SPC-001',
        'name': 'Salem Manjal: Stone-Ground Turmeric Powder',
        'category': 'Spices & Masalas',
        'price': 165.0,
        'unit': '250 g pack',
        'stock': 85,
        'image_filename': 'ea18c5ca645c4f7d964c8fb205643c2d_turmeric-feature.jpg',
        'description': 'Sun-cured Salem turmeric fingers stone-ground at low temperature for vibrant golden color and rich natural aroma.',
    },
    {
        'sku': 'SUV-SPC-002',
        'name': 'Kuzhambhu Milagai: Sambar Chilli Powder',
        'category': 'Spices & Masalas',
        'price': 140.0,
        'unit': '250 g pack',
        'stock': 60,
        'image_filename': 'suvai_chilli_powder.jpg',
        'description': 'Sun-dried native chilli varieties milled cleanly for balanced heat and rich color in sambar, kuzhambhu, and rasam.',
    },
    {
        'sku': 'SUV-SPC-003',
        'name': 'Karuveppilai Podi: Curry Leaf Powder',
        'category': 'Spices & Masalas',
        'price': 120.0,
        'unit': '200 g jar',
        'stock': 50,
        'image_filename': '24205552ccbd4f0bad2d2ffa2dfad730_watermarked_img_12698136362199622442.png',
        'description': 'Fragrant shade-dried curry leaves slow-roasted with lentils and spices. Ready to mix with hot rice, ghee, idli, or dosa.',
    },
    {
        'sku': 'SUV-GHE-001',
        'name': 'A2 Desi Cow Ghee (Bilona Method)',
        'category': 'Dairy & Ghee',
        'price': 890.0,
        'unit': '500 ml glass jar',
        'stock': 20,
        'image_filename': 'suvai_a2_ghee.jpg',
        'description': 'Small-batch bilona ghee hand-churned from cultured curd of pasture-grazed native cows. Golden danedar texture and rich aroma.',
    },
    {
        'sku': 'SUV-DAL-001',
        'name': 'Kollu: Whole Horse Gram',
        'category': 'Pulses & Lentils',
        'price': 130.0,
        'unit': '1 kg pack',
        'stock': 55,
        'image_filename': 'suvai_horse_gram.jpg',
        'description': 'Dryland-grown native horse gram (kollu) suited for traditional South Indian rasam, kollu podi, and sundal.',
    },
    {
        'sku': 'SUV-DAL-002',
        'name': 'Ulundhu: Whole Black Urad Dal',
        'category': 'Pulses & Lentils',
        'price': 160.0,
        'unit': '1 kg pack',
        'stock': 50,
        'image_filename': 'suvai_urad_dal.jpg',
        'description': 'Unpolished whole black urad dal (karuppu ulundhu) prized for fluffy idli/dosa batter and traditional ulundhu kali.',
    },
    {
        'sku': 'SUV-HLT-001',
        'name': 'Sukku Malli Coffee: Dry Ginger Herbal Mix',
        'category': 'Health Foods',
        'price': 195.0,
        'unit': '200 g pack',
        'stock': 40,
        'image_filename': 'fb72d9d9f3024da3b54b3278417a7d04_sukku_malli_coffee_under_2mb.jpg',
        'description': 'Soothing caffeine-free Tamil blend of roasted coriander seeds (malli), dry ginger (sukku), pepper, and palm jaggery.',
    },
    {
        'sku': 'SUV-CRP-001',
        'name': 'Handmade Coconut Oil Herbal Soap',
        'category': 'Other',
        'price': 140.0,
        'unit': '100 g bar',
        'stock': 45,
        'image_filename': 'a2fa4caaf8b247f4b36305f1e804013e_watermarked_img_6784096735440008853.png',
        'description': 'Cold-process handmade bath bar crafted with marachekku coconut oil and gentle natural botanicals.',
    },
]

DEFAULT_GALLERY = [
    ('gallery_paddy_fields.jpg', 'Golden Paddy Fields in Tamil Nadu Delta Region', 'Farming'),
    ('gallery_wood_press.jpg', 'Traditional Marachekku (Wooden Oil Press) at Work', 'Process'),
    ('gallery_bee_keeping.jpg', 'Natural Honeycomb & Wild Bee Keeping', 'Nature'),
    ('gallery_organic_harvest.jpg', 'Seasonal Produce Harvest from Partner Farms', 'Harvest'),
    ('gallery_native_cows.jpg', 'Native Kangayam Cows Grazing on Open Pastures', 'Livestock'),
    ('gallery_soil_prep.jpg', 'Planting Seedlings in Living Compost Soil', 'Process'),
    ('gallery_millet_drying.jpg', 'Sun-Drying of Native Millets in Village Courtyard', 'Process'),
    ('gallery_spices_harvest.jpg', 'Freshly Harvested Spices: Turmeric & Chillies', 'Harvest'),
    ('931ff8c06a1845afbf2c81badc1e4d47_images_1.jpg', 'Partner Farmers Tending Field Crops in Tamil Nadu', 'Farming'),
    ('e491f7ab79f745d89e503c67e801661e_images.jpg', 'Sunlit Paddy Fields Bordered by Farm Groves', 'Farming'),
]


def seed_default_catalog(force=False):
    """Populate initial catalog/gallery if empty, and sync commit 9560c7a media onto matching SKUs."""
    legacy_image_swaps = {
        'SUV-OIL-002': 'suvai_sesame_oil.jpg',
        'SUV-OIL-003': 'suvai_groundnut_oil.jpg',
        'SUV-HON-001': 'suvai_wild_honey.jpg',
        'SUV-SWT-001': 'suvai_palm_jaggery.jpg',
        'SUV-SWT-002': 'suvai_country_sugar.jpg',
        'SUV-SPC-001': 'suvai_turmeric.jpg',
        'SUV-SPC-003': 'suvai_curry_leaf_powder.jpg',
        'SUV-HLT-001': 'suvai_herbal_coffee.jpg',
    }
    with app.app_context():
        inserted_products = 0
        updated_products = 0
        empty_products = Product.query.count() == 0
        for item in DEFAULT_PRODUCTS:
            img_path = os.path.join(app.config['UPLOAD_FOLDER'], item['image_filename'])
            existing = Product.query.filter_by(sku=item['sku']).first()
            if existing:
                if (
                    os.path.exists(img_path)
                    and (
                        existing.image_filename in (None, '', legacy_image_swaps.get(item['sku']))
                        or not os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], existing.image_filename))
                    )
                ):
                    existing.image_filename = item['image_filename']
                    existing.name = item['name']
                    updated_products += 1
                continue
            if force or empty_products or item['sku'] == 'SUV-CRP-001':
                prod = Product(
                    sku=item['sku'],
                    name=item['name'],
                    description=item['description'],
                    price=item['price'],
                    unit=item['unit'],
                    category=item['category'],
                    stock=item['stock'],
                    image_filename=item['image_filename'] if os.path.exists(img_path) else None,
                    is_active=True,
                )
                db.session.add(prod)
                inserted_products += 1

        inserted_gallery = 0
        empty_gallery = GalleryItem.query.count() == 0
        for filename, caption, category in DEFAULT_GALLERY:
            if GalleryItem.query.filter_by(filename=filename).first():
                continue
            if (force or empty_gallery or filename in ('931ff8c06a1845afbf2c81badc1e4d47_images_1.jpg', 'e491f7ab79f745d89e503c67e801661e_images.jpg')) and os.path.exists(os.path.join(app.config['GALLERY_FOLDER'], filename)):
                db.session.add(GalleryItem(filename=filename, caption=caption, category=category))
                inserted_gallery += 1

        if inserted_products or updated_products or inserted_gallery:
            db.session.commit()
        return inserted_products, inserted_gallery


def init_app():
    """Run database migrations, initial admin setup, and default storefront seeding."""
    run_db_migrations()
    create_admin()
    if os.environ.get('SKIP_DEFAULT_SEED', '').strip() != '1':
        seed_default_catalog(force=False)


@app.cli.command('seed-catalog')
def seed_catalog_cli():
    """Insert missing default products and gallery items cleanly."""
    prods, gals = seed_default_catalog(force=True)
    click.echo(f"Seeded {prods} product(s) and {gals} gallery item(s).")


@app.cli.command('create-admin')
@click.option('--username', prompt=True)
@click.option('--email', prompt=True)
@click.option('--password', prompt=True, hide_input=True, confirmation_prompt=True)
def create_admin_cli(username, email, password):
    """Create an administrator account securely via CLI."""
    username = username.strip()
    email = email.strip().lower()
    if not username or len(username) > 150:
        raise click.ClickException("Username must be 1-150 characters.")
    if not is_valid_email(email):
        raise click.ClickException("Invalid email address.")
    pw_err = validate_password(password)
    if pw_err:
        raise click.ClickException(pw_err)
    if User.query.filter((User.username == username) | (func.lower(User.email) == email)).first():
        raise click.ClickException("A user with that username or email already exists.")

    hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
    admin = User(
        username=username,
        email=email,
        password=hashed_pw,
        role='admin',
        session_token=secrets.token_urlsafe(24),
    )
    db.session.add(admin)
    db.session.commit()
    click.echo(f"Admin account '{username}' created.")


@app.context_processor
def inject_admin_stats():
    pending_orders = 0
    unread_queries = 0
    if current_user.is_authenticated and current_user.role == 'admin':
        try:
            pending_orders = Order.query.filter_by(status='pending').count()
            unread_queries = ContactQuery.query.filter_by(status='unread').count()
        except Exception:
            pass

    cart = session.get('cart') if isinstance(session.get('cart'), list) else []
    cart_item_count = 0
    for item in cart:
        if isinstance(item, dict):
            try:
                qty = int(item.get('quantity', 0))
                if qty > 0:
                    cart_item_count += qty
            except (ValueError, TypeError):
                pass

    return {
        'pending_orders_count': pending_orders,
        'unread_queries_count': unread_queries,
        'cart_item_count': cart_item_count,
        'current_year': datetime.now(timezone.utc).year,
    }


# ---------------------------- Health Check ----------------------------

@app.route('/health')
def health_check():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({'status': 'ok'}), 200
    except Exception:
        app.logger.exception("Health check database failure")
        return jsonify({'status': 'error'}), 503


# ---------------------------- Public Routes ----------------------------

@app.route('/')
def home():
    featured_products = Product.query.filter_by(is_active=True).order_by(Product.created_at.desc()).limit(3).all()
    return render_template('index.html', featured_products=featured_products)


@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/contact', methods=['GET', 'POST'])
@rate_limit(limit=10, window_seconds=900)
def contact():
    form_data = {}
    if request.method == 'POST':
        form_data = request.form
        name = (request.form.get('name') or '').strip()
        email = (request.form.get('email') or '').strip().lower()
        message = (request.form.get('message') or '').strip()

        if not (name and email and message):
            flash('Please fill in all fields.', 'error')
        elif len(name) > 100 or len(message) > 5000 or not is_valid_email(email) or len(email) > 100:
            flash('Please provide valid contact details within allowed lengths.', 'error')
        else:
            new_query = ContactQuery(name=name, email=email, message=message, status='unread')
            db.session.add(new_query)
            db.session.commit()
            flash('Your message has been sent! We will contact you soon.', 'success')
            return redirect(url_for('contact'))

    return render_template('contact.html', form_data=form_data)


@app.route('/gallery')
def gallery():
    gallery_items = GalleryItem.query.order_by(GalleryItem.created_at.desc()).all()
    categories = sorted(set(item.category for item in gallery_items if item.category))
    return render_template('gallery.html', gallery_items=gallery_items, categories=categories)


@app.route('/natural-farming')
def natural_farming():
    return render_template('natural-farming.html')


@app.route('/farmers')
def farmers():
    approved_farmers = Farmer.query.filter_by(status='approved').all()
    return render_template('farmers.html', farmers=approved_farmers)


@app.route('/partners')
def partners():
    approved_partners = Partner.query.filter_by(status='approved').all()
    return render_template('partners.html', partners=approved_partners)


@app.route('/products')
def products():
    search_query = (request.args.get('search') or request.args.get('q') or '').strip()[:100]
    selected_category = (request.args.get('category') or '').strip()[:50]

    query = Product.query.filter_by(is_active=True)
    if search_query:
        search_filter = f"%{escape_like(search_query)}%"
        query = query.filter(
            (Product.name.ilike(search_filter, escape='\\')) |
            (Product.description.ilike(search_filter, escape='\\')) |
            (Product.category.ilike(search_filter, escape='\\')) |
            (Product.sku.ilike(search_filter, escape='\\'))
        )
    if selected_category:
        query = query.filter(func.lower(Product.category) == selected_category.lower())

    products_list = query.order_by(Product.created_at.desc()).all()
    categories = sorted(
        c for (c,) in db.session.query(Product.category)
        .filter(Product.is_active == True, Product.category.isnot(None))
        .distinct()
        .all()
        if c
    )

    return render_template(
        'products.html',
        products=products_list,
        search_query=search_query,
        selected_category=selected_category,
        categories=categories
    )


@app.route('/products/<int:product_id>')
def product_detail(product_id):
    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
    related_products = (
        Product.query.filter(
            Product.is_active == True,
            Product.id != product.id,
            Product.category == product.category,
        )
        .order_by(Product.created_at.desc())
        .limit(3)
        .all()
    )
    return render_template('product-detail.html', product=product, related_products=related_products)


@app.route('/favicon.ico')
def favicon():
    return send_from_directory(
        os.path.join(app.root_path, 'static', 'images'),
        'favicon.png',
        mimetype='image/png',
    )


@app.route('/terms')
def terms():
    return render_template('legal.html', policy_type='terms')


@app.route('/privacy')
def privacy():
    return render_template('legal.html', policy_type='privacy')


# ---------------------------- Cart Routes ----------------------------

@app.route('/cart')
def view_cart():
    if 'cart' not in session or not isinstance(session['cart'], list):
        session['cart'] = []

    cart_items = session['cart']
    valid_cart = []
    for item in cart_items:
        if not isinstance(item, dict) or 'id' not in item:
            continue
        try:
            qty = int(item.get('quantity', 0))
        except (ValueError, TypeError):
            continue
        if qty <= 0:
            continue
        prod = Product.query.filter_by(id=item['id'], is_active=True).first()
        if prod:
            item_copy = dict(item)
            item_copy['quantity'] = qty
            item_copy['price'] = float(prod.price)
            item_copy['name'] = prod.name
            item_copy['unit'] = prod.unit or 'pack'
            item_copy['image'] = prod.image_filename
            item_copy['stock'] = prod.stock
            valid_cart.append(item_copy)

    session['cart'] = valid_cart
    session.modified = True

    subtotal = round(sum(item['price'] * item['quantity'] for item in valid_cart), 2)
    tax_amount = round(subtotal * 0.18, 2)
    total_price = round(subtotal + tax_amount, 2)
    return render_template('cart.html', cart_items=valid_cart, total=subtotal, tax=tax_amount, grand_total=total_price)


def _cart_return_redirect(product_id):
    return_to = (request.form.get('return_to') or '').strip()
    if return_to == 'detail':
        return redirect(url_for('product_detail', product_id=product_id))
    if return_to == 'home':
        return redirect(url_for('home'))
    search_val = (request.form.get('search') or '').strip()[:100]
    category_val = (request.form.get('category') or '').strip()[:50]
    params = {}
    if search_val:
        params['search'] = search_val
    if category_val:
        params['category'] = category_val
    return redirect(url_for('products', **params))


@app.route('/add-to-cart/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()

    if product.stock <= 0:
        flash(f'Sorry, {product.name} is currently out of stock.', 'error')
        return _cart_return_redirect(product.id)

    try:
        add_qty = int(request.form.get('quantity', 1))
    except (ValueError, TypeError):
        add_qty = 1
    if add_qty < 1:
        flash('Quantity must be at least 1.', 'error')
        return _cart_return_redirect(product.id)

    if 'cart' not in session or not isinstance(session['cart'], list):
        session['cart'] = []

    cart = session['cart']
    found = False
    for item in cart:
        if isinstance(item, dict) and item.get('id') == product.id:
            new_qty = item.get('quantity', 0) + add_qty
            if new_qty > product.stock:
                flash(f'Cannot add more of {product.name}. Only {product.stock} left in stock.', 'error')
                return _cart_return_redirect(product.id)
            item['quantity'] = new_qty
            found = True
            break

    if not found:
        if add_qty > product.stock:
            flash(f'Cannot add {add_qty} of {product.name}. Only {product.stock} left in stock.', 'error')
            return _cart_return_redirect(product.id)
        cart.append({
            'id': product.id,
            'name': product.name,
            'price': float(product.price),
            'unit': product.unit or 'pack',
            'image': product.image_filename,
            'quantity': add_qty
        })

    session.modified = True
    flash(f'{product.name} added to cart!', 'success')
    return _cart_return_redirect(product.id)


@app.route('/remove-from-cart/<int:product_id>', methods=['POST'])
def remove_from_cart(product_id):
    if 'cart' in session and isinstance(session['cart'], list):
        session['cart'] = [item for item in session['cart'] if isinstance(item, dict) and item.get('id') != product_id]
        session.modified = True
        flash('Item removed from cart', 'success')
    return redirect(url_for('view_cart'))


@app.route('/update-cart/<int:product_id>/<action>', methods=['POST'])
def update_cart(product_id, action):
    if action not in ('increase', 'decrease'):
        abort(400, description="Invalid cart action.")

    if 'cart' in session and isinstance(session['cart'], list):
        product = Product.query.filter_by(id=product_id, is_active=True).first()
        for item in session['cart']:
            if isinstance(item, dict) and item.get('id') == product_id:
                if action == 'increase':
                    if not product:
                        session['cart'] = [i for i in session['cart'] if i.get('id') != product_id]
                        flash('That product is no longer available.', 'error')
                    elif item.get('quantity', 0) + 1 > product.stock:
                        flash(f'Cannot increase. Only {product.stock} items available in stock.', 'error')
                    else:
                        item['quantity'] = item.get('quantity', 0) + 1
                elif action == 'decrease':
                    item['quantity'] = item.get('quantity', 0) - 1
                    if item['quantity'] < 1:
                        session['cart'] = [i for i in session['cart'] if i.get('id') != product_id]
                break
        session.modified = True
    return redirect(url_for('view_cart'))


# ---------------------------- User & Checkout Routes ----------------------------

@app.route('/profile')
@login_required
def profile():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    return render_template('user-profile.html', user=current_user, orders=orders)


@app.route('/reorder/<int:order_id>', methods=['POST'])
@login_required
def reorder(order_id):
    order = db.get_or_404(Order, order_id)
    if order.user_id != current_user.id and current_user.role != 'admin':
        abort(403)

    if 'cart' not in session or not isinstance(session['cart'], list):
        session['cart'] = []

    cart = session['cart']
    added = 0
    skipped = []
    for order_item in order.items:
        prod = Product.query.filter_by(id=order_item.product_id, is_active=True).first()
        if not prod or prod.stock <= 0:
            skipped.append(order_item.display_name)
            continue
        existing = next((c for c in cart if isinstance(c, dict) and c.get('id') == prod.id), None)
        current_qty = existing.get('quantity', 0) if existing else 0
        target_qty = min(prod.stock, current_qty + order_item.quantity)
        if target_qty <= current_qty:
            skipped.append(prod.name)
            continue
        if existing:
            existing['quantity'] = target_qty
        else:
            cart.append({
                'id': prod.id,
                'name': prod.name,
                'price': float(prod.price),
                'unit': prod.unit or 'pack',
                'image': prod.image_filename,
                'quantity': target_qty,
            })
        added += 1

    session.modified = True
    if added:
        flash(f'Added {added} item(s) from Order #{order.id} to your cart.', 'success')
    if skipped:
        flash(f'Unavailable or at stock limit: {", ".join(skipped)}.', 'error')
    return redirect(url_for('view_cart'))


@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    if 'cart' not in session or not session['cart']:
        flash('Your cart is empty', 'error')
        return redirect(url_for('products'))

    verified_items = []
    for item in session['cart']:
        if not isinstance(item, dict) or 'id' not in item:
            flash("Invalid item in cart. Please review your cart.", 'error')
            return redirect(url_for('view_cart'))
        prod = Product.query.filter_by(id=item['id'], is_active=True).first()
        if not prod:
            flash(f"Item '{item.get('name', 'Unknown')}' is no longer available. Please update your cart.", 'error')
            return redirect(url_for('view_cart'))
        try:
            qty = int(item.get('quantity', 0))
        except (ValueError, TypeError):
            qty = 0
        if qty <= 0:
            flash(f"Invalid quantity for '{prod.name}'.", 'error')
            return redirect(url_for('view_cart'))
        if qty > prod.stock:
            flash(f"Sorry, '{prod.name}' only has {prod.stock} in stock. Please adjust your cart.", 'error')
            return redirect(url_for('view_cart'))
        verified_items.append((prod, qty))

    subtotal = round(sum(p.price * qty for p, qty in verified_items), 2)
    tax_amount = round(subtotal * 0.18, 2)
    total_amount = round(subtotal + tax_amount, 2)

    if request.method == 'POST':
        full_name = (request.form.get('full_name') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        shipping_address = (request.form.get('shipping_address') or '').strip()
        city = (request.form.get('city') or '').strip()
        pin_code = (request.form.get('pin_code') or '').strip()
        payment_method = (request.form.get('payment_method') or 'cod').strip().lower()
        notes = (request.form.get('notes') or '').strip()

        if not (full_name and phone and shipping_address and city and pin_code):
            flash('Please fill in all required shipping fields.', 'error')
            return render_template('checkout.html', cart_items=session['cart'], total=subtotal, tax=tax_amount, grand_total=total_amount, form_data=request.form)

        if (
            len(full_name) > 150
            or len(phone) > 20
            or len(shipping_address) > 1000
            or len(city) > 100
            or len(pin_code) > 20
            or len(notes) > 1000
        ):
            flash('One or more shipping fields exceed allowed lengths.', 'error')
            return render_template('checkout.html', cart_items=session['cart'], total=subtotal, tax=tax_amount, grand_total=total_amount, form_data=request.form)

        if payment_method not in VALID_PAYMENT_METHODS:
            flash('Invalid payment method selected.', 'error')
            return render_template('checkout.html', cart_items=session['cart'], total=subtotal, tax=tax_amount, grand_total=total_amount, form_data=request.form)

        user_id = current_user.id if current_user.is_authenticated else None
        access_token = secrets.token_urlsafe(32)

        try:
            # Atomic conditional stock deduction to prevent overselling under concurrency
            for prod, qty in verified_items:
                updated_rows = (
                    db.session.query(Product)
                    .filter(
                        Product.id == prod.id,
                        Product.is_active == True,
                        Product.stock >= qty,
                    )
                    .update({Product.stock: Product.stock - qty}, synchronize_session=False)
                )
                if updated_rows == 0:
                    db.session.rollback()
                    current_prod = db.session.get(Product, prod.id)
                    remaining = current_prod.stock if current_prod else 0
                    flash(f"Stock changed for '{prod.name}'. Only {remaining} remaining.", 'error')
                    return redirect(url_for('view_cart'))

            new_order = Order(
                user_id=user_id,
                customer_name=full_name,
                phone=phone,
                shipping_address=shipping_address,
                city=city,
                pin_code=pin_code,
                payment_method=payment_method.upper(),
                subtotal=subtotal,
                tax_amount=tax_amount,
                total_amount=total_amount,
                status='pending',
                notes=notes,
                access_token=access_token
            )
            db.session.add(new_order)
            db.session.flush()

            for prod, qty in verified_items:
                order_item = OrderItem(
                    order_id=new_order.id,
                    product_id=prod.id,
                    product_name=prod.name,
                    product_sku=prod.sku,
                    quantity=qty,
                    price=float(prod.price)
                )
                db.session.add(order_item)

            db.session.commit()

            # Store guest order token inside signed session rather than leaking in redirect URL
            guest_tokens = session.get('guest_order_tokens')
            if not isinstance(guest_tokens, dict):
                guest_tokens = {}
            guest_tokens[str(new_order.id)] = access_token
            session['guest_order_tokens'] = guest_tokens

            session.pop('cart', None)
            session.modified = True

            flash('Order placed successfully! Thank you for shopping with Suvai Organics.', 'success')
            return redirect(url_for('order_confirmation', order_id=new_order.id))
        except Exception:
            db.session.rollback()
            app.logger.exception("Error occurred while placing order")
            flash('An error occurred while placing your order. Please try again.', 'error')
            return redirect(url_for('view_cart'))

    return render_template('checkout.html', cart_items=session['cart'], total=subtotal, tax=tax_amount, grand_total=total_amount, form_data={})


@app.route('/order-confirmation/<int:order_id>')
def order_confirmation(order_id):
    order = db.get_or_404(Order, order_id)

    # Authorization verification to prevent IDOR / PII leakage
    is_admin = current_user.is_authenticated and current_user.role == 'admin'
    is_owner = current_user.is_authenticated and order.user_id == current_user.id
    token = request.args.get('token')
    session_tokens = session.get('guest_order_tokens', {})
    session_token = session_tokens.get(str(order.id)) if isinstance(session_tokens, dict) else None

    has_token = False
    if token and order.access_token and hmac.compare_digest(token, order.access_token):
        has_token = True
    elif session_token and order.access_token and hmac.compare_digest(session_token, order.access_token):
        has_token = True

    if not (is_admin or is_owner or has_token):
        abort(403)

    return render_template('order-confirmation.html', order=order)


# ---------------------------- Admin Dashboard & Orders ----------------------------

@app.route('/admin')
@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        flash('Access denied. Admin only.', 'error')
        return redirect(url_for('home'))

    completed_statuses = ['delivered', 'completed']
    stats = {
        'product_count': Product.query.filter_by(is_active=True).count(),
        'farmer_count': Farmer.query.filter_by(status='approved').count(),
        'pending_farmers': Farmer.query.filter_by(status='pending').count(),
        'pending_partners': Partner.query.filter_by(status='pending').count(),
        'pending_orders': Order.query.filter_by(status='pending').count(),
        'completed_orders': Order.query.filter(Order.status.in_(completed_statuses)).count(),
        'total_revenue': db.session.query(db.func.sum(Order.total_amount)).filter(Order.status.in_(completed_statuses)).scalar() or 0.0
    }

    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()
    return render_template('admin-dashboard.html', stats=stats, recent_orders=recent_orders)


@app.route('/orders-manage')
@login_required
def orders_manage():
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    status_filter = request.args.get('status', '').strip().lower()
    query = Order.query
    if status_filter:
        if status_filter == 'delivered':
            query = query.filter(Order.status.in_(['delivered', 'completed']))
        elif status_filter in ['pending', 'processing', 'shipped', 'cancelled', 'completed']:
            query = query.filter_by(status=status_filter)
        else:
            status_filter = ''

    orders = query.order_by(Order.created_at.desc()).all()
    return render_template('orders-manage.html', orders=orders, status_filter=status_filter)


@app.route('/admin/update-order-status/<int:order_id>', methods=['POST'])
@login_required
def update_order_status(order_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    status = (request.form.get('status') or '').strip().lower()
    if status not in VALID_ORDER_STATUSES:
        flash('Invalid order status.', 'error')
        return redirect(url_for('admin_order_details', order_id=order_id))

    order = db.get_or_404(Order, order_id)
    old_status = order.status

    try:
        # Atomic stock restoration or re-deduction on order cancellation transitions
        if old_status != 'cancelled' and status == 'cancelled':
            for item in order.items:
                if item.product_id:
                    db.session.query(Product).filter(
                        Product.id == item.product_id,
                        Product.is_active == True,
                    ).update({Product.stock: Product.stock + item.quantity}, synchronize_session=False)
        elif old_status == 'cancelled' and status != 'cancelled':
            for item in order.items:
                if item.product_id:
                    prod = db.session.get(Product, item.product_id)
                    if prod and prod.is_active:
                        updated = db.session.query(Product).filter(
                            Product.id == item.product_id,
                            Product.is_active == True,
                            Product.stock >= item.quantity,
                        ).update({Product.stock: Product.stock - item.quantity}, synchronize_session=False)
                        if updated == 0:
                            db.session.rollback()
                            flash(f'Insufficient stock for "{prod.name}" to reopen this cancelled order.', 'error')
                            return redirect(url_for('admin_order_details', order_id=order.id))

        order.status = status
        db.session.commit()
        flash(f'Order status updated to {status.capitalize()}', 'success')
    except Exception:
        db.session.rollback()
        app.logger.exception("Failed to update order status for order %s", order_id)
        flash('Could not update order status due to a database error.', 'error')

    return redirect(url_for('admin_order_details', order_id=order.id))


@app.route('/admin/order/<int:order_id>')
@login_required
def admin_order_details(order_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    order = db.get_or_404(Order, order_id)
    return render_template('admin-order-details.html', order=order)


# ---------------------------- Auth Routes ----------------------------

@app.route('/login', methods=['GET', 'POST'])
@rate_limit(limit=10, window_seconds=300)
def customer_login():
    if current_user.is_authenticated:
        if current_user.role == 'admin':
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('home'))

    if request.method == 'POST':
        email_or_username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''

        if not email_or_username or len(email_or_username) > 150 or len(password.encode('utf-8')) > 128:
            flash('Login Unsuccessful. Please check your details.', 'error')
            return render_template('customer-login.html')

        user = User.query.filter(
            (User.username == email_or_username) |
            (func.lower(User.email) == email_or_username.lower())
        ).first()

        if user and bcrypt.check_password_hash(user.password, password):
            rotate_login_session(user)
            flash('Logged in successfully!', 'success')
            if user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('home'))
        else:
            flash('Login Unsuccessful. Please check your details.', 'error')

    return render_template('customer-login.html')


@app.route('/admin-login', methods=['GET', 'POST'])
@rate_limit(limit=5, window_seconds=300)
def admin_login():
    if current_user.is_authenticated and current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))

    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''

        if not username or len(username) > 150 or len(password.encode('utf-8')) > 128:
            flash('Invalid admin credentials', 'error')
            return render_template('admin-login.html')

        user = User.query.filter_by(username=username).first()
        if user and user.role == 'admin' and bcrypt.check_password_hash(user.password, password):
            rotate_login_session(user)
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid admin credentials', 'error')

    return render_template('admin-login.html')


@app.route('/logout')
def customer_logout():
    logout_user()
    session.clear()
    flash('You have been logged out successfully.', 'success')
    response = redirect(url_for('home'))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


@app.route('/admin-logout')
def admin_logout():
    logout_user()
    session.clear()
    flash('You have been logged out.', 'info')
    response = redirect(url_for('admin_login'))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


@app.after_request
def add_security_headers(response):
    # Cache static assets (CSS, images, favicon) for 7 days; prevent caching on authenticated/sensitive HTML routes
    sensitive_endpoints = {'checkout', 'order_confirmation', 'customer_login', 'admin_login', 'reset_password', 'forgot_password'}
    if request.endpoint in {'static', 'favicon'}:
        response.headers['Cache-Control'] = 'public, max-age=604800'
        response.headers.pop('Pragma', None)
        response.headers.pop('Expires', None)
    elif current_user.is_authenticated or request.endpoint in sensitive_endpoints:
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate, private'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'

    # Suppress Referer leakage on token-authenticated confirmation pages
    if request.endpoint in {'order_confirmation', 'reset_password'}:
        response.headers['Referrer-Policy'] = 'no-referrer'
    else:
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')

    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    response.headers.setdefault('Permissions-Policy', 'geolocation=(), microphone=(), camera=()')
    response.headers.setdefault(
        'Content-Security-Policy',
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
        "font-src 'self' https://cdnjs.cloudflare.com https://fonts.gstatic.com data:; "
        "img-src 'self' data: https:; "
        "connect-src 'self'; "
        "frame-ancestors 'self'; "
        "base-uri 'self'; "
        "form-action 'self';"
    )
    if request.is_secure or app.config.get('SESSION_COOKIE_SECURE'):
        response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
    return response


# ---------------------------- Password Reset ----------------------------

@app.route('/forgot-password', methods=['GET', 'POST'])
@rate_limit(limit=5, window_seconds=900)
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for('home'))

    if request.method == 'POST':
        email = (request.form.get('email') or '').strip().lower()
        user = None
        if is_valid_email(email):
            user = User.query.filter(func.lower(User.email) == email).first()

        if user:
            token = secrets.token_urlsafe(32)
            expires_at = _utcnow() + timedelta(hours=1)

            # Invalidate any existing unused tokens for this user
            PasswordResetToken.query.filter_by(user_id=user.id, used=False).update({'used': True})
            db.session.commit()

            reset_token = PasswordResetToken(user_id=user.id, token=token, expires_at=expires_at)
            db.session.add(reset_token)
            db.session.commit()

            reset_link = url_for('reset_password', token=token, _external=True)
            try:
                send_password_reset_email(user.email, reset_link)
            except Exception:
                app.logger.exception("Failed to send password reset email")

        # Generic message prevents email enumeration attacks
        flash('If an account with that email exists, password reset instructions have been sent.', 'info')
        return redirect(url_for('forgot_password'))

    return render_template('forgot-password.html')


@app.route('/reset-password/<token>', methods=['GET', 'POST'])
@rate_limit(limit=5, window_seconds=900)
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for('home'))

    reset_token = PasswordResetToken.query.filter_by(token=token, used=False).first()

    if not reset_token or reset_token.expires_at < _utcnow():
        flash('Invalid or expired reset link. Please request a new one.', 'error')
        return redirect(url_for('forgot_password'))

    if request.method == 'POST':
        password = request.form.get('password') or ''
        confirm_password = request.form.get('confirm_password') or ''

        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('reset_password', token=token))

        pw_err = validate_password(password)
        if pw_err:
            flash(pw_err, 'error')
            return redirect(url_for('reset_password', token=token))

        user = reset_token.user
        user.password = bcrypt.generate_password_hash(password).decode('utf-8')
        # Rotate session_token to invalidate any existing active sessions for this user
        user.session_token = secrets.token_urlsafe(24)
        reset_token.used = True
        PasswordResetToken.query.filter_by(user_id=user.id, used=False).update({'used': True})
        db.session.commit()

        flash('Your password has been reset successfully! You can now login.', 'success')
        if user.role == 'admin':
            return redirect(url_for('admin_login'))
        return redirect(url_for('customer_login'))

    return render_template('reset-password.html', token=token)


# ---------------------------- Registration Routes ----------------------------

@app.route('/register')
def register_main():
    return render_template('registration.html')


@app.route('/register-customer', methods=['GET', 'POST'])
@rate_limit(limit=10, window_seconds=900)
def register_customer():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        email = (request.form.get('email') or '').strip().lower()
        password = request.form.get('password') or ''
        confirm_password = request.form.get('confirm_password') or ''

        if not (username and email and password):
            flash('All fields are required.', 'error')
            return redirect(url_for('register_customer'))

        if len(username) < 3 or len(username) > 150:
            flash('Username must be between 3 and 150 characters.', 'error')
            return redirect(url_for('register_customer'))

        if not is_valid_email(email):
            flash('Please enter a valid email address.', 'error')
            return redirect(url_for('register_customer'))

        if password != confirm_password:
            flash('Passwords do not match!', 'error')
            return redirect(url_for('register_customer'))

        pw_err = validate_password(password)
        if pw_err:
            flash(pw_err, 'error')
            return redirect(url_for('register_customer'))

        if User.query.filter((User.username == username) | (func.lower(User.email) == email)).first():
            flash('Username or Email already exists.', 'error')
            return redirect(url_for('register_customer'))

        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        user = User(
            username=username,
            email=email,
            password=hashed_password,
            role='customer',
            session_token=secrets.token_urlsafe(24),
        )
        db.session.add(user)
        db.session.commit()
        flash('Account created! You can now login.', 'success')
        return redirect(url_for('customer_login'))

    return render_template('register-customer.html')


@app.route('/register-farmer', methods=['GET', 'POST'])
@rate_limit(limit=10, window_seconds=900)
def register_farmer():
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        location = (request.form.get('location') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        crops = (request.form.get('crops') or '').strip()

        if not (name and location and phone):
            flash('Name, Location, and Phone are required.', 'error')
            return redirect(url_for('register_farmer'))

        if len(name) > 150 or len(location) > 150 or len(phone) > 20 or len(crops) > 200:
            flash('One or more fields exceed allowed lengths.', 'error')
            return redirect(url_for('register_farmer'))

        new_farmer = Farmer(name=name, location=location, phone=phone, crops=crops, status='pending')
        db.session.add(new_farmer)
        db.session.commit()

        flash('Registration submitted! We will contact you soon.', 'success')
        return redirect(url_for('register_main'))

    return render_template('register-farmer.html')


@app.route('/register-partner', methods=['GET', 'POST'])
@rate_limit(limit=10, window_seconds=900)
def register_partner():
    if request.method == 'POST':
        business_name = (request.form.get('business_name') or '').strip()
        contact_person = (request.form.get('contact_person') or '').strip()
        email = (request.form.get('email') or '').strip().lower()
        phone = (request.form.get('phone') or '').strip()
        partner_type = (request.form.get('type') or '').strip()

        if not (business_name and contact_person and email and phone):
            flash('All business contact fields are required.', 'error')
            return redirect(url_for('register_partner'))

        if (
            len(business_name) > 150
            or len(contact_person) > 150
            or len(phone) > 20
            or len(partner_type) > 50
            or not is_valid_email(email)
        ):
            flash('Please provide valid business contact details.', 'error')
            return redirect(url_for('register_partner'))

        new_partner = Partner(
            business_name=business_name,
            contact_person=contact_person,
            email=email,
            phone=phone,
            type=partner_type,
            status='pending'
        )
        db.session.add(new_partner)
        db.session.commit()

        flash('Partner registration submitted! We will contact you soon.', 'success')
        return redirect(url_for('register_main'))

    return render_template('register-partner.html')


# ---------------------------- Admin Management Routes ----------------------------

@app.route('/products/upload', methods=['GET', 'POST'])
@login_required
def products_upload():
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    if request.method == 'POST':
        try:
            fields = parse_product_form(request.form)
        except ValueError as ve:
            flash(f'Validation error: {ve}', 'error')
            return redirect(url_for('products_upload'))

        existing_product = Product.query.filter_by(sku=fields['sku'], is_active=True).first()
        if existing_product:
            flash(f'A product with SKU "{fields["sku"]}" already exists.', 'error')
            return redirect(url_for('products_upload'))

        image_file = request.files.get('image')
        image_filename = None
        if image_file and image_file.filename:
            try:
                image_filename = validate_and_save_image(image_file, app.config['UPLOAD_FOLDER'])
            except ValueError as ve:
                flash(str(ve), 'error')
                return redirect(url_for('products_upload'))

        new_product = Product(
            sku=fields['sku'],
            name=fields['name'],
            description=fields['description'],
            price=fields['price'],
            unit=fields['unit'],
            category=fields['category'],
            stock=fields['stock'],
            image_filename=image_filename,
            is_active=True
        )
        try:
            db.session.add(new_product)
            db.session.commit()
            flash('Product added successfully!', 'success')
            return redirect(url_for('products_upload'))
        except Exception:
            db.session.rollback()
            app.logger.exception("Database error adding product")
            flash('A database error occurred while adding the product.', 'error')
            return redirect(url_for('products_upload'))

    products_list = Product.query.filter_by(is_active=True).order_by(Product.created_at.desc()).all()
    return render_template('products-upload.html', products=products_list)


@app.route('/products/edit/<int:product_id>', methods=['GET', 'POST'])
@login_required
def product_edit(product_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()

    if request.method == 'POST':
        try:
            fields = parse_product_form(request.form)
        except ValueError as ve:
            flash(f'Validation error: {ve}', 'error')
            return render_template('product-edit.html', product=product)

        if fields['sku'] != product.sku:
            existing = Product.query.filter(
                Product.sku == fields['sku'],
                Product.id != product.id,
                Product.is_active == True,
            ).first()
            if existing:
                flash(f'A product with SKU "{fields["sku"]}" already exists.', 'error')
                return render_template('product-edit.html', product=product)

        image_file = request.files.get('image')
        if image_file and image_file.filename:
            try:
                product.image_filename = validate_and_save_image(image_file, app.config['UPLOAD_FOLDER'])
            except ValueError as ve:
                flash(str(ve), 'error')
                return render_template('product-edit.html', product=product)

        product.sku = fields['sku']
        product.name = fields['name']
        product.description = fields['description']
        product.price = fields['price']
        product.unit = fields['unit']
        product.category = fields['category']
        product.stock = fields['stock']

        try:
            db.session.commit()
            flash('Product updated successfully!', 'success')
            return redirect(url_for('products_upload'))
        except Exception:
            db.session.rollback()
            app.logger.exception("Database error updating product %s", product_id)
            flash('A database error occurred while updating the product.', 'error')
            return render_template('product-edit.html', product=product)

    return render_template('product-edit.html', product=product)


@app.route('/products/delete/<int:product_id>', methods=['POST'])
@login_required
def delete_product(product_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    product = db.get_or_404(Product, product_id)
    # Soft delete preserves order history integrity
    product.is_active = False
    db.session.commit()
    flash(f'Product "{product.name}" removed from the store.', 'success')
    return redirect(url_for('products_upload'))


@app.route('/gallery-manage', methods=['GET', 'POST'])
@login_required
def gallery_manage():
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    if request.method == 'POST':
        image_file = request.files.get('image')
        caption = (request.form.get('caption') or '').strip()[:200]
        category = (request.form.get('category') or 'Uncategorized').strip()[:50]

        try:
            unique_filename = validate_and_save_image(image_file, app.config['GALLERY_FOLDER'])
        except ValueError as ve:
            flash(str(ve), 'error')
            return redirect(url_for('gallery_manage'))

        if unique_filename:
            new_item = GalleryItem(filename=unique_filename, caption=caption, category=category)
            db.session.add(new_item)
            db.session.commit()
            flash('Gallery Image Uploaded', 'success')
            return redirect(url_for('gallery_manage'))
        else:
            flash('Please select a valid image file.', 'error')

    gallery_items = GalleryItem.query.order_by(GalleryItem.created_at.desc()).all()
    return render_template('gallery-manage.html', gallery_items=gallery_items)


@app.route('/gallery-manage/delete/<int:item_id>', methods=['POST'])
@login_required
def delete_gallery_item_route(item_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))

    item = db.get_or_404(GalleryItem, item_id)
    gallery_root = os.path.realpath(app.config['GALLERY_FOLDER'])
    target_path = os.path.realpath(os.path.join(gallery_root, item.filename))
    if target_path.startswith(gallery_root + os.sep):
        try:
            os.remove(target_path)
        except OSError:
            pass

    db.session.delete(item)
    db.session.commit()
    flash('Gallery item deleted', 'success')
    return redirect(url_for('gallery_manage'))


@app.route('/farmers-manage')
@login_required
def farmers_manage():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    farmers_list = Farmer.query.all()
    return render_template('farmers-manage.html', farmers=farmers_list)


@app.route('/approve-farmer/<int:farmer_id>', methods=['POST'])
@login_required
def approve_farmer(farmer_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    farmer = db.get_or_404(Farmer, farmer_id)
    farmer.status = 'approved'
    db.session.commit()
    flash(f'Farmer "{farmer.name}" approved successfully!', 'success')
    return redirect(url_for('farmers_manage'))


@app.route('/reject-farmer/<int:farmer_id>', methods=['POST'])
@login_required
def reject_farmer(farmer_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    farmer = db.get_or_404(Farmer, farmer_id)
    farmer.status = 'rejected'
    db.session.commit()
    flash(f'Farmer "{farmer.name}" rejected.', 'info')
    return redirect(url_for('farmers_manage'))


@app.route('/partners-manage')
@login_required
def partners_manage():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    partners_list = Partner.query.all()
    return render_template('partners-manage.html', partners=partners_list)


@app.route('/approve-partner/<int:partner_id>', methods=['POST'])
@login_required
def approve_partner(partner_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    partner = db.get_or_404(Partner, partner_id)
    partner.status = 'approved'
    db.session.commit()
    flash(f'Partner "{partner.business_name}" approved successfully!', 'success')
    return redirect(url_for('partners_manage'))


@app.route('/reject-partner/<int:partner_id>', methods=['POST'])
@login_required
def reject_partner(partner_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    partner = db.get_or_404(Partner, partner_id)
    partner.status = 'rejected'
    db.session.commit()
    flash(f'Partner "{partner.business_name}" status updated to rejected.', 'info')
    return redirect(url_for('partners_manage'))


@app.route('/delete-partner/<int:partner_id>', methods=['POST'])
@login_required
def delete_partner(partner_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    partner = db.get_or_404(Partner, partner_id)
    db.session.delete(partner)
    db.session.commit()
    flash('Partner deleted.', 'success')
    return redirect(url_for('partners_manage'))


@app.route('/admin/contact-queries')
@app.route('/contact-manage')
@login_required
def contact_queries_manage():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    queries = ContactQuery.query.order_by(ContactQuery.created_at.desc()).all()
    return render_template('contact-manage.html', queries=queries)


@app.route('/admin/contact-queries/<int:query_id>/<action>', methods=['POST'])
@login_required
def contact_query_action(query_id, action):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    query = db.get_or_404(ContactQuery, query_id)
    if action == 'mark-read':
        query.status = 'read'
        db.session.commit()
        flash('Inquiry marked as read.', 'success')
    elif action == 'mark-resolved':
        query.status = 'resolved'
        db.session.commit()
        flash('Inquiry marked as resolved.', 'success')
    elif action == 'delete':
        db.session.delete(query)
        db.session.commit()
        flash('Inquiry deleted.', 'success')
    else:
        flash('Invalid action.', 'error')
    return redirect(url_for('contact_queries_manage'))


# ---------------------------- Static & Error Handlers ----------------------------

def _render_error(status_code, title, message):
    try:
        return render_template('error.html', status_code=status_code, title=title, message=message), status_code
    except Exception:
        return f"<h1>{status_code} - {title}</h1><p>{message}</p>", status_code


@app.errorhandler(400)
def bad_request(e):
    return _render_error(400, 'Bad Request', 'Your request could not be processed. Please refresh and try again.')


@app.errorhandler(403)
def forbidden(e):
    return _render_error(403, 'Access Denied', 'You do not have permission to access this resource.')


@app.errorhandler(404)
def not_found(e):
    return _render_error(404, 'Page Not Found', 'The page you requested could not be found.')


@app.errorhandler(413)
def file_too_large(e):
    flash('Uploaded file is too large. Maximum allowed size is 2MB.', 'error')
    return redirect(url_for('home')), 413


@app.errorhandler(429)
def too_many_requests(e):
    return _render_error(429, 'Too Many Requests', 'Too many attempts detected. Please wait a few minutes and try again.')


@app.errorhandler(500)
def internal_error(e):
    db.session.rollback()
    app.logger.exception("Unhandled internal server error")
    return _render_error(500, 'Server Error', 'An unexpected error occurred. Please try again later.')


@app.route('/static/<path:filename>')
def custom_static(filename):
    return send_from_directory(os.path.join(basedir, 'static'), filename)


if __name__ == '__main__':
    init_app()
    debug_mode = _env_bool('FLASK_DEBUG', default=False)
    host = os.environ.get('FLASK_HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', '5000'))
    app.run(debug=debug_mode, host=host, port=port)
