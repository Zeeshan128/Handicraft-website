import os
import razorpay
from werkzeug.utils import secure_filename
from flask import Flask, render_template, request, redirect, url_for, session
from flask_sqlalchemy import SQLAlchemy
from flask import make_response
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from io import BytesIO
from flask import send_file
from sqlalchemy import extract




# =====================
# APP CONFIG
# =====================

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret123'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'

UPLOAD_FOLDER = 'static/images'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

db = SQLAlchemy(app)

# =====================
# RAZORPAY CONFIG
# =====================

RAZORPAY_KEY_ID = "rzp_test_SCl2hEPNIWylXO"
RAZORPAY_KEY_SECRET = "mVfT6nATl3urt0I569g4pjSL"

razorpay_client = razorpay.Client(
    auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)
)

# =====================
# DATABASE MODELS
# =====================

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150))
    price = db.Column(db.Integer)
    description = db.Column(db.Text)
    image = db.Column(db.String(300))
    category = db.Column(db.String(100))


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(200))


from datetime import datetime

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user = db.Column(db.String(100))
    total_amount = db.Column(db.Integer)
    status = db.Column(db.String(50), default="Pending")
    payment_id = db.Column(db.String(200))
    paid = db.Column(db.Boolean, default=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)  # ✅ ADD THIS
    order_items = db.relationship(
        "OrderItem",
        backref="order",
        lazy=True
    )


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'))
    product_id = db.Column(db.Integer)
    product_name = db.Column(db.String(150))
    product_price = db.Column(db.Integer)
    product_image = db.Column(db.String(300))
    quantity = db.Column(db.Integer, default=1)   # ✅ REQUIRED

class CartItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user = db.Column(db.String(100))
    product_id = db.Column(db.Integer)
    quantity = db.Column(db.Integer, default=1)

class Address(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user = db.Column(db.String(100))
    first_name = db.Column(db.String(100))
    last_name = db.Column(db.String(100))
    email = db.Column(db.String(120))
    pincode = db.Column(db.String(10))
    flat = db.Column(db.String(200))
    area = db.Column(db.String(200))
    landmark = db.Column(db.String(200))
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))


class Coupon(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True)
    discount = db.Column(db.Integer)  # amount in ₹



# =====================
# HOME
# =====================

@app.route("/")
def home():
    category = request.args.get('category')
    search = request.args.get('search')
    page = request.args.get('page', 1, type=int)

    query = Product.query

    if category:
        query = query.filter_by(category=category)

    if search:
        query = query.filter(Product.name.ilike(f"%{search}%"))

    pagination = query.paginate(page=page, per_page=6, error_out=False)
    products = pagination.items
    categories = db.session.query(Product.category).distinct().all()

    return render_template(
        "index.html",
        products=products,
        categories=categories,
        pagination=pagination,
        selected_category=category,
        search_term=search
    )


@app.route("/about")
def about():
    return render_template("about.html")


# =====================
# ADMIN
# =====================

