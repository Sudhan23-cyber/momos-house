from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'momos-house-secret-2024-change-in-prod')

DATABASE = 'momos_house.db'

# ─── DB HELPERS ────────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    # Users table
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Menu items table
    c.execute('''
        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            description TEXT,
            is_veg INTEGER DEFAULT 1,
            is_available INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Orders table
    c.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            total_amount REAL NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')

    # Order items table
    c.execute('''
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            menu_item_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id),
            FOREIGN KEY (menu_item_id) REFERENCES menu_items(id)
        )
    ''')

    # Cart table
    c.execute('''
        CREATE TABLE IF NOT EXISTS cart (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            menu_item_id INTEGER NOT NULL,
            quantity INTEGER DEFAULT 1,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (menu_item_id) REFERENCES menu_items(id)
        )
    ''')

    # Reviews table
    c.execute('''
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            menu_item_id INTEGER,
            rating INTEGER NOT NULL,
            comment TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')

    conn.commit()

    # Seed admin user
    existing = c.execute("SELECT id FROM users WHERE role='admin'").fetchone()
    if not existing:
        c.execute(
            "INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, ?)",
            ('admin', 'admin@momoshouse.com', generate_password_hash('admin123'), 'admin')
        )
        conn.commit()

    # Seed menu items
    existing_menu = c.execute("SELECT id FROM menu_items").fetchone()
    if not existing_menu:
        items = [
            ('Steamed Veg Momos', 'steamed', 80, 'Classic steamed veg momos with cabbage & spices', 1),
            ('Steamed Chicken Momos', 'steamed', 100, 'Juicy steamed chicken momos', 0),
            ('Fried Paneer Momos', 'fried', 110, 'Crispy fried paneer momos', 1),
            ('Fried Chicken Momos', 'fried', 120, 'Golden fried chicken momos', 0),
            ('Tandoori Veg Momos', 'tandoori', 130, 'Spicy tandoori veg momos', 1),
            ('Tandoori Chicken Momos', 'tandoori', 150, 'Smoky tandoori chicken momos', 0),
            ('Gravy Momos', 'gravy', 140, 'Momos in rich spicy gravy', 1),
            ('Cheese Momos', 'fusion', 150, 'Loaded with melted cheese', 1),
            ('Peri-Peri Momos', 'fusion', 145, 'Spicy peri-peri glazed momos', 1),
            ('Chocolate Momos', 'fusion', 120, 'Sweet chocolate-filled dessert momos', 1),
        ]
        c.executemany(
            "INSERT INTO menu_items (name, category, price, description, is_veg) VALUES (?,?,?,?,?)",
            items
        )
        conn.commit()

    conn.close()

# ─── AUTH DECORATORS ────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login to continue.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            flash('Admin access required.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated

# ─── AUTH ROUTES ───────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        if not username or not email or not password:
            flash('All fields are required.', 'error')
            return render_template('register.html')

        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
            return render_template('register.html')

        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                (username, email, generate_password_hash(password))
            )
            conn.commit()
            flash('Registration successful! Please login.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username or email already exists.', 'error')
        finally:
            conn.close()

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            session['user_id']  = user['id']
            session['username'] = user['username']
            session['role']     = user['role']
            flash(f'Welcome back, {user["username"]}!', 'success')
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('dashboard'))

        flash('Invalid username or password.', 'error')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'success')
    return redirect(url_for('login'))

# ─── USER ROUTES ───────────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()
    user_id = session['user_id']

    menu_items = conn.execute("SELECT * FROM menu_items WHERE is_available=1").fetchall()
    my_orders  = conn.execute(
        "SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC LIMIT 5", (user_id,)
    ).fetchall()
    cart_count = conn.execute(
        "SELECT COALESCE(SUM(quantity),0) FROM cart WHERE user_id=?", (user_id,)
    ).fetchone()[0]
    total_spent = conn.execute(
        "SELECT COALESCE(SUM(total_amount),0) FROM orders WHERE user_id=?", (user_id,)
    ).fetchone()[0]
    reviews = conn.execute(
        "SELECT r.*, m.name as item_name FROM reviews r LEFT JOIN menu_items m ON r.menu_item_id=m.id WHERE r.user_id=?",
        (user_id,)
    ).fetchall()
    conn.close()

    categories = {}
    for item in menu_items:
        cat = item['category']
        categories.setdefault(cat, []).append(item)

    return render_template('dashboard.html',
        categories=categories,
        my_orders=my_orders,
        cart_count=cart_count,
        total_spent=total_spent,
        reviews=reviews
    )

