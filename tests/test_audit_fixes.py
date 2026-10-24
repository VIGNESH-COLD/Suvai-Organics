import os
import sys
import unittest
import secrets
from datetime import datetime, timedelta

# Ensure parent directory is on sys.path and set isolated test database URI
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, BASE_DIR)
TEST_DB_PATH = os.path.join(BASE_DIR, 'data', 'test_audit.db')
os.environ['TEST_DATABASE_URI'] = 'sqlite:///' + TEST_DB_PATH

# Import application and extensions
from sqlalchemy import text
from app import app, db, bcrypt, User, Product, Order, OrderItem, Farmer, Partner, ContactQuery, PasswordResetToken

class SuvaiOrganicsAuditTestSuite(unittest.TestCase):
    """
    Comprehensive Test Suite verifying all 18 functional, security, 
    and data consistency audit points using an isolated SQLite database.
    """

    @classmethod
    def setUpClass(cls):
        app.config['TESTING'] = True
        app.config['CSRF_ENABLED'] = False  # Enabled selectively in CSRF test cases
        app.config['SECRET_KEY'] = 'test-secret-key-suvai-2026'
        cls.client = app.test_client()

    @classmethod
    def tearDownClass(cls):
        if os.path.exists(TEST_DB_PATH):
            try:
                os.remove(TEST_DB_PATH)
            except Exception:
                pass

    def setUp(self):
        self.app_context = app.app_context()
        self.app_context.push()
        db.create_all()

        # Clean all tables before each test
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        try:
            db.session.execute(text("DELETE FROM sqlite_sequence"))
        except Exception:
            pass
        db.session.commit()

        # Seed Users with hashed passwords
        pw = bcrypt.generate_password_hash('password123').decode('utf-8')
        self.admin_user = User(
            username='Admin@suvai_organics',
            email='admin@suvai.com',
            password=pw,
            role='admin'
        )
        self.customer1 = User(
            username='customer_one',
            email='customer1@example.com',
            password=pw,
            role='customer'
        )
        self.customer2 = User(
            username='customer_two',
            email='customer2@example.com',
            password=pw,
            role='customer'
        )
        db.session.add_all([self.admin_user, self.customer1, self.customer2])
        db.session.commit()
        self.logout_user()

    def tearDown(self):
        self.logout_user()
        try:
            db.session.rollback()
        except Exception:
            pass
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def login_user(self, user):
        """Helper to simulate authentic logged-in session for test client."""
        self.logout_user()
        username = user.username
        if user.role == 'admin':
            self.client.post('/admin-login', data={'username': username, 'password': 'password123'}, follow_redirects=True)
        else:
            self.client.post('/login', data={'username': username, 'password': 'password123'}, follow_redirects=True)

    def logout_user(self):
        self.client.get('/logout', follow_redirects=True)

    # -------------------------------------------------------------------------
    # Test 1, 2, 3: Search and Category Filtering
    # -------------------------------------------------------------------------
    def test_01_product_search(self):
        """1. Product search returns matching products for both 'q' and 'search' params."""
        p1 = Product(sku='RICE01', name='Organic Basmati Rice', price=150.0, category='Grains', stock=10)
        p2 = Product(sku='OIL01', name='Cold Pressed Sesame Oil', price=250.0, category='Oils', stock=5)
        db.session.add_all([p1, p2])
        db.session.commit()

        # Test search with 'search' parameter
        resp_search = self.client.get('/products?search=Basmati')
        self.assertEqual(resp_search.status_code, 200)
        self.assertIn(b'Organic Basmati Rice', resp_search.data)
        self.assertNotIn(b'Sesame Oil', resp_search.data)

        # Test search with 'q' parameter (frontend / API backward compatibility)
        resp_q = self.client.get('/products?q=Sesame')
        self.assertEqual(resp_q.status_code, 200)
        self.assertIn(b'Cold Pressed Sesame Oil', resp_q.data)
        self.assertNotIn(b'Basmati Rice', resp_q.data)

    def test_02_product_category_filtering(self):
        """2. Category filters return only matching products."""
        p1 = Product(sku='HONEY01', name='Wild Forest Honey', price=300.0, category='Sweeteners', stock=8)
        p2 = Product(sku='MILLET01', name='Foxtail Millet', price=90.0, category='Millets', stock=20)
        db.session.add_all([p1, p2])
        db.session.commit()

        resp = self.client.get('/products?category=Millets')
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'Foxtail Millet', resp.data)
        self.assertNotIn(b'Wild Forest Honey', resp.data)

    def test_03_search_and_category_filtering_combined(self):
        """3. Search and category filtering work together cleanly."""
        p1 = Product(sku='M1', name='Pearl Millet Grain', price=80.0, category='Millets', stock=15)
        p2 = Product(sku='M2', name='Finger Millet Flour', price=85.0, category='Millets', stock=12)
        p3 = Product(sku='G1', name='Pearl Barley Grain', price=70.0, category='Grains', stock=10)
        db.session.add_all([p1, p2, p3])
        db.session.commit()

        # Filter by category 'Millets' AND query 'Pearl'
        resp = self.client.get('/products?category=Millets&search=Pearl')
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'Pearl Millet Grain', resp.data)
        self.assertNotIn(b'Finger Millet Flour', resp.data)
        self.assertNotIn(b'Pearl Barley Grain', resp.data)

    # -------------------------------------------------------------------------
    # Test 4, 5, 6, 7: Inventory, Checkout & Financial Consistency
    # -------------------------------------------------------------------------
    def test_04_valid_checkout_creates_order_and_deducts_stock(self):
        """4. Valid checkout creates a correct order and deducts stock atomically."""
        p = Product(sku='TURM01', name='Organic Turmeric Powder', price=100.0, category='Spices', stock=10)
        db.session.add(p)
        db.session.commit()

        # Add item to session cart
        with self.client.session_transaction() as sess:
            sess['cart'] = [{
                'id': p.id,
                'name': p.name,
                'price': p.price,
                'image': None,
                'quantity': 3
            }]

        post_data = {
            'full_name': 'Aarav Kumar',
            'phone': '9876543210',
            'shipping_address': '42 Green Valley Road',
            'city': 'Coimbatore',
            'pin_code': '641001',
            'payment_method': 'COD',
            'notes': 'Please ring the bell'
        }
        resp = self.client.post('/checkout', data=post_data, follow_redirects=False)
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/order-confirmation/', resp.headers['Location'])

        # Verify stock was deducted: 10 - 3 = 7
        refreshed_p = Product.query.get(p.id)
        self.assertEqual(refreshed_p.stock, 7)

        # Verify order in DB
        order = Order.query.first()
        self.assertIsNotNone(order)
        self.assertEqual(order.customer_name, 'Aarav Kumar')
        self.assertEqual(order.subtotal, 300.0)
        self.assertEqual(order.tax_amount, 54.0)  # 18% of 300
        self.assertEqual(order.total_amount, 354.0)

        # Verify order item snapshots
        self.assertEqual(len(order.items), 1)
        self.assertEqual(order.items[0].product_name, 'Organic Turmeric Powder')
        self.assertEqual(order.items[0].product_sku, 'TURM01')
        self.assertEqual(order.items[0].quantity, 3)
        self.assertEqual(order.items[0].price, 100.0)

    def test_05_invalid_quantities_and_insufficient_stock_rejected(self):
        """5. Invalid quantities and purchases exceeding available stock are rejected."""
        p = Product(sku='GHEE01', name='Desi Cow Ghee', price=600.0, category='Dairy', stock=2)
        db.session.add(p)
        db.session.commit()

        # Case A: Quantity exceeds stock
        with self.client.session_transaction() as sess:
            sess['cart'] = [{
                'id': p.id,
                'name': p.name,
                'price': p.price,
                'image': None,
                'quantity': 5  # requested 5, stock is 2
            }]

        resp = self.client.get('/checkout', follow_redirects=True)
        self.assertIn(b'only has 2 in stock', resp.data)

        # Case B: Zero or negative quantity
        with self.client.session_transaction() as sess:
            sess['cart'] = [{
                'id': p.id,
                'name': p.name,
                'price': p.price,
                'image': None,
                'quantity': 0
            }]

        resp_zero = self.client.get('/checkout', follow_redirects=True)
        self.assertIn(b'Invalid quantity', resp_zero.data)

        # Verify stock remained untouched at 2
        refreshed_p = Product.query.get(p.id)
        self.assertEqual(refreshed_p.stock, 2)

    def test_06_failed_checkout_rollback_prevents_partial_data(self):
        """6. Failed checkout transactions do not create partial orders or modify stock."""
        p = Product(sku='JAGG01', name='Palm Jaggery', price=120.0, category='Sweeteners', stock=10)
        db.session.add(p)
        db.session.commit()

        with self.client.session_transaction() as sess:
            sess['cart'] = [{
                'id': p.id,
                'name': p.name,
                'price': p.price,
                'image': None,
                'quantity': 2
            }]

        # Send POST with missing required fields to trigger validation failure
        resp = self.client.post('/checkout', data={
            'full_name': 'Incomplete User',
            'phone': '',  # missing phone
            'shipping_address': ''
        }, follow_redirects=True)

        self.assertIn(b'Please fill in all required shipping fields', resp.data)

        # Confirm no order was created and stock remained unchanged
        self.assertEqual(Order.query.count(), 0)
        refreshed_p = Product.query.get(p.id)
        self.assertEqual(refreshed_p.stock, 10)

    def test_07_tax_and_financial_consistency(self):
        """7. Order totals, 18% tax calculation, and confirmation breakdown are strictly consistent."""
        p1 = Product(sku='OIL02', name='Groundnut Oil', price=200.0, category='Oils', stock=10)
        p2 = Product(sku='SALT01', name='Rock Salt', price=50.0, category='Spices', stock=20)
        db.session.add_all([p1, p2])
        db.session.commit()

        # Subtotal: (200 * 2) + (50 * 1) = 450.00
        # GST (18%): 450 * 0.18 = 81.00
        # Total: 531.00
        with self.client.session_transaction() as sess:
            sess['cart'] = [
                {'id': p1.id, 'name': p1.name, 'price': p1.price, 'image': None, 'quantity': 2},
                {'id': p2.id, 'name': p2.name, 'price': p2.price, 'image': None, 'quantity': 1}
            ]

        post_data = {
            'full_name': 'Financial Test User',
            'phone': '9123456780',
            'shipping_address': '10 Finance Ave',
            'city': 'Chennai',
            'pin_code': '600001',
            'payment_method': 'Card'
        }
        resp = self.client.post('/checkout', data=post_data, follow_redirects=False)
        order = Order.query.first()
        self.assertEqual(order.subtotal, 450.00)
        self.assertEqual(order.tax_amount, 81.00)
        self.assertEqual(order.total_amount, 531.00)

        # Check confirmation page renders accurate values without double taxing
        conf_resp = self.client.get(f'/order-confirmation/{order.id}?token={order.access_token}')
        self.assertEqual(conf_resp.status_code, 200)
        self.assertIn(b'450.0', conf_resp.data)
        self.assertIn(b'81.0', conf_resp.data)
        self.assertIn(b'531.0', conf_resp.data)

    # -------------------------------------------------------------------------
    # Test 8, 9: Admin Order Status Filters and Dashboard Revenue
    # -------------------------------------------------------------------------
    def test_08_admin_order_status_filters(self):
        """8. Admin order status filters return matching records."""
        self.login_user(self.admin_user)

        o1 = Order(customer_name='Cust A', phone='1', shipping_address='A', city='C', pin_code='1',
                   payment_method='COD', total_amount=100.0, status='pending')
        o2 = Order(customer_name='Cust B', phone='2', shipping_address='B', city='C', pin_code='2',
                   payment_method='COD', total_amount=200.0, status='shipped')
        o3 = Order(customer_name='Cust C', phone='3', shipping_address='C', city='C', pin_code='3',
                   payment_method='COD', total_amount=300.0, status='delivered')
        o4 = Order(customer_name='Cust D', phone='4', shipping_address='D', city='C', pin_code='4',
                   payment_method='COD', total_amount=400.0, status='cancelled')
        db.session.add_all([o1, o2, o3, o4])
        db.session.commit()

        # Test Shipped filter
        resp_shipped = self.client.get('/orders-manage?status=shipped')
        self.assertEqual(resp_shipped.status_code, 200)
        self.assertIn(b'Cust B', resp_shipped.data)
        self.assertNotIn(b'Cust A', resp_shipped.data)
        self.assertNotIn(b'Cust C', resp_shipped.data)

        # Test Delivered filter
        resp_deliv = self.client.get('/orders-manage?status=delivered')
        self.assertEqual(resp_deliv.status_code, 200)
        self.assertIn(b'Cust C', resp_deliv.data)
        self.assertNotIn(b'Cust B', resp_deliv.data)

    def test_09_dashboard_revenue_and_counts(self):
        """9. Dashboard revenue and completed/delivered counts are correct and exclude cancelled orders."""
        self.login_user(self.admin_user)

        # Delivered order (revenue 500)
        o1 = Order(customer_name='Delivered Cust', phone='1', shipping_address='A', city='C', pin_code='1',
                   payment_method='COD', total_amount=500.0, status='delivered')
        # Legacy completed order (revenue 250)
        o2 = Order(customer_name='Legacy Completed', phone='2', shipping_address='B', city='C', pin_code='2',
                   payment_method='COD', total_amount=250.0, status='completed')
        # Pending order (revenue 100 - pending, should NOT be counted in revenue)
        o3 = Order(customer_name='Pending Cust', phone='3', shipping_address='C', city='C', pin_code='3',
                   payment_method='COD', total_amount=100.0, status='pending')
        # Cancelled order (revenue 400 - cancelled, should NOT be counted in revenue)
        o4 = Order(customer_name='Cancelled Cust', phone='4', shipping_address='D', city='C', pin_code='4',
                   payment_method='COD', total_amount=400.0, status='cancelled')
        db.session.add_all([o1, o2, o3, o4])
        db.session.commit()

        resp = self.client.get('/admin/dashboard')
        self.assertEqual(resp.status_code, 200)
        # Expected completed orders count: 2 (o1 and o2)
        # Expected revenue: 500 + 250 = 750.0
        self.assertIn(b'750.0', resp.data)

    # -------------------------------------------------------------------------
    # Test 10: Partner Approval and Rejection
    # -------------------------------------------------------------------------
    def test_10_partner_approval_and_rejection(self):
        """10. Partner approval, rejection, and visibility on public partners page."""
        p_pending = Partner(business_name='Green Earth Retail', contact_person='Ravi',
                            email='ravi@green.com', phone='9876543210', type='Retailer', status='pending')
        db.session.add(p_pending)
        db.session.commit()

        # Public partners page: pending partner should NOT appear
        pub_resp = self.client.get('/partners')
        self.assertNotIn(b'Green Earth Retail', pub_resp.data)

        # Admin approves partner via POST
        self.login_user(self.admin_user)
        appr_resp = self.client.post(f'/approve-partner/{p_pending.id}', follow_redirects=True)
        self.assertEqual(appr_resp.status_code, 200)

        # Partner status in DB should be approved
        db.session.expire_all()
        refreshed_partner = Partner.query.get(p_pending.id)
        self.assertEqual(refreshed_partner.status, 'approved')

        # Public partners page: approved partner now appears
        pub_resp2 = self.client.get('/partners')
        self.assertIn(b'Green Earth Retail', pub_resp2.data)

        # Admin rejects partner
        rej_resp = self.client.post(f'/reject-partner/{p_pending.id}', follow_redirects=True)
        self.assertEqual(rej_resp.status_code, 200)
        db.session.expire_all()
        refreshed_partner = Partner.query.get(p_pending.id)
        self.assertEqual(refreshed_partner.status, 'rejected')

        # Public partners page: rejected partner disappears
        pub_resp3 = self.client.get('/partners')
        self.assertNotIn(b'Green Earth Retail', pub_resp3.data)

    # -------------------------------------------------------------------------
    # Test 11: Contact Inquiries Management
    # -------------------------------------------------------------------------
    def test_11_contact_inquiries_admin_only(self):
        """11. Contact inquiries viewable only by admin and actions work."""
        cq = ContactQuery(name='Vina', email='vina@example.com', message='Interested in wholesale.', status='unread')
        db.session.add(cq)
        db.session.commit()

        # Anonymous user / customer should be blocked or redirected
        self.logout_user()
        anon_resp = self.client.get('/admin/contact-queries')
        self.assertEqual(anon_resp.status_code, 302)  # Redirects to login

        self.login_user(self.customer1)
        cust_resp = self.client.get('/admin/contact-queries', follow_redirects=False)
        self.assertEqual(cust_resp.status_code, 302)  # Redirects to home

        # Admin can view inquiries
        self.login_user(self.admin_user)
        admin_resp = self.client.get('/admin/contact-queries')
        self.assertEqual(admin_resp.status_code, 200)
        self.assertIn(b'Interested in wholesale.', admin_resp.data)

        # Mark inquiry as resolved via POST
        res_resp = self.client.post(f'/admin/contact-queries/{cq.id}/mark-resolved', follow_redirects=True)
        self.assertEqual(res_resp.status_code, 200)
        db.session.expire_all()
        refreshed_cq = ContactQuery.query.get(cq.id)
        self.assertEqual(refreshed_cq.status, 'resolved')

    # -------------------------------------------------------------------------
    # Test 12: Product Soft Deletion & Historical Integrity
    # -------------------------------------------------------------------------
    def test_12_product_deletion_preserves_order_history(self):
        """12. Product deletion performs soft delete and preserves historical order details."""
        self.login_user(self.admin_user)
        prod = Product(sku='CARD01', name='Green Cardamom', price=400.0, category='Spices', stock=5, is_active=True)
        db.session.add(prod)
        db.session.commit()

        # Place an order referencing this product
        order = Order(customer_name='Cardamom Buyer', phone='1234567890', shipping_address='12 Spice St',
                      city='Kochi', pin_code='682001', payment_method='COD', total_amount=800.0, status='completed')
        db.session.add(order)
        db.session.flush()

        item = OrderItem(order_id=order.id, product_id=prod.id, product_name=prod.name,
                         product_sku=prod.sku, quantity=2, price=400.0)
        db.session.add(item)
        db.session.commit()

        # Delete product via POST
        del_resp = self.client.post(f'/products/delete/{prod.id}', follow_redirects=True)
        self.assertEqual(del_resp.status_code, 200)

        # Verify product is soft-deleted (is_active = False), not deleted from DB
        refreshed_prod = Product.query.get(prod.id)
        self.assertIsNotNone(refreshed_prod)
        self.assertFalse(refreshed_prod.is_active)

        # Verify historical order item preserved product details and display properties
        refreshed_item = OrderItem.query.get(item.id)
        self.assertEqual(refreshed_item.display_name, 'Green Cardamom')
        self.assertEqual(refreshed_item.display_sku, 'CARD01')
        self.assertEqual(refreshed_item.quantity, 2)
        self.assertEqual(refreshed_item.price, 400.0)

        # Verify product does not appear in public store
        pub_store = self.client.get('/products')
        self.assertNotIn(b'Green Cardamom', pub_store.data)

    # -------------------------------------------------------------------------
    # Test 13: Product Editing and Validation
    # -------------------------------------------------------------------------
    def test_13_product_editing_and_upload_validation(self):
        """13. Product editing updates fields and validates invalid numbers and duplicate SKUs."""
        self.login_user(self.admin_user)
        p1 = Product(sku='FENU01', name='Fenugreek Seeds', price=45.0, category='Spices', stock=20)
        p2 = Product(sku='MUST01', name='Mustard Seeds', price=50.0, category='Spices', stock=30)
        db.session.add_all([p1, p2])
        db.session.commit()

        # Valid edit
        edit_data = {
            'sku': 'FENU01',
            'name': 'Organic Fenugreek Seeds',
            'price': '48.50',
            'category': 'Spices',
            'stock': '25',
            'description': 'Pure organic methi seeds.'
        }
        resp = self.client.post(f'/products/edit/{p1.id}', data=edit_data, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)

        refreshed_p1 = Product.query.get(p1.id)
        self.assertEqual(refreshed_p1.name, 'Organic Fenugreek Seeds')
        self.assertEqual(refreshed_p1.price, 48.50)
        self.assertEqual(refreshed_p1.stock, 25)

        # Invalid edit: duplicate SKU
        dup_data = {
            'sku': 'MUST01',  # Already belongs to p2
            'name': 'Fenugreek Conflict',
            'price': '50.0',
            'category': 'Spices',
            'stock': '10'
        }
        dup_resp = self.client.post(f'/products/edit/{p1.id}', data=dup_data, follow_redirects=True)
        self.assertIn(b'already exists', dup_resp.data)

        # Invalid edit: negative price
        neg_data = {
            'sku': 'FENU01',
            'name': 'Organic Fenugreek Seeds',
            'price': '-10.0',
            'category': 'Spices',
            'stock': '10'
        }
        neg_resp = self.client.post(f'/products/edit/{p1.id}', data=neg_data, follow_redirects=True)
        self.assertIn(b'Validation error', neg_resp.data)

    # -------------------------------------------------------------------------
    # Test 14: Order Confirmation Authorization (Anti-IDOR)
    # -------------------------------------------------------------------------
    def test_14_order_confirmation_authorization(self):
        """14. Unauthorized users cannot view other customers' orders (IDOR protection)."""
        token1 = secrets.token_urlsafe(32)
        order1 = Order(user_id=self.customer1.id, customer_name='Customer One', phone='1111111111',
                       shipping_address='Addr 1', city='C1', pin_code='100001', payment_method='COD',
                       total_amount=500.0, status='pending', access_token=token1)
        db.session.add(order1)
        db.session.commit()

        # Customer 2 attempting to view Customer 1's order without token -> 403 Forbidden
        self.login_user(self.customer2)
        resp_unauth = self.client.get(f'/order-confirmation/{order1.id}')
        self.assertEqual(resp_unauth.status_code, 403)

        # Customer 1 (owner) can view -> 200 OK
        self.login_user(self.customer1)
        resp_owner = self.client.get(f'/order-confirmation/{order1.id}')
        self.assertEqual(resp_owner.status_code, 200)
        self.assertIn(b'Customer One', resp_owner.data)

        # Guest with valid access token can view -> 200 OK
        self.logout_user()
        resp_guest = self.client.get(f'/order-confirmation/{order1.id}?token={token1}')
        self.assertEqual(resp_guest.status_code, 200)

        # Guest without token -> 403 Forbidden
        resp_guest_no_token = self.client.get(f'/order-confirmation/{order1.id}')
        self.assertEqual(resp_guest_no_token.status_code, 403)

    # -------------------------------------------------------------------------
    # Test 15: Password Reset Security
    # -------------------------------------------------------------------------
    def test_15_password_reset_security(self):
        """15. Password reset tokens are never exposed in flash messages and expire/invalidate properly."""
        test_email = 'customer1@example.com'
        resp = self.client.post('/forgot-password', data={'email': test_email}, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        # Verify generic safe response
        self.assertIn(b'password reset instructions have been sent', resp.data)

        # Retrieve created token directly from DB for test verification
        token_record = PasswordResetToken.query.filter_by(user_id=self.customer1.id).order_by(
            PasswordResetToken.created_at.desc()).first()
        self.assertIsNotNone(token_record)
        raw_token = token_record.token

        # Ensure raw token was NOT in the rendered HTML response
        self.assertNotIn(raw_token.encode(), resp.data)

        # Test valid reset
        reset_resp = self.client.post(f'/reset-password/{raw_token}', data={
            'password': 'newpassword123',
            'confirm_password': 'newpassword123'
        }, follow_redirects=True)
        self.assertEqual(reset_resp.status_code, 200)
        self.assertIn(b'password has been reset successfully', reset_resp.data)

        # Single-use check: Trying to use the token a second time must fail
        reuse_resp = self.client.get(f'/reset-password/{raw_token}', follow_redirects=True)
        self.assertIn(b'Invalid or expired reset link', reuse_resp.data)

    # -------------------------------------------------------------------------
    # Test 16: State-Changing Operations Require POST
    # -------------------------------------------------------------------------
    def test_16_state_changes_require_post_method(self):
        """16. GET requests cannot trigger sensitive administrative state changes (405 Method Not Allowed)."""
        self.login_user(self.admin_user)
        farmer = Farmer(name='Farmer Ram', location='Erode', phone='9876500000', crops='Rice', status='pending')
        partner = Partner(business_name='Partner Organics', contact_person='John', email='j@p.com',
                          phone='9876511111', type='Distributor', status='pending')
        prod = Product(sku='PEP01', name='Black Pepper', price=350.0, category='Spices', stock=10)
        db.session.add_all([farmer, partner, prod])
        db.session.commit()

        # GET to approve-farmer should be 405 Method Not Allowed
        resp_farmer_get = self.client.get(f'/approve-farmer/{farmer.id}')
        self.assertEqual(resp_farmer_get.status_code, 405)

        # GET to approve-partner should be 405 Method Not Allowed
        resp_partner_get = self.client.get(f'/approve-partner/{partner.id}')
        self.assertEqual(resp_partner_get.status_code, 405)

        # GET to delete product should be 405 Method Not Allowed
        resp_prod_del_get = self.client.get(f'/products/delete/{prod.id}')
        self.assertEqual(resp_prod_del_get.status_code, 405)

    # -------------------------------------------------------------------------
    # Test 17: CSRF Protection
    # -------------------------------------------------------------------------
    def test_17_csrf_protection_enforcement(self):
        """17. CSRF protection rejects state-changing POST requests when CSRF token is missing/invalid."""
        # Enable CSRF explicitly for this test
        app.config['CSRF_ENABLED'] = True
        app.testing = False

        try:
            # POST without CSRF token must be rejected with 400 Bad Request
            resp_no_csrf = self.client.post('/contact', data={
                'name': 'Hacker',
                'email': 'hacker@example.com',
                'message': 'Testing CSRF'
            })
            self.assertEqual(resp_no_csrf.status_code, 400)

            # POST with valid session CSRF token succeeds
            with self.client.session_transaction() as sess:
                valid_token = secrets.token_hex(32)
                sess['_csrf_token'] = valid_token

            resp_with_csrf = self.client.post('/contact', data={
                'csrf_token': valid_token,
                'name': 'Legit User',
                'email': 'user@example.com',
                'message': 'Legit contact message'
            }, follow_redirects=True)
            self.assertEqual(resp_with_csrf.status_code, 200)
            self.assertIn(b'Your message has been sent', resp_with_csrf.data)
        finally:
            # Revert settings
            app.config['CSRF_ENABLED'] = False
            app.testing = True

    # -------------------------------------------------------------------------
    # Test 18: Pending Orders and Context Processor Notification Counts
    # -------------------------------------------------------------------------
    def test_18_pending_order_and_inquiry_notification_counts(self):
        """18. Accurate calculation of pending orders and unread inquiries badge counts."""
        self.login_user(self.admin_user)

        o_pend1 = Order(customer_name='P1', phone='1', shipping_address='A', city='C', pin_code='1',
                        payment_method='COD', total_amount=100.0, status='pending')
        o_pend2 = Order(customer_name='P2', phone='2', shipping_address='B', city='C', pin_code='2',
                        payment_method='COD', total_amount=200.0, status='pending')
        o_proc = Order(customer_name='P3', phone='3', shipping_address='C', city='C', pin_code='3',
                       payment_method='COD', total_amount=300.0, status='processing')
        cq_unread = ContactQuery(name='User', email='u@u.com', message='Help needed', status='unread')
        db.session.add_all([o_pend1, o_pend2, o_proc, cq_unread])
        db.session.commit()

        # Admin dashboard should render the pending orders count (2) and inquiries badge
        resp = self.client.get('/admin/dashboard')
        self.assertEqual(resp.status_code, 200)

        # Test context processor directly
        with app.test_request_context():
            from flask_login import login_user
            login_user(self.admin_user)
            from app import inject_admin_stats
            stats = inject_admin_stats()
            self.assertEqual(stats['pending_orders_count'], 2)
            self.assertEqual(stats['unread_queries_count'], 1)

            # Change an order status to processing and verify count drops to 1
            o_pend1.status = 'processing'
            db.session.commit()
            updated_stats = inject_admin_stats()
            self.assertEqual(updated_stats['pending_orders_count'], 1)

if __name__ == '__main__':
    unittest.main()