@app.route("/admin", methods=["GET", "POST"])
def admin():

    if session.get('user') != 'admin':
        return redirect(url_for("login"))

    # ADD PRODUCT
    if request.method == "POST":
        file = request.files['image']
        filename = secure_filename(file.filename)
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        product = Product(
            name=request.form['name'],
            price=request.form['price'],
            description=request.form['description'],
            category=request.form['category'],
            image=filename
        )
        db.session.add(product)
        db.session.commit()
        return redirect(url_for("admin"))

    # =====================
    # 📊 ANALYTICS
    # =====================
    total_products = Product.query.count()
    total_users = User.query.count()
    total_orders = Order.query.count()

    pending_orders = Order.query.filter_by(status="Pending").count()
    shipped_orders = Order.query.filter_by(status="Shipped").count()
    delivered_orders = Order.query.filter_by(status="Delivered").count()

    total_revenue = db.session.query(
        db.func.sum(Order.total_amount)
    ).filter(Order.paid == True).scalar() or 0

    # DATA TABLES
    products = Product.query.all()
    orders = Order.query.order_by(Order.id.desc()).all()

    from sqlalchemy import func
    from datetime import datetime

    # =====================
    # 📊 MONTHLY SALES (PAID ORDERS ONLY)
    # =====================

    monthly_sales = (
        db.session.query(
            func.strftime('%m', Order.created_at).label('month'),
            func.sum(Order.total_amount).label('total')
        )
        .filter(Order.paid == True)
        .group_by('month')
        .order_by('month')
        .all()
    )

    sales_labels = []
    sales_values = []

    for m in monthly_sales:
        month_number = int(m.month)
        month_name = datetime(1900, month_number, 1).strftime('%B')
        sales_labels.append(month_name)
        sales_values.append(int(m.total))

    from sqlalchemy import func

    # ======================
    # 📊 PRODUCT SALES ANALYTICS
    # ======================

    from sqlalchemy import func

    # ==============================
    # PRODUCT SALES ANALYTICS (PAID ONLY)
    # ==============================

    product_sales = (
        db.session.query(
            OrderItem.product_name,
            func.count(OrderItem.id).label("total_sold")
        )
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.paid == True)  # 🔥 VERY IMPORTANT
        .group_by(OrderItem.product_name)
        .all()
    )

    high_selling = []
    low_selling = []

    if product_sales:
        sorted_products = sorted(product_sales, key=lambda x: x.total_sold, reverse=True)

        # 🔥 Highest selling (Top 1 or Top 5)
        high_selling = sorted_products[:1]

        # 📉 Lowest selling (Last 1)
        low_selling = sorted_products[-1:]

    current_year = datetime.now().year

    return render_template(
        "admin.html",
        products=products,
        total_products=total_products,
        total_users=total_users,
        total_orders=total_orders,
        total_revenue=total_revenue,
        pending_orders=pending_orders,
        shipped_orders=shipped_orders,
        delivered_orders=delivered_orders,
        sales_labels=sales_labels,
        sales_values=sales_values,
        high_selling=high_selling,
        low_selling=low_selling
    )


@app.route("/admin/edit/<int:product_id>", methods=["GET", "POST"])
def edit_product(product_id):

    if session.get('user') != 'admin':
        return redirect(url_for("login"))

    product = Product.query.get_or_404(product_id)

    if request.method == "POST":
        product.name = request.form['name']
        product.price = request.form['price']
        product.description = request.form['description']
        product.category = request.form['category']

        # optional image update
        if 'image' in request.files and request.files['image'].filename != '':
            file = request.files['image']
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            product.image = filename

        db.session.commit()
        return redirect(url_for("admin"))

    return render_template("edit_product.html", product=product)


@app.route("/admin/delete/<int:product_id>")
def delete_product(product_id):
    if session.get('user') != 'admin':
        return redirect(url_for("login"))

    product = Product.query.get_or_404(product_id)
    db.session.delete(product)
    db.session.commit()
    return redirect(url_for("admin"))

# =====================
# AUTH
# =====================

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form['username']
        password = request.form['password']

        if User.query.filter_by(username=username).first():
            return "Username already exists"

        user = User(username=username, password=password)
        db.session.add(user)
        db.session.commit()
        return redirect(url_for("login"))

    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(
            username=request.form['username'],
            password=request.form['password']
        ).first()

        if user:
            session.clear()   # 🔥 IMPORTANT
            session['user'] = user.username
            session['cart'] = {}   # Fresh cart for every login
            return redirect(url_for("home"))

    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()   # 🔥 clear everything
    return redirect(url_for("home"))

# =====================
# CART
# =====================

@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):

    if 'user' not in session:
        return redirect(url_for("login"))

    cart = session.get('cart', {})

    # convert old list cart to dict (safety)
    if isinstance(cart, list):
        new_cart = {}
        for pid in cart:
            pid = str(pid)
            new_cart[pid] = new_cart.get(pid, 0) + 1
        cart = new_cart

    pid = str(product_id)

    # increase quantity
    cart[pid] = cart.get(pid, 0) + 1

    session['cart'] = cart
    session.modified = True

    return redirect(url_for("cart"))


@app.route("/cart/increase/<int:product_id>", methods=["POST"])
def increase_quantity(product_id):

    cart = session.get('cart', {})
    if not isinstance(cart, dict):
        cart = {}

    pid = str(product_id)

    cart[pid] = cart.get(pid, 0) + 1

    session['cart'] = cart
    session.modified = True

    return redirect(url_for("cart"))


