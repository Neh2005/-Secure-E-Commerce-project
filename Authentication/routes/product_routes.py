# Authentication/routes/product_routes.py
import os
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from flask import (
    Blueprint, render_template, request, redirect, url_for, flash,
    current_app, send_from_directory, abort, session, jsonify)
from flask_login import login_required, current_user
from models import db, Product, Review, Order, Transaction
from utils.file_uploads import allowed_image, save_upload
from utils.security import role_required, save_download_token, validate_and_consume_token
from utils.analytics import log_event
from forms import ProductForm
import secrets
import re
from rapidfuzz import fuzz

product_bp = Blueprint('product_bp', __name__, url_prefix='/products')


TWOPL = Decimal("0.01")
MAX_QTY_PER_ITEM = 10   # defensive cap for quantity;
#  Money format helper function
def to_money(x) -> Decimal:
    if isinstance(x, Decimal):
        d = x
    else:
        d = Decimal(str(x))
    return d.quantize(TWOPL, rounding=ROUND_HALF_UP)

#  to keep item quantities within safe limits
def clamp_qty(n: int) -> int:
    try:
        n = int(n)
    except Exception:
        return 1
    return max(0, min(MAX_QTY_PER_ITEM, n))

def _uploads_dir() -> str:
    return current_app.config.get('UPLOAD_FOLDER', 'static/uploads')

def _safe_join_uploads(filename: str) -> str:
    #   Defence-in-depth: ensure to only address files under
    #  UPLOAD_FOLDER and Accepts **basenames** only (save_upload should guarantee this).
    
    base = os.path.basename(filename or "")
    root = os.path.abspath(_uploads_dir())
    path = os.path.abspath(os.path.join(root, base))
    if not path.startswith(root + os.sep):
        raise ValueError("Unsafe path")
    return path


# Product list
@product_bp.route('/')
def view_products():
    q = request.args.get('q', '').strip()
    if q:
        products = Product.query.filter(
            (Product.title.ilike(f'%{q}%')) | (Product.description.ilike(f'%{q}%'))
        ).all()
    else:
        products = Product.query.order_by(Product.date_added.desc()).all()
    log_event(getattr(current_user, 'id', None), 'VIEW_PRODUCT_LIST')
    return render_template('products/list.html', products=products, q=q)


#  Seller: their own products 
@product_bp.route('/mine')
@role_required('seller', 'admin')
def my_products():
    products = Product.query.filter_by(seller_id=current_user.id)\
                            .order_by(Product.date_added.desc()).all()
    return render_template('products/mine.html', products=products)


