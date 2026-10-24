import os
import uuid
import secrets
import hmac
from datetime import datetime, timedelta
from flask import (
    Flask, render_template, request, redirect, url_for,
    send_from_directory, session, flash, abort, jsonify
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, login_required, logout_user, current_user
)
from flask_bcrypt import Bcrypt
from werkzeug.utils import secure_filename
from sqlalchemy import text, inspect

# ---------------------------- Config ----------------------------
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'supersecretkey_suvai_organics_2026')

# Database Config - Test DB, MySQL, or SQLite
basedir = os.path.abspath(os.path.dirname(__file__))
TEST_DATABASE_URI = os.environ.get('TEST_DATABASE_URI')
MYSQL_URI = os.environ.get('MYSQL_URI')
if TEST_DATABASE_URI:
    app.config['SQLALCHEMY_DATABASE_URI'] = TEST_DATABASE_URI
    from sqlalchemy.pool import NullPool
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'poolclass': NullPool}
    print("[*] Using Test Database:", TEST_DATABASE_URI)
elif MYSQL_URI:
    app.config['SQLALCHEMY_DATABASE_URI'] = MYSQL_URI
    print("[*] Using MySQL Database")
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'data', 'suvai.db')
    print("[*] Using SQLite Database (set MYSQL_URI for MySQL)")

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# File Upload Config
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['GALLERY_FOLDER'] = os.path.join('static', 'uploads', 'gallery')
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024  # 2MB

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
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    price = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    stock = db.Column(db.Integer, default=0)
    image_filename = db.Column(db.String(200), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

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
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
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
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Farmer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    location = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    crops = db.Column(db.String(200), nullable=True) # Comma separated
    status = db.Column(db.String(20), default='pending') # pending, approved, rejected
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Partner(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_name = db.Column(db.String(150), nullable=False)
    contact_person = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    type = db.Column(db.String(50), nullable=True) # Retailer, Distributor, etc.
    status = db.Column(db.String(20), default='pending') # pending, approved, rejected
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ContactQuery(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='unread') # unread, read, resolved
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class PasswordResetToken(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    token = db.Column(db.String(100), unique=True, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    used = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', backref='reset_tokens')

# ---------------------------- Helpers & Migrations ----------------------------

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def create_admin():
    with app.app_context():
        admin = User.query.filter_by(username='Admin@suvai_organics').first()
        if not admin:
            hashed_pw = bcrypt.generate_password_hash('suvai_1209').decode('utf-8')
            new_admin = User(username='Admin@suvai_organics', email='admin@suvai.com', password=hashed_pw, role='admin')
            db.session.add(new_admin)
            db.session.commit()
            print("Admin account created.")

def run_db_migrations():
    """Safely check and add any missing columns for backward-compatible evolution."""
    with app.app_context():
        try:
            db.create_all()
            insp = inspect(db.engine)
            
            # product table migrations
            if insp.has_table('product'):
                prod_cols = [c['name'] for c in insp.get_columns('product')]
                if 'is_active' not in prod_cols:
                    db.session.execute(text("ALTER TABLE product ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1"))
                    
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
                    db.session.execute(text("ALTER TABLE [order] ADD COLUMN subtotal FLOAT DEFAULT 0.0"))
                if 'tax_amount' not in order_cols:
                    db.session.execute(text("ALTER TABLE [order] ADD COLUMN tax_amount FLOAT DEFAULT 0.0"))
                if 'access_token' not in order_cols:
                    db.session.execute(text("ALTER TABLE [order] ADD COLUMN access_token VARCHAR(64)"))
                    
            # contact_query table migrations
            if insp.has_table('contact_query'):
                cq_cols = [c['name'] for c in insp.get_columns('contact_query')]
                if 'status' not in cq_cols:
                    db.session.execute(text("ALTER TABLE contact_query ADD COLUMN status VARCHAR(20) DEFAULT 'unread'"))
                    
            db.session.commit()
            
            # Backfill legacy records if needed
            legacy_orders = Order.query.filter((Order.access_token == None) | (Order.subtotal == None)).all()
            for o in legacy_orders:
                if not o.access_token:
                    o.access_token = secrets.token_urlsafe(32)
                if o.subtotal is None or o.subtotal == 0.0:
                    o.subtotal = o.total_amount
                if o.tax_amount is None:
                    o.tax_amount = 0.0
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"Migration note: {e}")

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
    return {
        'pending_orders_count': pending_orders,
        'unread_queries_count': unread_queries
    }

# ---------------------------- Public Routes ----------------------------

@app.route('/')
def home():
    featured_products = Product.query.filter_by(is_active=True).order_by(Product.created_at.desc()).limit(3).all()
    return render_template('index.html', featured_products=featured_products)

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        email = (request.form.get('email') or '').strip()
        message = (request.form.get('message') or '').strip()
        
        if name and email and message:
            new_query = ContactQuery(name=name, email=email, message=message, status='unread')
            db.session.add(new_query)
            db.session.commit()
            flash('Your message has been sent! We will contact you soon.', 'success')
            return redirect(url_for('contact'))
        else:
            flash('Please fill in all fields.', 'error')
            
    return render_template('contact.html')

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
    search_query = (request.args.get('search') or request.args.get('q') or '').strip()
    selected_category = (request.args.get('category') or '').strip()
    
    query = Product.query.filter_by(is_active=True)
    if search_query:
        search_filter = f"%{search_query}%"
        query = query.filter(
            (Product.name.ilike(search_filter)) |
            (Product.description.ilike(search_filter)) |
            (Product.category.ilike(search_filter)) |
            (Product.sku.ilike(search_filter))
        )
    if selected_category:
        query = query.filter(Product.category.ilike(selected_category))
        
    products_list = query.order_by(Product.created_at.desc()).all()
    categories = sorted(set(p.category for p in Product.query.filter_by(is_active=True).all() if p.category))
    
    return render_template(
        'products.html',
        products=products_list,
        search_query=search_query,
        selected_category=selected_category,
        categories=categories
    )

# ---------------------------- Cart Routes ----------------------------

@app.route('/cart')
def view_cart():
    if 'cart' not in session:
        session['cart'] = []
    
    cart_items = session['cart']
    # Sync unit prices and verify products exist
    valid_cart = []
    for item in cart_items:
        prod = Product.query.filter_by(id=item['id'], is_active=True).first()
        if prod:
            item['price'] = float(prod.price)
            item['name'] = prod.name
            item['image'] = prod.image_filename
            item['stock'] = prod.stock
            valid_cart.append(item)
    session['cart'] = valid_cart
    session.modified = True
    
    subtotal = round(sum(item['price'] * item['quantity'] for item in valid_cart), 2)
    tax_amount = round(subtotal * 0.18, 2)
    total_price = round(subtotal + tax_amount, 2)
    return render_template('cart.html', cart_items=valid_cart, total=subtotal, tax=tax_amount, grand_total=total_price)

@app.route('/add-to-cart/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
    
    if product.stock <= 0:
        flash(f'Sorry, {product.name} is currently out of stock.', 'error')
        return redirect(url_for('products'))
        
    if 'cart' not in session:
        session['cart'] = []
    
    cart = session['cart']
    found = False
    for item in cart:
        if item['id'] == product.id:
            if item['quantity'] + 1 > product.stock:
                flash(f'Cannot add more of {product.name}. Only {product.stock} left in stock.', 'error')
                return redirect(url_for('products'))
            item['quantity'] += 1
            found = True
            break
            
    if not found:
        cart.append({
            'id': product.id,
            'name': product.name,
            'price': float(product.price),
            'image': product.image_filename,
            'quantity': 1
        })
    
    session.modified = True
    flash(f'{product.name} added to cart!', 'success')
    return redirect(url_for('products'))

@app.route('/remove-from-cart/<int:product_id>')
def remove_from_cart(product_id):
    if 'cart' in session:
        session['cart'] = [item for item in session['cart'] if item['id'] != product_id]
        session.modified = True
        flash('Item removed from cart', 'success')
    return redirect(url_for('view_cart'))

@app.route('/update-cart/<int:product_id>/<action>')
def update_cart(product_id, action):
    if 'cart' in session:
        product = Product.query.filter_by(id=product_id, is_active=True).first()
        for item in session['cart']:
            if item['id'] == product_id:
                if action == 'increase':
                    if product and item['quantity'] + 1 > product.stock:
                        flash(f'Cannot increase. Only {product.stock} items available in stock.', 'error')
                    else:
                        item['quantity'] += 1
                elif action == 'decrease':
                    item['quantity'] -= 1
                    if item['quantity'] < 1:
                        session['cart'] = [i for i in session['cart'] if i['id'] != product_id]
                break
        session.modified = True
    return redirect(url_for('view_cart'))

# ---------------------------- User & Checkout Routes ----------------------------

@app.route('/profile')
@login_required
def profile():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    return render_template('user-profile.html', user=current_user, orders=orders)

@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    if 'cart' not in session or not session['cart']:
        flash('Your cart is empty', 'error')
        return redirect(url_for('products'))
        
    verified_items = []
    for item in session['cart']:
        prod = Product.query.filter_by(id=item['id'], is_active=True).first()
        if not prod:
            flash(f"Item '{item['name']}' is no longer available. Please update your cart.", 'error')
            return redirect(url_for('view_cart'))
        if item['quantity'] <= 0:
            flash(f"Invalid quantity for '{item['name']}'.", 'error')
            return redirect(url_for('view_cart'))
        if item['quantity'] > prod.stock:
            flash(f"Sorry, '{prod.name}' only has {prod.stock} in stock. Please adjust your cart.", 'error')
            return redirect(url_for('view_cart'))
        verified_items.append((prod, item['quantity']))
        
    subtotal = round(sum(p.price * qty for p, qty in verified_items), 2)
    tax_amount = round(subtotal * 0.18, 2)
    total_amount = round(subtotal + tax_amount, 2)
    
    if request.method == 'POST':
        full_name = (request.form.get('full_name') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        shipping_address = (request.form.get('shipping_address') or '').strip()
        city = (request.form.get('city') or '').strip()
        pin_code = (request.form.get('pin_code') or '').strip()
        payment_method = (request.form.get('payment_method') or 'COD').strip()
        notes = (request.form.get('notes') or '').strip()
        
        if not (full_name and phone and shipping_address and city and pin_code):
            flash('Please fill in all required shipping fields.', 'error')
            return render_template('checkout.html', cart_items=session['cart'], total=subtotal)
            
        user_id = current_user.id if current_user.is_authenticated else None
        access_token = secrets.token_urlsafe(32)
        
        try:
            # Atomic stock verification and deduction
            for prod, qty in verified_items:
                if prod.stock < qty:
                    db.session.rollback()
                    flash(f"Stock changed for '{prod.name}'. Only {prod.stock} remaining.", 'error')
                    return redirect(url_for('view_cart'))
                prod.stock -= qty
                
            new_order = Order(
                user_id=user_id,
                customer_name=full_name,
                phone=phone,
                shipping_address=shipping_address,
                city=city,
                pin_code=pin_code,
                payment_method=payment_method,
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
            
            # Store guest token in session
            if 'guest_order_tokens' not in session:
                session['guest_order_tokens'] = {}
            session['guest_order_tokens'][str(new_order.id)] = access_token
            
            session.pop('cart', None)
            session.modified = True
            
            flash('Order placed successfully! Thank you for shopping with Suvai Organics.', 'success')
            return redirect(url_for('order_confirmation', order_id=new_order.id, token=access_token))
        except Exception as e:
            db.session.rollback()
            flash(f'An error occurred while placing your order: {str(e)}', 'error')
            return redirect(url_for('view_cart'))
        
    return render_template('checkout.html', cart_items=session['cart'], total=subtotal)

@app.route('/order-confirmation/<int:order_id>')
def order_confirmation(order_id):
    order = Order.query.get_or_404(order_id)
    
    # Authorization verification to prevent IDOR / PII leakage
    is_admin = current_user.is_authenticated and current_user.role == 'admin'
    is_owner = current_user.is_authenticated and order.user_id == current_user.id
    token = request.args.get('token')
    has_token = False
    if token and order.access_token and hmac.compare_digest(token, order.access_token):
        has_token = True
    elif session.get('guest_order_tokens', {}).get(str(order.id)) == order.access_token:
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
    valid_statuses = ['pending', 'processing', 'shipped', 'delivered', 'completed', 'cancelled']
    if status not in valid_statuses:
        flash('Invalid order status.', 'error')
        return redirect(url_for('admin_order_details', order_id=order_id))
        
    order = Order.query.get_or_404(order_id)
    old_status = order.status
    
    # Stock restoration on order cancellation
    if old_status != 'cancelled' and status == 'cancelled':
        for item in order.items:
            if item.product and item.product.is_active:
                item.product.stock += item.quantity
    elif old_status == 'cancelled' and status != 'cancelled':
        # Re-deduct if un-cancelled
        for item in order.items:
            if item.product and item.product.is_active:
                item.product.stock = max(0, item.product.stock - item.quantity)
                
    order.status = status
    db.session.commit()
    flash(f'Order status updated to {status.capitalize()}', 'success')
    return redirect(url_for('admin_order_details', order_id=order.id))

@app.route('/admin/order/<int:order_id>')
@login_required
def admin_order_details(order_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    order = Order.query.get_or_404(order_id)
    return render_template('admin-order-details.html', order=order)

# ---------------------------- Auth Routes ----------------------------

@app.route('/login', methods=['GET', 'POST'])
def customer_login():
    if current_user.is_authenticated:
        if current_user.role == 'admin':
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('home'))

    if request.method == 'POST':
        email_or_username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''
        
        user = User.query.filter((User.username == email_or_username) | (User.email == email_or_username)).first()
        
        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user)
            flash('Logged in successfully!', 'success')
            if user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('home'))
        else:
            flash('Login Unsuccessful. Please check your details.', 'error')

    return render_template('customer-login.html')

@app.route('/admin-login', methods=['GET', 'POST'])
def admin_login():
    if current_user.is_authenticated and current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
        
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''
        
        user = User.query.filter_by(username=username).first()
        if user and user.role == 'admin' and bcrypt.check_password_hash(user.password, password):
            login_user(user)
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
def add_header(response):
    if current_user.is_authenticated:
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate, private'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response

# ---------------------------- Password Reset ----------------------------

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        email = (request.form.get('email') or '').strip().lower()
        user = User.query.filter(User.email.ilike(email)).first()
        
        if user:
            token = secrets.token_urlsafe(32)
            expires_at = datetime.utcnow() + timedelta(hours=1)
            
            # Invalidate any existing unused tokens for this user
            PasswordResetToken.query.filter_by(user_id=user.id, used=False).update({'used': True})
            db.session.commit()
            
            reset_token = PasswordResetToken(user_id=user.id, token=token, expires_at=expires_at)
            db.session.add(reset_token)
            db.session.commit()
            
            reset_link = url_for('reset_password', token=token, _external=True)
            # Log securely for local development only - NEVER expose token in UI flash messages!
            app.logger.info(f"[DEV NOTICE] Password reset link for {user.email}: {reset_link}")
        
        # Generic message prevents email enumeration attacks
        flash('If an account with that email exists, password reset instructions have been sent.', 'info')
        return redirect(url_for('forgot_password'))
    
    return render_template('forgot-password.html')

@app.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    
    reset_token = PasswordResetToken.query.filter_by(token=token, used=False).first()
    
    if not reset_token or reset_token.expires_at < datetime.utcnow():
        flash('Invalid or expired reset link. Please request a new one.', 'error')
        return redirect(url_for('forgot_password'))
    
    if request.method == 'POST':
        password = request.form.get('password') or ''
        confirm_password = request.form.get('confirm_password') or ''
        
        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('reset_password', token=token))
        
        if len(password) < 6:
            flash('Password must be at least 6 characters long.', 'error')
            return redirect(url_for('reset_password', token=token))
        
        user = reset_token.user
        user.password = bcrypt.generate_password_hash(password).decode('utf-8')
        reset_token.used = True
        db.session.commit()
        
        flash('Your password has been reset successfully! You can now login.', 'success')
        return redirect(url_for('customer_login'))
    
    return render_template('reset-password.html', token=token)

# ---------------------------- Registration Routes ----------------------------

@app.route('/register')
def register_main():
    return render_template('registration.html')

@app.route('/register-customer', methods=['GET', 'POST'])
def register_customer():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        email = (request.form.get('email') or '').strip().lower()
        password = request.form.get('password') or ''
        confirm_password = request.form.get('confirm_password') or ''
        
        if not (username and email and password):
            flash('All fields are required.', 'error')
            return redirect(url_for('register_customer'))
            
        if password != confirm_password:
            flash('Passwords do not match!', 'error')
            return redirect(url_for('register_customer'))
            
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
            return redirect(url_for('register_customer'))
            
        if User.query.filter((User.username == username) | (User.email == email)).first():
            flash('Username or Email already exists.', 'error')
            return redirect(url_for('register_customer'))
            
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        user = User(username=username, email=email, password=hashed_password, role='customer')
        db.session.add(user)
        db.session.commit()
        flash('Account created! You can now login.', 'success')
        return redirect(url_for('customer_login'))
        
    return render_template('register-customer.html')

@app.route('/register-farmer', methods=['GET', 'POST'])
def register_farmer():
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        location = (request.form.get('location') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        crops = (request.form.get('crops') or '').strip()
        
        if not (name and location and phone):
            flash('Name, Location, and Phone are required.', 'error')
            return redirect(url_for('register_farmer'))
            
        new_farmer = Farmer(name=name, location=location, phone=phone, crops=crops, status='pending')
        db.session.add(new_farmer)
        db.session.commit()
        
        flash('Registration submitted! We will contact you soon.', 'success')
        return redirect(url_for('register_main'))
        
    return render_template('register-farmer.html')

@app.route('/register-partner', methods=['GET', 'POST'])
def register_partner():
    if request.method == 'POST':
        business_name = (request.form.get('business_name') or '').strip()
        contact_person = (request.form.get('contact_person') or '').strip()
        email = (request.form.get('email') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        partner_type = (request.form.get('type') or '').strip()
        
        if not (business_name and contact_person and email and phone):
            flash('All business contact fields are required.', 'error')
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
        sku = (request.form.get('sku') or '').strip()
        name = (request.form.get('name') or '').strip()
        description = (request.form.get('description') or '').strip()
        price_str = request.form.get('price')
        category = (request.form.get('category') or '').strip()
        stock_str = request.form.get('stock')
        image_file = request.files.get('image')
        
        if not sku or not name or not price_str or not category:
            flash('SKU, Name, Category, and Price are required.', 'error')
            return redirect(request.url)
            
        try:
            price = float(price_str)
            if price <= 0:
                raise ValueError("Price must be greater than zero.")
            stock = int(stock_str) if stock_str else 0
            if stock < 0:
                raise ValueError("Stock cannot be negative.")
        except ValueError as ve:
            flash(f'Validation error: {ve}', 'error')
            return redirect(request.url)
            
        # Check duplicate SKU among active products
        existing_product = Product.query.filter_by(sku=sku, is_active=True).first()
        if existing_product:
            flash(f'A product with SKU "{sku}" already exists.', 'error')
            return redirect(request.url)
            
        image_filename = None
        if image_file and image_file.filename != '':
            if allowed_file(image_file.filename):
                filename = secure_filename(image_file.filename)
                unique_filename = f"{uuid.uuid4().hex}_{filename}"
                image_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                image_file.save(image_path)
                image_filename = unique_filename
            else:
                flash('Invalid image format. Allowed formats: PNG, JPG, JPEG, GIF, WEBP.', 'error')
                return redirect(request.url)
        
        new_product = Product(
            sku=sku,
            name=name,
            description=description,
            price=price,
            category=category,
            stock=stock,
            image_filename=image_filename,
            is_active=True
        )
        try:
            db.session.add(new_product)
            db.session.commit()
            flash('Product added successfully!', 'success')
            return redirect(url_for('products_upload'))
        except Exception as e:
            db.session.rollback()
            flash(f'Database error adding product: {str(e)}', 'error')
            return redirect(request.url)
    
    products = Product.query.filter_by(is_active=True).order_by(Product.created_at.desc()).all()
    return render_template('products-upload.html', products=products)

@app.route('/products/edit/<int:product_id>', methods=['GET', 'POST'])
@login_required
def product_edit(product_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
        
    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
    
    if request.method == 'POST':
        sku = (request.form.get('sku') or '').strip()
        name = (request.form.get('name') or '').strip()
        description = (request.form.get('description') or '').strip()
        price_str = request.form.get('price')
        category = (request.form.get('category') or '').strip()
        stock_str = request.form.get('stock')
        image_file = request.files.get('image')
        
        if not sku or not name or not price_str or not category:
            flash('SKU, Name, Category, and Price are required.', 'error')
            return render_template('product-edit.html', product=product)
            
        try:
            price = float(price_str)
            if price <= 0:
                raise ValueError("Price must be greater than zero.")
            stock = int(stock_str) if stock_str else 0
            if stock < 0:
                raise ValueError("Stock cannot be negative.")
        except ValueError as ve:
            flash(f'Validation error: {ve}', 'error')
            return render_template('product-edit.html', product=product)
            
        # Check SKU uniqueness if changed
        if sku != product.sku:
            existing = Product.query.filter(Product.sku == sku, Product.id != product.id, Product.is_active == True).first()
            if existing:
                flash(f'A product with SKU "{sku}" already exists.', 'error')
                return render_template('product-edit.html', product=product)
                
        if image_file and image_file.filename != '':
            if allowed_file(image_file.filename):
                filename = secure_filename(image_file.filename)
                unique_filename = f"{uuid.uuid4().hex}_{filename}"
                image_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                image_file.save(image_path)
                product.image_filename = unique_filename
            else:
                flash('Invalid image format.', 'error')
                return render_template('product-edit.html', product=product)
                
        product.sku = sku
        product.name = name
        product.description = description
        product.price = price
        product.category = category
        product.stock = stock
        
        try:
            db.session.commit()
            flash('Product updated successfully!', 'success')
            return redirect(url_for('products_upload'))
        except Exception as e:
            db.session.rollback()
            flash(f'Database error updating product: {str(e)}', 'error')
            return render_template('product-edit.html', product=product)
            
    return render_template('product-edit.html', product=product)

@app.route('/products/delete/<int:product_id>', methods=['POST'])
@login_required
def delete_product(product_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
        
    product = Product.query.get_or_404(product_id)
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
        caption = (request.form.get('caption') or '').strip()
        category = (request.form.get('category') or 'Uncategorized').strip()
        
        if image_file and allowed_file(image_file.filename):
            filename = secure_filename(image_file.filename)
            unique_filename = f"{uuid.uuid4().hex}_{filename}"
            image_path = os.path.join(app.config['GALLERY_FOLDER'], unique_filename)
            image_file.save(image_path)
            
            new_item = GalleryItem(filename=unique_filename, caption=caption, category=category)
            db.session.add(new_item)
            db.session.commit()
            flash('Gallery Image Uploaded', 'success')
            return redirect(url_for('gallery_manage'))
        else:
            flash('Invalid image or file format', 'error')
            
    gallery_items = GalleryItem.query.order_by(GalleryItem.created_at.desc()).all()
    return render_template('gallery-manage.html', gallery_items=gallery_items)

@app.route('/gallery-manage/delete/<int:item_id>', methods=['POST'])
@login_required
def delete_gallery_item_route(item_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    
    item = GalleryItem.query.get_or_404(item_id)
    try:
        os.remove(os.path.join(app.config['GALLERY_FOLDER'], item.filename))
    except Exception:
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
    farmers = Farmer.query.all()
    return render_template('farmers-manage.html', farmers=farmers)

@app.route('/approve-farmer/<int:farmer_id>', methods=['POST'])
@login_required
def approve_farmer(farmer_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    farmer = Farmer.query.get_or_404(farmer_id)
    farmer.status = 'approved'
    db.session.commit()
    flash(f'Farmer "{farmer.name}" approved successfully!', 'success')
    return redirect(url_for('farmers_manage'))

@app.route('/reject-farmer/<int:farmer_id>', methods=['POST'])
@login_required
def reject_farmer(farmer_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    farmer = Farmer.query.get_or_404(farmer_id)
    farmer.status = 'rejected'
    db.session.commit()
    flash(f'Farmer "{farmer.name}" rejected.', 'info')
    return redirect(url_for('farmers_manage'))

@app.route('/partners-manage')
@login_required
def partners_manage():
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    partners = Partner.query.all()
    return render_template('partners-manage.html', partners=partners)

@app.route('/approve-partner/<int:partner_id>', methods=['POST'])
@login_required
def approve_partner(partner_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    partner = Partner.query.get_or_404(partner_id)
    partner.status = 'approved'
    db.session.commit()
    flash(f'Partner "{partner.business_name}" approved successfully!', 'success')
    return redirect(url_for('partners_manage'))

@app.route('/reject-partner/<int:partner_id>', methods=['POST'])
@login_required
def reject_partner(partner_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    partner = Partner.query.get_or_404(partner_id)
    partner.status = 'rejected'
    db.session.commit()
    flash(f'Partner "{partner.business_name}" status updated to rejected.', 'info')
    return redirect(url_for('partners_manage'))

@app.route('/delete-partner/<int:partner_id>', methods=['POST'])
@login_required
def delete_partner(partner_id):
    if current_user.role != 'admin':
        return redirect(url_for('home'))
    partner = Partner.query.get_or_404(partner_id)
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
    query = ContactQuery.query.get_or_404(query_id)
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

@app.errorhandler(413)
def file_too_large(e):
    flash('Uploaded file is too large. Maximum allowed size is 2MB.', 'error')
    return redirect(request.url or url_for('home')), 413

@app.route('/static/<path:filename>')
def custom_static(filename):
    return send_from_directory('static', filename)

if __name__ == '__main__':
    with app.app_context():
        run_db_migrations()
        create_admin()
    app.run(debug=True, host='0.0.0.0')