@app.route('/add_to_cart', methods=['POST'])
@login_required
def add_to_cart():
    item_id  = request.form.get('item_id')
    quantity = int(request.form.get('quantity', 1))
    user_id  = session['user_id']

    conn = get_db()
    existing = conn.execute(
        "SELECT * FROM cart WHERE user_id=? AND menu_item_id=?", (user_id, item_id)
    ).fetchone()

    if existing:
        conn.execute(
            "UPDATE cart SET quantity=quantity+? WHERE user_id=? AND menu_item_id=?",
            (quantity, user_id, item_id)
        )
    else:
        conn.execute(
            "INSERT INTO cart (user_id, menu_item_id, quantity) VALUES (?,?,?)",
            (user_id, item_id, quantity)
        )
    conn.commit()
    conn.close()
    flash('Added to cart!', 'success')
    return redirect(url_for('dashboard'))

@app.route('/cart')
@login_required
def view_cart():
    user_id = session['user_id']
    conn = get_db()
    cart_items = conn.execute('''
        SELECT c.id, c.quantity, m.name, m.price, m.category, m.is_veg,
               (c.quantity * m.price) as subtotal
        FROM cart c JOIN menu_items m ON c.menu_item_id=m.id
        WHERE c.user_id=?
    ''', (user_id,)).fetchall()
    conn.close()

    total = sum(item['subtotal'] for item in cart_items)
    return render_template('cart.html', cart_items=cart_items, total=total)

@app.route('/remove_from_cart/<int:cart_id>')
@login_required
def remove_from_cart(cart_id):
    conn = get_db()
    conn.execute("DELETE FROM cart WHERE id=? AND user_id=?", (cart_id, session['user_id']))
    conn.commit()
    conn.close()
    flash('Item removed from cart.', 'success')
    return redirect(url_for('view_cart'))