@app.route("/cart/decrease/<int:product_id>", methods=["POST"])
def decrease_quantity(product_id):

    cart = session.get('cart', {})
    if not isinstance(cart, dict):
        cart = {}

    pid = str(product_id)

    if pid in cart:
        cart[pid] -= 1
        if cart[pid] <= 0:
            del cart[pid]

    session['cart'] = cart
    session.modified = True

    return redirect(url_for("cart"))


@app.route("/remove-from-cart/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):

    cart = session.get('cart', [])

    if product_id in cart:
        cart.remove(product_id)

    session['cart'] = cart
    session.modified = True

    return redirect(url_for("cart"))

@app.route("/cart")
def cart():

    if 'user' not in session:
        return redirect(url_for("login"))

    cart = session.get('cart', {})

    cart_items = []
    total = 0

    for pid, qty in cart.items():
        product = Product.query.get(int(pid))

        if product:
            subtotal = product.price * qty
            total += subtotal

            cart_items.append({
                "product": product,
                "qty": qty,
                "subtotal": subtotal
            })

    return render_template(
        "cart.html",
        cart_items=cart_items,
        total=total
    )

@app.route("/cart/increase/<int:product_id>")
def increase_qty(product_id):
    cart = session.get('cart', {})
    pid = str(product_id)

    cart[pid] = cart.get(pid, 0) + 1

    session['cart'] = cart
    session.modified = True

    return redirect(url_for('cart'))


@app.route("/cart/decrease/<int:product_id>")
def decrease_qty(product_id):
    cart = session.get('cart', {})
    pid = str(product_id)

    if pid in cart:
        cart[pid] -= 1
        if cart[pid] <= 0:
            del cart[pid]

    session['cart'] = cart
    session.modified = True

    return redirect(url_for('cart'))


@app.route("/cart/remove/<int:product_id>")
def remove_item(product_id):
    cart = session.get('cart', {})
    cart.pop(str(product_id), None)

    session['cart'] = cart
    session.modified = True

    return redirect(url_for('cart'))

# =====================
# ORDERS (NORMAL USER)
# =====================

@app.route("/place-order", methods=["POST"])
def place_order():

    if 'user' not in session:
        return redirect(url_for("login"))

    cart = session.get('cart', {})
    if not cart:
        return redirect(url_for("cart"))

    total = 0

    order = Order(
        user=session['user'],
        total_amount=0,
        status="Pending",
        paid=True
    )

    db.session.add(order)
    db.session.commit()

    for pid, qty in cart.items():

        product = Product.query.get(int(pid))
        if product:

            subtotal = product.price * qty
            total += subtotal

            item = OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                product_price=product.price,
                product_image=product.image,
                quantity=qty   # ✅ ONE ROW WITH QUANTITY
            )

            db.session.add(item)

    order.total_amount = total
    db.session.commit()

    session.pop('cart', None)

    return redirect(url_for("orders"))

@app.route("/orders")
def orders():

    if 'user' not in session:
        return redirect(url_for("login"))

    status = request.args.get("status")

    query = Order.query.filter_by(user=session['user'])

    if status:
        query = query.filter_by(status=status)

    user_orders = query.order_by(Order.id.desc()).all()

    return render_template("order.html", orders=user_orders)


@app.route("/orders/<int:order_id>")
def order_details(order_id):

    if 'user' not in session:
        return redirect(url_for("login"))

    order = Order.query.get_or_404(order_id)

    if order.user != session['user']:
        return redirect(url_for("orders"))

    raw_items = OrderItem.query.filter_by(order_id=order.id).all()

    # 🔥 GROUP SAME PRODUCTS
    grouped_items = {}

    for item in raw_items:
        key = item.product_name

        if key not in grouped_items:
            grouped_items[key] = {
                "product_name": item.product_name,
                "product_price": item.product_price,
                "product_image": item.product_image,
                "quantity": 1
            }
        else:
            grouped_items[key]["quantity"] += 1

    items = list(grouped_items.values())

    address = Address.query.filter_by(user=order.user)\
                            .order_by(Address.id.desc())\
                            .first()

    return render_template(
        "order_details.html",
        order=order,
        items=items,
        address=address
    )