# Details of single product
@product_bp.route('/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    reviews = Review.query.filter_by(product_id=product_id).order_by(Review.date_posted.desc()).all()

    cart = session.get('cart') or {}
    qty_for_product = 1
    key = str(product_id)
    if key in cart:
        val = cart[key]
        if isinstance(val, dict):
            try:
                qty_for_product = clamp_qty(val.get('qty', 1))
            except Exception:
                qty_for_product = 1
        else:
            qty_for_product = clamp_qty(val)

    price_dec = to_money(product.price)
    subtotal_dec = to_money(price_dec * clamp_qty(qty_for_product))

    Row = type("Row", (), {})
    cart_row = Row()
    cart_row.product = product
    cart_row.qty = int(clamp_qty(qty_for_product))
    cart_row.line_total = float(subtotal_dec)  
    items = [cart_row]

    #  Compute cart_subtotal for entire session cart 
    cart_subtotal_dec = Decimal("0.00")
    if cart:
        db_ids = [int(k) for k in cart.keys() if str(k).isdigit()]
        db_products = {}
        if db_ids:
            prods = Product.query.filter(Product.id.in_(db_ids)).all()
            db_products = {p.id: p for p in prods}

        for k, v in cart.items():
            if str(k).isdigit():
                pid = int(k)
                p = db_products.get(pid)
                if not p:
                    continue
                if isinstance(v, dict):
                    q = clamp_qty(v.get('qty', 1))
                else:
                    q = clamp_qty(v)
                cart_subtotal_dec += to_money(p.price) * q
            else:
                if isinstance(v, dict):
                    try:
                        price = to_money(v.get('price', 0))
                    except Exception:
                        price = Decimal("0.00")
                    q = clamp_qty(v.get('qty', 1))
                    cart_subtotal_dec += price * q

    log_event(getattr(current_user, 'id', None), 'VIEW_PRODUCT', item_id=product_id)

    return render_template(
        'products/detail.html',
        product=product,
        reviews=reviews,
        items=items,
        subtotal=float(subtotal_dec),
        cart_subtotal=float(cart_subtotal_dec)
    )

# Create a new product
@product_bp.route('/create', methods=['GET', 'POST'])
@role_required('seller', 'admin')
def create_product():
    form = ProductForm()
    if form.validate_on_submit():
        image_name = None
        img = request.files.get('image')
        if img and img.filename:
            if not allowed_image(img.filename, img.stream):
                flash('Invalid image', 'danger')
                return redirect(url_for('product_bp.create_product'))
            image_name = save_upload(img)  # expected to return a basename

        p = Product(
            title=form.title.data,
            description=form.description.data,
            price=to_money(form.price.data),      
            is_digital=form.is_digital.data,
            image=image_name,
            seller_id=current_user.id
        )
        db.session.add(p)
        db.session.commit()
        log_event(current_user.id, 'CREATE_PRODUCT', item_id=p.id)
        flash('Product created', 'success')
        return redirect(url_for('product_bp.my_products'))
    return render_template('products/create.html', form=form)


# Edit an existing product
@product_bp.route('/<int:product_id>/edit', methods=['GET','POST'])
@role_required('seller','admin')
def edit_product(product_id):
    p = Product.query.get_or_404(product_id)
    if current_user.role != 'admin' and p.seller_id != current_user.id:
        abort(403)
    form = ProductForm(obj=p)
    if form.validate_on_submit():
        p.title = form.title.data
        p.description = form.description.data
        p.price = to_money(form.price.data)
        p.is_digital = form.is_digital.data

        img = request.files.get('image')
        if img and img.filename:
            if not allowed_image(img.filename, img.stream):
                flash('Invalid image', 'danger')
                return redirect(url_for('product_bp.edit_product', product_id=product_id))
            p.image = save_upload(img)  # basename

        db.session.commit()
        log_event(current_user.id, 'EDIT_PRODUCT', item_id=p.id)
        flash('Product updated', 'success')
        return redirect(url_for('product_bp.my_products'))
    return render_template('products/edit.html', form=form, product=p)


# Delete the product
@product_bp.route('/<int:product_id>/delete', methods=['POST'])
@role_required('seller', 'admin')
def delete_product(product_id):
    p = Product.query.get_or_404(product_id)
    if current_user.role != 'admin' and p.seller_id != current_user.id:
        abort(403)
    if p.image:
        try:
            path = _safe_join_uploads(p.image)
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            current_app.logger.exception("failed to remove image")
    db.session.delete(p)
    db.session.commit()
    log_event(current_user.id, 'DELETE_PRODUCT', item_id=product_id)
    flash('Product deleted', 'success')
    return redirect(url_for('product_bp.view_products'))


# Purchasing single product
@product_bp.route('/<int:product_id>/purchase', methods=['POST'])
@login_required
def purchase(product_id):
    p = Product.query.get_or_404(product_id)
    price = to_money(p.price)

    order = Order(buyer_id=current_user.id, product_id=p.id, price=price, status='paid')
    db.session.add(order)
    db.session.flush()

    tx = Transaction(
        user_id=current_user.id,
        amount=price,
        kind='purchase',
        reference='MOCK-' + secrets.token_hex(8)
    )
    db.session.add(tx)

    if p.is_digital:
        token = save_download_token(order.id, p.id, ttl_seconds=3600)
        _ = url_for('product_bp.download', token=token, _external=True)  # optional

    db.session.commit()
    log_event(current_user.id, 'PURCHASE', item_id=p.id)
    flash('Purchase successful', 'success')
    return redirect(url_for('product_bp.product_detail', product_id=product_id))


# let users download digital products
@product_bp.route('/download/<token>')
@login_required
def download(token):
    ok, result = validate_and_consume_token(token, current_user.id)
    if not ok:
        flash(result, 'danger')
        return redirect(url_for('product_bp.view_products'))

    product = Product.query.get_or_404(result.product_id)
    # product.file_path is expected to be a basename produced by your uploader
    try:
        filename = os.path.basename(product.file_path or "")
        if not filename:
            flash("No downloadable file found for this product.", "danger")
            return redirect(url_for('product_bp.view_products'))
        fullpath = _safe_join_uploads(filename)
    except Exception:
        flash("Invalid file path.", "danger")
        return redirect(url_for('product_bp.view_products'))

    if not os.path.exists(fullpath):
        flash("File not found.", "danger")
        return redirect(url_for('product_bp.view_products'))

    return send_from_directory(_uploads_dir(), filename, as_attachment=True)


# Post review for a product (buyer-only)
@product_bp.route('/<int:product_id>/review', methods=['POST'])
@login_required
def post_review(product_id):
    raw = request.form.get('content', '').strip()
    print("RAW:", repr(raw))
    if not raw:
        flash('Review required', 'danger')
        return redirect(url_for('product_bp.product_detail', product_id=product_id))
    has_ordered = Order.query.filter_by(buyer_id=current_user.id, product_id=product_id).count() > 0
    if not has_ordered:
        flash('Only verified buyers can review', 'danger')
        return redirect(url_for('product_bp.product_detail', product_id=product_id))
    import bleach
    ALLOWED_TAGS = ['b', 'i', 'strong', 'em', 'ul', 'ol', 'li', 'p', 'br']
    clean = bleach.clean(raw, tags=ALLOWED_TAGS, strip=True)
    rv = Review(content=clean, user_id=current_user.id, product_id=product_id)
    rimg = request.files.get('image')
    if rimg and rimg.filename:
        if not allowed_image(rimg.filename, rimg.stream):
            flash('Invalid image', 'danger')
            return redirect(url_for('product_bp.product_detail', product_id=product_id))
        rv.image = save_upload(rimg)
    db.session.add(rv)
    db.session.commit()
    log_event(current_user.id, 'POST_REVIEW', item_id=product_id)
    flash('Review posted', 'success')
    return redirect(url_for('product_bp.product_detail', product_id=product_id))



#  API search endpoint 
@product_bp.route('/search')
def api_search_products():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify({"items": []})
    query_norm = re.sub(r"\s+", " ", q.lower())
    tokens = [t for t in re.findall(r"\w+", query_norm) if t]
    filters = [(Product.title.ilike(f"%{t}%")) | (Product.description.ilike(f"%{t}%")) for t in tokens]
    products = Product.query.filter(db.and_(*filters)).limit(100).all() if filters else []
    results = []
    for p in products:
        title_norm = (p.title or '').lower()
        score = max(fuzz.partial_ratio(query_norm, title_norm), fuzz.token_set_ratio(query_norm, title_norm))
        if score >= 60:
            # Prefer uploaded image if any; else fall back to bundled sample asset
            if getattr(p, "image", None):
                image_url = url_for("static", filename=f"uploads/{p.image}")
            else:
                image_url = url_for("static", filename="images/sample-product.jpg")

            results.append({
                "id": p.id,
                "title": p.title,
                "price": float(to_money(p.price)),
                "image_url": image_url,
                "url": url_for("product_bp.product_detail", product_id=p.id),
                "score": score
            })
    results.sort(key=lambda r: -r["score"])
    for r in results:
        r.pop("score", None)
    return jsonify({"items": results})


# to get user's cart from the session 
def _get_cart():
    cart = session.get('cart') or {}
    normalized = {}
    for k, v in cart.items():
        try:
            normalized[str(k)] = clamp_qty(v)
        except Exception:
            if isinstance(v, dict) and 'qty' in v:
                normalized[str(k)] = clamp_qty(v.get('qty', 1))
            else:
                normalized[str(k)] = 1
    session['cart'] = normalized
    session.modified = True
    return session['cart']


# count total items in the cart
def _cart_count():
    cart = session.get('cart') or {}
    return sum(int(q) for q in cart.values())


# to add product to the session cart
@product_bp.route('/<int:product_id>/cart-add', methods=['POST'])
@login_required
def cart_add(product_id):
    p = Product.query.get_or_404(product_id)
    cart = _get_cart()
    key = str(product_id)
    current = int(cart.get(key, 0))
    if current >= MAX_QTY_PER_ITEM:
        flash(f'Maximum of {MAX_QTY_PER_ITEM} per item reached.', 'info')
    else:
        cart[key] = current + 1
        session['cart'] = cart
        session.modified = True
        flash(f'Added "{p.title}" to your basket.', 'success')
    return redirect(url_for('product_bp.view_cart'))


# to view the products in current cart
@product_bp.route('/cart')
@login_required
def view_cart():
    cart = _get_cart()
    ids = [int(pid) for pid in cart.keys() if str(pid).isdigit()]
    products = Product.query.filter(Product.id.in_(ids)).all() if ids else []
    prod_map = {str(p.id): p for p in products}
    items, subtotal_dec = [], Decimal("0.00")
    for pid, qty in cart.items():
        p = prod_map.get(pid)
        if not p:
            continue
        qty_int = clamp_qty(qty)
        line_total = to_money(p.price) * qty_int
        subtotal_dec += line_total
        items.append({'product': p, 'qty': qty_int, 'line_total': float(line_total)})
    return render_template('cart/view.html', items=items, subtotal=float(subtotal_dec))


# to update quantity of product in the cart
@product_bp.route('/cart/update/<int:product_id>', methods=['POST'])
@login_required
def cart_update(product_id):
    qty = clamp_qty(request.form.get('qty', 1))
    cart = _get_cart()
    key = str(product_id)
    if qty == 0:
        cart.pop(key, None)
    else:
        cart[key] = qty
    session['cart'] = cart
    session.modified = True
    return redirect(url_for('product_bp.view_cart'))


# to clear the entire cart
@product_bp.route('/cart/clear', methods=['POST'])
@login_required
def cart_clear():
    session.pop('cart', None)
    session.modified = True
    flash('Basket cleared.', 'info')
    return redirect(url_for('product_bp.view_cart'))



#  Checkout all items in the cart (mock payment) 
@product_bp.route('/cart/checkout', methods=['POST'])
@login_required
def cart_checkout():
    cart = session.get('cart') or {}
    if not cart:
        flash("Your basket is empty.", "warning")
        return redirect(url_for('product_bp.view_cart'))

    total = Decimal("0.00")
    db_ids = [int(k) for k in cart.keys() if str(k).isdigit()]
    real_products = {}
    if db_ids:
        real_products_q = Product.query.filter(Product.id.in_(db_ids)).all()
        real_products = {p.id: p for p in real_products_q}

    for key, qty_val in cart.items():
        qty = clamp_qty(qty_val)
        if str(key).isdigit() and int(key) in real_products:
            p = real_products[int(key)]
            price = to_money(p.price)
            total += price * qty
            for _ in range(qty):
                order = Order(buyer_id=current_user.id, product_id=p.id, price=price, status='paid')
                db.session.add(order)

    tx = Transaction(user_id=current_user.id, amount=to_money(total), kind='purchase', reference='MOCK-' + secrets.token_hex(8))
    db.session.add(tx)
    db.session.commit()

    session.pop('cart', None)
    session.modified = True

    flash("Payment successful — order placed (mock).", "success")
    log_event(current_user.id, 'PURCHASE_CART', item_id=None)
    return redirect(url_for('product_bp.view_products'))


# to show sales for all products 
@product_bp.route('/sales')
@role_required('seller', 'admin')
def my_sales():
    q = (db.session.query(Order, Product)
         .join(Product, Order.product_id == Product.id)
         .filter(Product.seller_id == current_user.id)
         .order_by(Order.created_at.desc()))
    rows = q.all()

    total_orders = len(rows)
    total_revenue = to_money(sum(to_money(o.price) for (o, _p) in rows))

    per_product = {}
    for o, p in rows:
        per_product.setdefault(p.id, {"product": p, "count": 0, "revenue": Decimal("0.00")})
        per_product[p.id]["count"] += 1
        per_product[p.id]["revenue"] = to_money(per_product[p.id]["revenue"] + to_money(o.price))

    # Convert to floats for template display
    per_product_display = {pid: {"product": data["product"],
                                 "count": data["count"],
                                 "revenue": float(to_money(data["revenue"]))}
                           for pid, data in per_product.items()}

    return render_template(
        'products/sales_all.html',
        rows=rows,
        total_orders=total_orders,
        total_revenue=float(total_revenue),
        per_product=per_product_display
    )

# To show sales for a single product 
@product_bp.route('/<int:product_id>/sales')
@role_required('seller', 'admin')
def product_sales(product_id):
    p = Product.query.get_or_404(product_id)
    if current_user.role != 'admin' and p.seller_id != current_user.id:
        abort(403)
    orders = Order.query.filter_by(product_id=p.id).order_by(Order.created_at.desc()).all()
    total_revenue = to_money(sum(to_money(o.price) for o in orders))
    return render_template('products/sales_product.html', product=p, orders=orders, total_revenue=float(total_revenue))