@app.route('/place_order', methods=['POST'])
@login_required
def place_order():
    user_id = session['user_id']
    conn = get_db()

    cart_items = conn.execute('''
        SELECT c.quantity, m.price, c.menu_item_id
        FROM cart c JOIN menu_items m ON c.menu_item_id=m.id
        WHERE c.user_id=?
    ''', (user_id,)).fetchall()

    if not cart_items:
        flash('Your cart is empty!', 'error')
        return redirect(url_for('view_cart'))

    total = sum(item['quantity'] * item['price'] for item in cart_items)

    cur = conn.execute(
        "INSERT INTO orders (user_id, total_amount, status) VALUES (?,?,?)",
        (user_id, total, 'confirmed')
    )
    order_id = cur.lastrowid

    for item in cart_items:
        conn.execute(
            "INSERT INTO order_items (order_id, menu_item_id, quantity, price) VALUES (?,?,?,?)",
            (order_id, item['menu_item_id'], item['quantity'], item['price'])
        )

    conn.execute("DELETE FROM cart WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()

    flash(f'Order #{order_id} placed successfully! 🎉', 'success')
    return redirect(url_for('my_orders'))

@app.route('/my_orders')
@login_required
def my_orders():
    user_id = session['user_id']
    conn = get_db()
    orders = conn.execute(
        "SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC", (user_id,)
    ).fetchall()

    order_details = []
    for order in orders:
        items = conn.execute('''
            SELECT oi.quantity, oi.price, m.name
            FROM order_items oi JOIN menu_items m ON oi.menu_item_id=m.id
            WHERE oi.order_id=?
        ''', (order['id'],)).fetchall()
        order_details.append({'order': order, 'items': items})

    conn.close()
    return render_template('my_orders.html', order_details=order_details)

@app.route('/add_review', methods=['POST'])
@login_required
def add_review():
    user_id     = session['user_id']
    rating      = request.form.get('rating')
    comment     = request.form.get('comment', '').strip()
    item_id     = request.form.get('menu_item_id') or None

    if not rating:
        flash('Rating is required.', 'error')
        return redirect(url_for('dashboard'))

    conn = get_db()
    conn.execute(
        "INSERT INTO reviews (user_id, menu_item_id, rating, comment) VALUES (?,?,?,?)",
        (user_id, item_id, int(rating), comment)
    )
    conn.commit()
    conn.close()
    flash('Review submitted! Thanks 🙏', 'success')
    return redirect(url_for('dashboard'))

@app.route('/delete_review/<int:review_id>')
@login_required
def delete_review(review_id):
    conn = get_db()
    conn.execute("DELETE FROM reviews WHERE id=? AND user_id=?", (review_id, session['user_id']))
    conn.commit()
    conn.close()
    flash('Review deleted.', 'success')
    return redirect(url_for('dashboard'))

# ─── ADMIN ROUTES ───────────────────────────────────────────────────────────────

@app.route('/admin')
@admin_required
def admin_dashboard():
    conn = get_db()

    total_users   = conn.execute("SELECT COUNT(*) FROM users WHERE role='user'").fetchone()[0]
    total_orders  = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    total_revenue = conn.execute("SELECT COALESCE(SUM(total_amount),0) FROM orders").fetchone()[0]
    total_items   = conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]

    recent_orders = conn.execute('''
        SELECT o.*, u.username FROM orders o JOIN users u ON o.user_id=u.id
        ORDER BY o.created_at DESC LIMIT 10
    ''').fetchall()

    all_users = conn.execute(
        "SELECT id, username, email, role, created_at FROM users ORDER BY created_at DESC"
    ).fetchall()

    # Category sales for chart
    category_sales = conn.execute('''
        SELECT m.category, SUM(oi.quantity) as total_qty
        FROM order_items oi JOIN menu_items m ON oi.menu_item_id=m.id
        GROUP BY m.category
    ''').fetchall()

    # Orders per day (last 7)
    daily_orders = conn.execute('''
        SELECT DATE(created_at) as day, COUNT(*) as cnt, SUM(total_amount) as rev
        FROM orders
        GROUP BY DATE(created_at)
        ORDER BY day DESC LIMIT 7
    ''').fetchall()

    # Status breakdown
    status_data = conn.execute('''
        SELECT status, COUNT(*) as cnt FROM orders GROUP BY status
    ''').fetchall()

    conn.close()

    return render_template('admin.html',
        total_users=total_users,
        total_orders=total_orders,
        total_revenue=total_revenue,
        total_items=total_items,
        recent_orders=recent_orders,
        all_users=all_users,
        category_sales=list(category_sales),
        daily_orders=list(reversed(list(daily_orders))),
        status_data=list(status_data)
    )

@app.route('/admin/toggle_user/<int:user_id>')
@admin_required
def toggle_user(user_id):
    conn = get_db()
    user = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
    if user and user['role'] != 'admin':
        new_role = 'admin' if user['role'] == 'user' else 'user'
        conn.execute("UPDATE users SET role=? WHERE id=?", (new_role, user_id))
        conn.commit()
        flash(f'User role updated to {new_role}.', 'success')
    conn.close()
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete_user/<int:user_id>')
@admin_required
def delete_user(user_id):
    if user_id == session['user_id']:
        flash("You can't delete yourself!", 'error')
        return redirect(url_for('admin_dashboard'))
    conn = get_db()
    conn.execute("DELETE FROM users WHERE id=? AND role!='admin'", (user_id,))
    conn.commit()
    conn.close()
    flash('User deleted.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/toggle_item/<int:item_id>')
@admin_required
def toggle_item(item_id):
    conn = get_db()
    conn.execute(
        "UPDATE menu_items SET is_available = CASE WHEN is_available=1 THEN 0 ELSE 1 END WHERE id=?",
        (item_id,)
    )
    conn.commit()
    conn.close()
    flash('Menu item availability toggled.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/update_order_status', methods=['POST'])
@admin_required
def update_order_status():
    order_id = request.form.get('order_id')
    status   = request.form.get('status')
    conn = get_db()
    conn.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
    conn.commit()
    conn.close()
    flash('Order status updated.', 'success')
    return redirect(url_for('admin_dashboard'))

# ─── API (for AJAX) ────────────────────────────────────────────────────────────

@app.route('/api/menu')
def api_menu():
    conn = get_db()
    items = conn.execute("SELECT * FROM menu_items WHERE is_available=1").fetchall()
    conn.close()
    return jsonify([dict(i) for i in items])

# ─── MAIN ──────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
else:
    init_db()