@app.route("/invoice/<int:order_id>")
def invoice(order_id):

    if 'user' not in session:
        return redirect(url_for("login"))

    order = Order.query.get_or_404(order_id)

    if order.user != session['user'] and session.get('user') != 'admin':
        return redirect(url_for("home"))

    items = OrderItem.query.filter_by(order_id=order.id).all()

    # Group products
    grouped = {}
    for item in items:
        if item.product_name not in grouped:
            grouped[item.product_name] = {
                "price": item.product_price,
                "image": item.product_image,
                "qty": 1
            }
        else:
            grouped[item.product_name]["qty"] += 1

    address = Address.query.filter_by(user=order.user)\
                            .order_by(Address.id.desc())\
                            .first()

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 40

    # ===== STORE HEADER =====
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawString(40, y, "ZEE HANDICRAFT STORE")
    y -= 30

    pdf.setFont("Helvetica", 10)
    pdf.drawString(40, y, f"Invoice No: {order.id}")
    y -= 15
    pdf.drawString(40, y, f"Order Date: {order.created_at.strftime('%d/%m/%Y')}")
    y -= 15
    pdf.drawString(40, y, f"Status: {order.status}")
    y -= 25

    # ===== CUSTOMER ADDRESS =====
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "Billing Address")
    y -= 15

    pdf.setFont("Helvetica", 10)
    if address:
        pdf.drawString(40, y, f"{address.first_name} {address.last_name}")
        y -= 15
        pdf.drawString(40, y, f"{address.flat}, {address.area}")
        y -= 15
        pdf.drawString(40, y, f"{address.city}, {address.state} - {address.pincode}")
        y -= 25

    # ===== PRODUCTS =====
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "Products")
    y -= 20

    pdf.setFont("Helvetica", 10)

    for name, data in grouped.items():

        pdf.drawString(40, y, f"{name}")
        pdf.drawString(300, y, f"Qty: {data['qty']}")
        pdf.drawString(380, y, f"₹ {data['price']}")
        pdf.drawString(450, y, f"₹ {data['price'] * data['qty']}")
        y -= 15

        if y < 80:
            pdf.showPage()
            y = height - 40

    y -= 20

    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawRightString(550, y, f"Total: ₹ {order.total_amount}")

    pdf.save()
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"Invoice_{order.id}.pdf",
        mimetype="application/pdf"
    )


@app.route("/admin/orders")
def admin_orders():

    if session.get('user') != 'admin':
        return redirect(url_for("login"))

    orders = Order.query.all()
    return render_template("admin_orders.html", orders=orders)

@app.route("/admin/orders/<int:order_id>")
def admin_order_details(order_id):

    if session.get('user') != 'admin':
        return redirect(url_for("login"))

    order = Order.query.get_or_404(order_id)

    from sqlalchemy import func

    items = (
        db.session.query(
            OrderItem.product_name,
            OrderItem.product_price,
            OrderItem.product_image,
            func.count(OrderItem.id).label("quantity")
        )
        .filter(OrderItem.order_id == order.id)
        .group_by(
            OrderItem.product_name,
            OrderItem.product_price,
            OrderItem.product_image
        )
        .all()
    )

    address = Address.query.filter_by(user=order.user)\
        .order_by(Address.id.desc()).first()

    return render_template(
        "admin_order_details.html",
        order=order,
        items=items,
        address=address
    )

# =====================
# UPDATE ORDER STATUS (ADMIN)
# =====================

@app.route("/admin/update-order/<int:order_id>", methods=["POST"])
def update_order_status(order_id):

    if session.get('user') != 'admin':
        return redirect(url_for("login"))

    order = Order.query.get_or_404(order_id)
    order.status = request.form['status']
    db.session.commit()

    return redirect(url_for("admin_orders"))

