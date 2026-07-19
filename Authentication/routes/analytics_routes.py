# Authentication/routes/analytics_routes.py
from flask import Blueprint, render_template, abort
from flask_login import login_required, current_user
from utils.security import role_required
from models import db, EventLog, User, Product, Order, Transaction
from sqlalchemy import func, desc

analytics_bp = Blueprint('analytics_bp', __name__, url_prefix='/analytics')

def _summary_for_user(uid: int):
    q = db.session.query(EventLog).filter(EventLog.user_id == uid)
    counts = dict(
        page_views = q.filter(EventLog.event.in_(['VIEW_PRODUCT_LIST','VIEW_PRODUCT'])).count(),
        product_views = q.filter(EventLog.event == 'VIEW_PRODUCT').count(),
        add_to_cart = q.filter(EventLog.event == 'ADD_TO_CART').count(),
        purchases = q.filter(EventLog.event.in_(['PURCHASE','PURCHASE_CART'])).count()
    )
    recent = (q.order_by(desc(EventLog.created_at)).limit(25).all())
    return counts, recent

@analytics_bp.route('/')
@login_required
def my_analytics():
    counts, recent = _summary_for_user(current_user.id)
    return render_template('analytics/my_analytics.html',
                           counts=counts, recent=recent)

@analytics_bp.route('/site')
@login_required
@role_required("admin")
def site_analytics():
    # Only admins can see site-wide
    if current_user.role != 'admin':
        abort(403)

    # Users by role
    user_counts = dict(
        total = db.session.query(func.count(User.id)).scalar(),
        buyers = db.session.query(func.count(User.id)).filter(User.role=='buyer').scalar(),
        sellers = db.session.query(func.count(User.id)).filter(User.role=='seller').scalar(),
        admins = db.session.query(func.count(User.id)).filter(User.role=='admin').scalar(),
    )

    # Products and orders
    product_total = db.session.query(func.count(Product.id)).scalar()
    order_total = db.session.query(func.count(Order.id)).scalar()

    # Revenue (mock)
    revenue = db.session.query(func.coalesce(func.sum(Transaction.amount), 0.0)).scalar() or 0.0

    # Top products by views
    top_viewed = (
        db.session.query(EventLog.item_id, func.count().label('views'))
        .filter(EventLog.event=='VIEW_PRODUCT', EventLog.item_id.isnot(None))
        .group_by(EventLog.item_id)
        .order_by(desc('views')).limit(10).all()
    )
    # Fetch product titles
    product_map = {p.id: p for p in Product.query.filter(Product.id.in_([r[0] for r in top_viewed])).all()}
    top_viewed_named = [(product_map.get(pid), views) for pid, views in top_viewed]

    # Recent events site-wide
    recent = EventLog.query.order_by(desc(EventLog.created_at)).limit(50).all()

    return render_template('analytics/site_analytics.html',
        user_counts=user_counts,
        product_total=product_total,
        order_total=order_total,
        revenue=float(revenue),
        top_viewed=top_viewed_named,
        recent=recent
    )