@app.route("/checkout", methods=["GET", "POST"])
def checkout():

    if 'user' not in session:
        return redirect(url_for("login"))

    cart = session.get('cart', {})
    if not cart:
        return redirect(url_for("cart"))

    cart_items = []
    total = 0

    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if product:
            subtotal = product.price * qty
            total += subtotal
            cart_items.append({
                "product": product,
                "qty": qty,
                "subtotal": subtotal
            })

    address = Address.query.filter_by(user=session['user']).first()

    if request.method == "POST":
        # CREATE ORDER ONLY HERE
        order = Order(
            user=session['user'],
            total_amount=total,
            status="Pending"
        )
        db.session.add(order)
        db.session.commit()

        # store order id for payment
        session['current_order_id'] = order.id

        return redirect(url_for("create_payment"))

    return render_template(
        "checkout.html",
        cart_items=cart_items,
        total=total,
        address=address
    )


@app.route("/add-address", methods=["GET", "POST"])
def add_address():

    if 'user' not in session:
        return redirect(url_for('login'))

    if request.method == "POST":
        address = Address(
            user=session['user'],
            first_name=request.form['first_name'],
            last_name=request.form['last_name'],
            email=request.form['email'],
            pincode=request.form['pincode'],
            flat=request.form['flat'],
            area=request.form['area'],
            landmark=request.form.get('landmark'),
            city=request.form['city'],
            state=request.form['state']
        )

        db.session.add(address)
        db.session.commit()

        return redirect(url_for("checkout"))

    return render_template("add_address.html")




# =====================
# PAYMENTS
# =====================

@app.route("/create-payment", methods=["POST"])
@app.route("/create-payment")
def create_payment():

    order_id = session.get('current_order_id')
    if not order_id:
        return redirect(url_for('cart'))

    order = Order.query.get_or_404(order_id)

    # ✅ Convert ONLY ONCE
    amount_paise = int(order.total_amount * 100)

    razorpay_order = razorpay_client.order.create({
        "amount": amount_paise,
        "currency": "INR",
        "payment_capture": 1
    })

    order.payment_id = razorpay_order['id']
    db.session.commit()

    return render_template(
        "payment.html",
        razorpay_key=RAZORPAY_KEY_ID,
        amount=amount_paise,
        razorpay_order_id=razorpay_order['id'],
        order_id=order.id
    )
@app.route("/verify-payment", methods=["POST"])
def verify_payment():

    payment_id = request.form.get("razorpay_payment_id")
    razorpay_order_id = request.form.get("razorpay_order_id")
    signature = request.form.get("razorpay_signature")
    order_id = request.form.get("order_id")

    params_dict = {
        "razorpay_order_id": razorpay_order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": signature
    }

    try:
        razorpay_client.utility.verify_payment_signature(params_dict)

        order = Order.query.get_or_404(order_id)
        order.paid = True
        order.status = "Pending"
        # 🔥 CREATE ORDER ITEMS FOR ANALYTICS

        cart = session.get('cart', {})

        for pid, qty in cart.items():
            product = Product.query.get(int(pid))
            if product:
                for _ in range(qty):
                    item = OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        product_name=product.name,
                        product_price=product.price,
                        product_image=product.image
                    )
                    db.session.add(item)

        db.session.commit()

        order.payment_id = payment_id

        db.session.commit()

        # ✅ clear cart
        session.pop("cart", None)
        session.pop("current_order_id", None)

        return redirect(url_for("order_success", order_id=order.id))

    except razorpay.errors.SignatureVerificationError:
        return "Payment verification failed", 400


@app.route("/payment-success", methods=["POST"])
def payment_success():

    order_id = request.form.get("order_id")
    payment_id = request.form.get("razorpay_payment_id")

    order = Order.query.get_or_404(order_id)
    order.paid = True
    order.status = "Paid"
    order.payment_id = payment_id

    db.session.commit()

    session.pop('cart', None)
    session.pop('current_order_id', None)

    return render_template("order_confirmed.html", order=order)

@app.route("/order-success/<int:order_id>")
def order_success(order_id):
    if 'user' not in session:
        return redirect(url_for("login"))

    order = Order.query.get_or_404(order_id)
    return render_template("order_success.html", order=order)



with app.app_context():
    db.create_all()

    if not Coupon.query.filter_by(code="TICPAM10").first():
        db.session.add(Coupon(code="TICPAM10", discount=99))
        db.session.commit()

# =====================
# START APP
# =====================

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
